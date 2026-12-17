from common import DATA, MODEL, REPORT, SEED, Y, Z, IDS, SENSORS, HORIZON_DAYS, save, parquet, timing
import time, re, orjson, joblib
import pandas as pd
import numpy as np
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import adjusted_rand_score, silhouette_score, davies_bouldin_score

from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from functools import lru_cache

PHRASES = (
    "no manual inspection today",
    "reading taken after routine irrigation",
    "canopy observation pending review",
    "check probe before next reading",
    "weather change noted",
    "field visit recorded",
)
PATCH = [
    "pixel_mean",
    "pixel_sd",
    "pixel_min",
    "pixel_max",
    "pixel_median",
    "horizontal_change",
    "vertical_change",
    "pixel_diag_mean",
    "pixel_offdiag_mean",
    "pixel_diag_contrast",
    "pixel_antidiag_mean",
    "patch_valid",
    "patch_absent",
    "patch_invalid",
]
TEXT = ["note_missing", "note_suspicious", "note_sanitized"]
CROPS = ["maize", "wheat", "soybean", "unspecified"]
BASE = SENSORS + ["missing_" + k for k in SENSORS] + CROPS
HIST = ["prior_count", "no_history", "gap_days", "gap_gt1", "span3_days", "span7_days"] + [
    k + "_" + suffix for k in SENSORS[:4] for suffix in ["lag", "delta", "mean3", "mean7", "sd7"]
]
SMOOTH = [k + "_" + w for k in [SENSORS[0], SENSORS[3]] for w in ["recent", "trend"]]
HIST += SMOOTH
SEG = [k + "_mean3" for k in SENSORS[:4]]


@lru_cache(maxsize=512)
def screen(s):
    if s is None:
        return ("", 1, 0, 0)
    if not isinstance(s, str):
        return ("", 1, 1, 1)
    norm = " ".join(s[:4096].lower().replace("\n", ". ").split())
    if norm in ("", "na"):
        return ("", 1, int(len(s) > 4096), int(len(s) > 4096))
    parts = [x.strip() for x in re.split(r"[.!?;\n]+", norm) if x.strip()]
    good = sorted({x for x in parts if x in PHRASES})
    bad = int(any(x not in PHRASES for x in parts) or len(s) > 4096 or not good)
    return (" ".join(good), int(not good), bad, int(bad or len(parts) != len(good)))


def notes(series):
    return pd.DataFrame(
        [screen(s) if isinstance(s, str) else screen(None if s is None else 0) for s in series],
        columns=["safe_note"] + TEXT,
        index=series.index,
    )


def patch_features(series):
    matrix = np.full((len(series), len(PATCH)), np.nan, dtype="float32")
    matrix[:, -3:] = 0
    images = []
    ids = []
    for i, value in enumerate(series):
        if value is None or (isinstance(value, float) and np.isnan(value)):
            matrix[i, -2] = 1
            continue
        try:
            a = np.asarray(orjson.loads(value) if isinstance(value, str) else value)
            if (
                a.shape != (8, 8)
                or a.dtype.kind not in "iuf"
                or not ((a >= 0) & (a <= 255)).all()
                or np.ptp(a) == 0
            ):
                matrix[i, -1] = 1
                continue
            images.append(a)
            ids.append(i)
        except (ValueError, TypeError, OverflowError):
            matrix[i, -1] = 1
    if images:
        a = np.asarray(images, dtype="float32")
        diag_sum = np.diagonal(a, axis1=1, axis2=2).sum(axis=1)
        diag_mean = diag_sum / 8.0
        offdiag_mean = (a.sum(axis=(1, 2)) - diag_sum) / 56.0
        antidiag_mean = np.diagonal(a[:, :, ::-1], axis1=1, axis2=2).mean(axis=1)
        matrix[ids, -3] = 1
        matrix[ids, :7] = np.column_stack(
            [f(a, axis=(1, 2)) for f in (np.mean, np.std, np.min, np.max, np.median)]
            + [np.abs(np.diff(a, axis=j)).mean((1, 2)) for j in (2, 1)]
        )
        matrix[ids, 7:11] = np.column_stack(
            [diag_mean, offdiag_mean, diag_mean - offdiag_mean, antidiag_mean]
        )
    return pd.DataFrame(matrix, index=series.index, columns=PATCH)


def current(frame):
    out = frame[SENSORS].copy()
    for k in SENSORS:
        out["missing_" + k] = frame[k].isna().astype("int8")
    for crop in CROPS:
        out[crop] = frame.crop_type.eq(crop).astype("int8")
    return out


def history(frame):
    group = frame.groupby("plot_id", sort=False)
    lag_time = group.observed_at.shift()
    assert (lag_time.isna() | lag_time.lt(frame.observed_at)).all()
    count = group.cumcount()
    gap_days = (frame.observed_at - lag_time).dt.days
    d = {
        "prior_count": count,
        "no_history": count.eq(0).astype(int),
        "gap_days": gap_days,
        "gap_gt1": gap_days.gt(1).astype(int),
        "span3_days": (frame.observed_at - group.observed_at.shift(3)).dt.days,
        "span7_days": (frame.observed_at - group.observed_at.shift(7)).dt.days,
    }
    for k in SENSORS[:4]:
        # Explicit within-plot shifts make the window boundary auditable at every row.
        lags = pd.concat([group[k].shift(j) for j in range(1, 8)], axis=1)
        d[k + "_lag"] = lags.iloc[:, 0]
        d[k + "_delta"] = frame[k] - lags.iloc[:, 0]
        d[k + "_mean3"] = lags.iloc[:, :3].mean(axis=1)
        d[k + "_mean7"] = lags.mean(axis=1)
        d[k + "_sd7"] = lags.std(axis=1)
        if k in (SENSORS[0], SENSORS[3]):
            d[k + "_recent"] = lags.iloc[:, :3].median(axis=1)
            d[k + "_trend"] = d[k + "_recent"] - lags.iloc[:, 3:].mean(axis=1)
        assert lags[count.eq(0)].isna().all().all()
    return pd.DataFrame(d).astype("float32")


def split(frame):
    date = frame.observed_at.dt.normalize()
    d0 = date.min()
    plots = np.sort(frame.plot_id.unique())
    mapping = dict(zip(np.random.default_rng(SEED).permutation(plots), np.arange(len(plots)) % 5))
    frame["fold"] = frame.plot_id.map(mapping)
    frame["split"] = np.select(
        [
            frame.fold.eq(0),
            date.le(d0 + pd.Timedelta(days=22)),
            date.between(d0 + pd.Timedelta(days=23 + HORIZON_DAYS), d0 + pd.Timedelta(days=25 + HORIZON_DAYS)),
            date.between(d0 + pd.Timedelta(days=26 + HORIZON_DAYS), d0 + pd.Timedelta(days=28 + HORIZON_DAYS)),
            date.ge(d0 + pd.Timedelta(days=29 + 2 * HORIZON_DAYS)),
        ],
        ["unseen", "fit", "calibrate", "select", "temporal"],
        default="embargo",
    )
    s = frame.groupby("split").agg(
        rows=("record_id", "size"),
        plots=("plot_id", "nunique"),
        start=("observed_at", "min"),
        end=("observed_at", "max"),
    )
    assert (
        s.loc["fit", "end"] + pd.Timedelta(days=HORIZON_DAYS) < s.loc["calibrate", "start"]
        and s.loc["select", "end"] + pd.Timedelta(days=HORIZON_DAYS) < s.loc["temporal", "start"]
    )
    assert not set(frame.plot_id[frame.fold.eq(0)]) & set(frame.plot_id[frame.fold.ne(0)])
    save(s.reset_index(), "split_summary.csv", REPORT)


def build():
    t = time.perf_counter()
    raw = pd.read_parquet(
        DATA / "observations.parquet",
        columns=["source_row"] + IDS + SENSORS + ["note", "patch", "conflicting_delivery"],
    )
    f = pd.concat(
        [
            raw[["source_row"] + IDS + ["conflicting_delivery"]],
            current(raw),
            history(raw),
            notes(raw.note),
            patch_features(raw.patch),
        ],
        axis=1,
    )
    split(f)
    # Compare every lag and mean with independent per-plot rolling references on sampled plots.
    sample = raw[raw.plot_id.isin(raw.plot_id.unique()[::97])]
    for k in SENSORS[:4]:
        prior = sample.groupby("plot_id")[k].shift()
        for w in (3, 7):
            mean = prior.groupby(sample.plot_id).rolling(w, min_periods=1).mean().droplevel(0)
            np.testing.assert_allclose(
                f.loc[mean.index, k + "_mean" + str(w)], mean, equal_nan=True, rtol=1e-6
            )
    assert not {Y, Z}.intersection(f.columns)
    timing("Feature extraction and partitioning", t, len(f))
    return f


def segment(f):
    start = time.perf_counter()
    enough = (f.prior_count >= 3) & f[SEG].notna().all(axis=1)
    train = f[enough & f.split.eq("fit")].drop_duplicates("plot_id", keep="last")
    scaler = StandardScaler().fit(train[SEG])
    x = scaler.transform(train[SEG])
    rng = np.random.default_rng(SEED)
    runs = []
    models = {}
    for k in (2, 3, 4, 5):
        model = KMeans(k, n_init=10, random_state=SEED).fit(x)
        refits = []
        scores = []
        for trial in range(5):
            subsample = x[rng.choice(len(x), int(0.8 * len(x)), replace=False)]
            refit = KMeans(k, n_init=5, random_state=SEED + trial + 1).fit(subsample)
            scores.append(adjusted_rand_score(model.labels_, refit.predict(x)))
            alignment = linear_sum_assignment(
                cdist(refit.cluster_centers_, model.cluster_centers_)
            )[1]
            refits.append((refit, alignment))
        stability = np.mean(scores)
        sil = silhouette_score(x, model.labels_, sample_size=2500, random_state=SEED)
        db = davies_bouldin_score(x, model.labels_)
        runs.append(
            [k, sil, db, stability, min(scores), np.bincount(model.labels_).min(), sil * stability]
        )
        models[k] = (model, refits)
    quality = save(
        pd.DataFrame(
            runs, columns=["k", "silhouette", "DB", "mean_ARI", "worst_ARI", "smallest", "score"]
        ),
        "cluster_diagnostics.csv",
    )
    model, refits = models[int(quality.loc[quality.score.idxmax(), "k"])]
    threshold = np.quantile(model.transform(x).min(1), 0.99)
    z = scaler.transform(f.loc[enough, SEG])
    label = model.predict(z)
    unusual = model.transform(z).min(1) > threshold
    votes = np.sum([align[rep.predict(z)] == label for rep, align in refits], axis=0)
    unstable = votes < 4
    f["cluster_votes"] = np.int8(-1)
    f.loc[enough, "cluster_votes"] = votes.astype("int8")
    f["group_reason"] = "insufficient history"
    f.loc[enough, "group_reason"] = np.select(
        [unusual, unstable], ["outside training radius", "refits disagree"], default="assigned"
    )
    f["segment"] = "Unassigned"
    order = np.argsort(model.cluster_centers_[:, 0]).argsort()
    labels = np.array(
        ["Drier"] + [f"Middle {j + 1}" for j in range(model.n_clusters - 2)] + ["Greener"]
    )
    f.loc[enough, "segment"] = np.where(unusual | unstable, "Unassigned", labels[order[label]])
    reasons = f.group_reason.value_counts().rename_axis("group_reason").reset_index(name="rows")
    reasons["share"] = reasons["rows"] / len(f)
    save(reasons, "group_reasons.csv")

    outcomes = pd.read_parquet(DATA / "outcomes.parquet")
    assert f.record_id.equals(outcomes.record_id)
    summary_frame = f[["segment", "plot_id"] + SEG + ["soil_moisture_pct_sd7", "canopy_index_delta"]].copy()
    summary_frame[Y] = outcomes[Y]
    summary_frame[Z] = outcomes[Z]
    summary_frame["severe_loss"] = outcomes[Z].ge(20).astype(float)
    summary = summary_frame.groupby("segment").agg(
        rows=("plot_id", "size"),
        plots=("plot_id", "nunique"),
        **{k: (k, "mean") for k in SEG + ["soil_moisture_pct_sd7", "canopy_index_delta"]},
        stress_rate=(Y, "mean"),
        mean_loss_pct=(Z, "mean"),
        severe_loss_share=("severe_loss", "mean"),
    )
    save(summary.reset_index(), "plot_segmentation_summary.csv")
    joblib.dump(
        dict(scaler=scaler, centers=model, refits=refits, radius=threshold, order=order),
        MODEL / "segments.joblib",
        compress=3,
    )
    assert {Y, Z}.isdisjoint(f.columns)
    parquet(f, "analytical.parquet")
    timing("Group stability and feature export", start, len(f))
    return summary
