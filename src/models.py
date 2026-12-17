import time, math, hashlib, json
import joblib
import numpy as np
import pandas as pd
from scipy.special import logit, expit
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
    log_loss,
    mean_absolute_error,
    root_mean_squared_error,
    r2_score,
    confusion_matrix,
)
from common import (
    DATA,
    MODEL,
    OUT,
    SEED,
    IDS,
    Y,
    Z,
    MISS_COST,
    FALSE_ALARM_COST,
    VISIT_COST,
    capacity,
    save,
    peak,
    timing,
)
from features import BASE, HIST, PATCH

COMPLEXITY_ORDER = ["A", "B", "C", "B+patch", "D", "HGB-B", "HGB-D"]
CONFIG = {
    "A": BASE,
    "B": BASE + HIST,
    "C": BASE + HIST + ["note_missing"],
    "B+patch": BASE + HIST + PATCH,
    "D": BASE + HIST + ["note_missing"] + PATCH,
    "HGB-B": BASE + HIST,
    "HGB-D": BASE + HIST + ["note_missing"] + PATCH,
}
DRIVERS = ["Moisture", "Canopy", "Air", "Rain", "Growth"]


def is_tree(name):
    return name.startswith("HGB-")


def inputs():
    f = pd.read_parquet(DATA / "analytical.parquet")
    y = pd.read_parquet(DATA / "outcomes.parquet")
    assert f.record_id.equals(y.record_id) and f.record_id.is_unique and {Y, Z}.isdisjoint(f)
    return f, y


def matrix(f, m, fit=False):
    assert {Y, Z}.isdisjoint(f.columns)
    tree = is_tree(m["name"])
    x = f[m["columns"]].to_numpy(dtype=np.float32 if tree else float)
    if m["text"] is not None:
        v = m["text"]
        if fit:
            v.fit(f.safe_note)
        txt = v.transform(f.safe_note).toarray().astype(x.dtype, copy=False)
        x = np.column_stack([x, txt])
    if tree:
        if fit:
            m["medians"] = np.nanmedian(x, axis=0).astype("float32")
        return x
    if fit:
        m["fill"] = SimpleImputer(strategy="median").fit(x)
        m["scale"] = StandardScaler().fit(m["fill"].transform(x))
    return m["scale"].transform(m["fill"].transform(x))


def calibrate(p, y, flex=True):
    ok = np.isfinite(y)
    z = logit(p[ok].clip(1e-7, 1 - 1e-7))
    # A continuous monotone curve can flatten the upper tail without creating tied ranks.
    knots = np.quantile(z, [0.33, 0.66]) if flex else np.array([])
    x = np.column_stack([z] + [np.maximum(z - k, 0) for k in knots])
    model = LogisticRegression(C=1 if flex else 1000, max_iter=300, tol=1e-7).fit(
        x, y[ok].astype(int)
    )
    if min(np.cumsum(model.coef_[0])) <= 0:
        if flex:
            return calibrate(p, y, False)
        raise ValueError("Non-monotonic risk map")
    return model.intercept_[0], model.coef_[0], knots


def transform_logits(z, parameters):
    intercept, coef, knots = parameters
    return expit(
        intercept + coef[0] * z + sum(w * np.maximum(z - k, 0) for w, k in zip(coef[1:], knots))
    )


def adjusted(p, parameters):
    return transform_logits(logit(p.clip(1e-7, 1 - 1e-7)), parameters)


def quant(values, q):
    if len(values) == 0:
        return 0.0
    rank = min(len(values), math.ceil((len(values) + 1) * q))
    return float(np.partition(values, rank - 1)[rank - 1])


def fit(f, y, train, cal, name):
    assert not (train & cal).any() and f.record_id.equals(y.record_id)
    assert set(CONFIG[name]).isdisjoint(IDS + [Y, Z, "fold", "segment", "split"])
    t = time.perf_counter()
    m = dict(
        name=name,
        columns=CONFIG[name],
        text=TfidfVectorizer() if name in ["C", "D", "HGB-D"] else None,
        n_samples=int(train.sum()),
    )
    a, b = f[train], f[cal]
    m["training_hash"] = hashlib.sha256("".join(a.record_id).encode()).hexdigest()
    x = matrix(a, m, True)
    xc = matrix(b, m)
    x_q = x.astype("float32", copy=False)
    xc_q = xc.astype("float32", copy=False)
    stress = y.loc[train, Y].to_numpy()
    loss = y.loc[train, Z].to_numpy()
    yc = y.loc[cal, Y].to_numpy()
    zc = y.loc[cal, Z].to_numpy()
    cal_split_date = b.observed_at.min() + pd.Timedelta(days=2)
    prob_rows = b.observed_at.lt(cal_split_date).to_numpy()
    band_rows = ~prob_rows
    ok = np.isfinite(stress)
    positive = loss > 0

    if is_tree(name):
        opts = dict(
            max_iter=80,
            max_leaf_nodes=15,
            min_samples_leaf=100,
            learning_rate=0.08,
            l2_regularization=2.0,
            early_stopping=False,
            random_state=SEED,
        )
        m["risk"] = HistGradientBoostingClassifier(**opts).fit(x[ok], stress[ok])
        m["occurs"] = HistGradientBoostingClassifier(**opts).fit(x, positive)
        m["size"] = HistGradientBoostingRegressor(**opts).fit(x[positive], loss[positive])
    else:
        # Two independent tasks. Loss occurrence is its own target, never a stress input.
        m["risk"] = LogisticRegression(C=0.01, max_iter=400, tol=1e-6).fit(x[ok], stress[ok])
        m["occurs"] = LogisticRegression(C=0.01, max_iter=400, tol=1e-6).fit(x, positive)
        m["size"] = Ridge(alpha=250).fit(x[positive], loss[positive])

    m["loss_scale"] = calibrate(
        m["occurs"].predict_proba(xc[prob_rows])[:, 1], zc[prob_rows] > 0
    )
    raw = m["risk"].predict_proba(xc)[:, 1]
    m["platt"] = calibrate(raw[prob_rows], yc[prob_rows], True)
    p = adjusted(raw, m["platt"])

    # Conformalized Quantile Regression (CQR) + Conditional-on-Event Severity Bound.
    q_opts = dict(
        loss="quantile",
        max_iter=60,
        max_leaf_nodes=15,
        min_samples_leaf=120,
        learning_rate=0.08,
        l2_regularization=2.0,
        early_stopping=False,
        random_state=SEED,
    )
    m["q90"] = HistGradientBoostingRegressor(quantile=0.90, **q_opts).fit(x_q, loss)
    m["q975"] = HistGradientBoostingRegressor(quantile=0.975, **q_opts).fit(x_q, loss)
    pos_q_opts = dict(q_opts, min_samples_leaf=80)
    m["q90_pos"] = HistGradientBoostingRegressor(quantile=0.90, **pos_q_opts).fit(
        x_q[positive], loss[positive]
    )
    m["cqr_90"] = quant(zc[band_rows] - m["q90"].predict(xc_q[band_rows]), 0.90)
    m["cqr_975"] = quant(zc[band_rows] - m["q975"].predict(xc_q[band_rows]), 0.975)
    pos_band = band_rows & (zc > 0)
    m["cqr_pos90"] = quant(zc[pos_band] - m["q90_pos"].predict(xc_q[pos_band]), 0.90)

    # Bin-level uncertainty is descriptive. Aggregate calibration residuals by plot.
    bins = np.minimum((p * 10).astype(int), 9)
    margins = []
    for j in range(10):
        ix = (bins == j) & np.isfinite(yc) & prob_rows
        e = p[ix] - yc[ix]
        if len(e) < 2:
            margins.append(1.0)
            continue
        residual = pd.Series(e - e.mean()).groupby(b.plot_id.to_numpy()[ix]).sum()
        se = np.linalg.norm(residual) / len(e) if len(residual) > 1 else 1.0
        margins.append(min(1.0, abs(e.mean()) + se))
    m["margin"] = np.array(margins)
    m["tail"] = np.quantile(m["margin"][bins], 0.9)
    return m, dict(
        fit_s=time.perf_counter() - t,
        features=x.shape[1],
        matrix_MiB=x.nbytes / 2**20,
        process_peak_MiB=peak(),
    )


def expected(x, m):
    return adjusted(m["occurs"].predict_proba(x)[:, 1], m["loss_scale"]) * m["size"].predict(
        x
    ).clip(0, 100)


def score(f, m, explain=False):
    x = matrix(f, m)
    x_q = x.astype("float32", copy=False)
    raw = m["risk"].predict_proba(x)[:, 1]
    p = adjusted(raw, m["platt"])
    loss = expected(x, m)
    margin = m["margin"][np.minimum((p * 10).astype(int), 9)]
    low = np.zeros(len(f))
    high = np.maximum(loss, m["q90"].predict(x_q) + m["cqr_90"]).clip(0, 100)
    watch = np.maximum(high, m["q975"].predict(x_q) + m["cqr_975"]).clip(0, 100)
    severe_upper = np.maximum(high, m["q90_pos"].predict(x_q) + m["cqr_pos90"]).clip(0, 100)
    out = pd.DataFrame(
        dict(
            risk=p,
            raw=raw,
            loss=loss,
            lower=low,
            upper=high,
            watch=watch,
            severe_upper=severe_upper,
            margin=margin,
            thin=margin > m["tail"],
        ),
        index=f.index,
    )
    if explain:
        # Replacing one sensor family with its training center gives local, non-causal associations.
        names = m["columns"] + ["text"] * (x.shape[1] - len(m["columns"]))
        families = {
            "Moisture": "soil_moisture_pct",
            "Canopy": "canopy_index",
            "Air": "air_temperature_c",
            "Rain": "rainfall_mm",
            "Growth": "growth_day",
        }
        if is_tree(m["name"]):
            for key, k in families.items():
                mask = np.array([k in col for col in names])
                x_mod = x.copy()
                x_mod[:, mask] = m["medians"][mask]
                p_mod = adjusted(m["risk"].predict_proba(x_mod)[:, 1], m["platt"])
                out[key] = 100.0 * (p - p_mod)
        else:
            contributions = x * m["risk"].coef_[0]
            for key, k in families.items():
                mask = [k in col for col in names]
                out[key] = 100 * (
                    p
                    - transform_logits(
                        logit(raw.clip(1e-7, 1 - 1e-7)) - contributions[:, mask].sum(1),
                        m["platt"],
                    )
                )
    assert out.risk.between(0, 1).all() and out.loss.between(0, 100).all()
    assert (
        (out.lower <= out.loss).all()
        and (out.loss <= out.upper).all()
        and (out.upper <= out.watch).all()
        and (out.upper <= out.severe_upper).all()
    )
    return out


def metrics(v):
    d = v.dropna(subset=[Y])
    a = d[Y].to_numpy()
    p = d.risk.to_numpy()
    actual = v[Z].to_numpy()
    loss = v.loss.to_numpy()
    bins = np.minimum((p * 10).astype(int), 9)
    k = capacity(len(d))
    chosen = d.nlargest(k, "risk")
    hits = chosen[Y].sum()
    tn, fp, fn, tp = confusion_matrix(a, (p >= 0.5), labels=[0, 1]).ravel()
    cover = v[Z].between(v.lower, v.upper)
    pos = v[Z] > 0
    severe = v[Z] >= 20
    return dict(
        n=len(v),
        labelled=len(a),
        prevalence=a.mean(),
        roc=roc_auc_score(a, p),
        AP=average_precision_score(a, p),
        brier=np.mean((p - a) ** 2),
        raw_brier=np.mean((d.raw - a) ** 2),
        log_loss=log_loss(a, p),
        ECE=np.abs(np.bincount(bins, weights=a - p)).sum() / len(p),
        tn=tn,
        fp=fp,
        fn=fn,
        tp=tp,
        precision_at_cap=hits / k,
        recall_at_cap=hits / a.sum(),
        cost_at_cap=MISS_COST * (a.sum() - hits)
        + (VISIT_COST + FALSE_ALARM_COST) * k
        - FALSE_ALARM_COST * hits,
        MAE=mean_absolute_error(actual, loss),
        RMSE=root_mean_squared_error(actual, loss),
        R2=r2_score(actual, loss),
        bias=np.mean(loss - actual),
        coverage=cover.mean(),
        width=(v.upper - v.lower).mean(),
        event_coverage=cover[pos].mean() if pos.any() else np.nan,
        severe_coverage=cover[severe].mean() if severe.any() else np.nan,
        watch_coverage=(v[Z] <= v.watch).mean(),
        severe_watch=(v.loc[severe, Z] <= v.loc[severe, "watch"]).mean()
        if severe.any()
        else np.nan,
        cond_event_coverage=(v.loc[pos, Z] <= v.loc[pos, "severe_upper"]).mean()
        if pos.any()
        else np.nan,
        cond_severe_coverage=(v.loc[severe, Z] <= v.loc[severe, "severe_upper"]).mean()
        if severe.any()
        else np.nan,
    )


def select_best_model(table):
    val = table[table.split == "select"].copy()
    shortlist = val[val.RMSE <= val.RMSE.min() + 0.01].copy()
    best_row = shortlist.nlargest(1, "AP").iloc[0]
    best_ap = float(best_row["AP"])
    best_brier = float(shortlist["brier"].min())
    simpler = [
        row["model"]
        for _, row in shortlist.iterrows()
        if (best_ap - row["AP"] <= 0.0015) and (row["brier"] - best_brier <= 0.0003)
    ]
    if simpler:
        selected = min(simpler, key=lambda name: COMPLEXITY_ORDER.index(name))
    else:
        selected = str(best_row["model"])
    challenger = "HGB-D" if selected != "HGB-D" else "D"
    return selected, challenger, val.set_index("model").loc[selected].to_dict()


def multimodal_subset_comparison(f, y, predictions):
    rows = []
    candidates = ["B", "B+patch", "D", "HGB-B", "HGB-D"]
    for split in ["temporal", "unseen"]:
        fs = f[f.split.eq(split)]
        masks = [
            ("All eligible", pd.Series(True, index=fs.index)),
            ("Valid 8x8 patch present", fs.patch_valid.eq(1)),
            (
                "Missing moisture/canopy + valid patch",
                (fs.soil_moisture_pct.isna() | fs.canopy_index.isna()) & fs.patch_valid.eq(1),
            ),
        ]
        for slice_name, mask in masks:
            idx = fs.index[mask]
            for name in candidates:
                v = predictions[name].loc[idx]
                d = v.dropna(subset=[Y])
                rows.append(
                    dict(
                        split=split,
                        slice=slice_name,
                        model=name,
                        n=len(v),
                        labelled=len(d),
                        roc=roc_auc_score(d[Y], d.risk) if d[Y].nunique() > 1 else np.nan,
                        AP=average_precision_score(d[Y], d.risk) if d[Y].sum() > 0 else np.nan,
                        brier=float(np.mean((d.risk - d[Y]) ** 2)),
                        MAE=float(mean_absolute_error(v[Z], v.loss)),
                        RMSE=float(root_mean_squared_error(v[Z], v.loss)),
                    )
                )
    return save(pd.DataFrame(rows), "multimodal_subset_comparison.csv")


def experiment(f, y):
    start = time.perf_counter()
    rows = []
    runtimes = []
    predictions = {}
    fitted = {}
    for name in CONFIG:
        m, stats = fit(f, y, f.split.eq("fit"), f.split.eq("calibrate"), name)
        fitted[name] = m
        test = f.split.isin(["select", "temporal", "unseen"])
        t = time.perf_counter()
        v = score(f[test], m)
        runtimes.append(dict(model=name, **stats, infer_s=time.perf_counter() - t, scored=len(v)))
        v = v.join(f[["split", "record_id", "plot_id"]]).join(y[[Y, Z]])
        for split, g in v.groupby("split"):
            rows.append(dict(model=name, split=split, **metrics(g)))
        predictions[name] = v
    table = save(pd.DataFrame(rows), "comparison.csv")
    save(pd.DataFrame(runtimes), "runtime.csv")
    selected_name, challenger_name, sel_metrics = select_best_model(table)
    joblib.dump(fitted[selected_name], MODEL / "selected.joblib", compress=3)
    joblib.dump(fitted[challenger_name], MODEL / "multimodal.joblib", compress=3)
    (OUT / "model_selection.json").write_text(
        json.dumps(
            dict(
                selected_model=selected_name,
                challenger_model=challenger_name,
                selection_rule="Shortlist within 0.01 RMSE of best on select; maximize AP with 0.0015 AP / 0.0003 Brier parsimony tolerance",
                select_metrics={
                    k: (float(val) if isinstance(val, (int, float, np.number)) else val)
                    for k, val in sel_metrics.items()
                },
            ),
            indent=2,
        )
    )
    multimodal_subset_comparison(f, y, predictions)
    timing("Matched model comparison", start, len(f))
    return table, predictions


def selected_models():
    meta = json.loads((OUT / "model_selection.json").read_text())
    return meta["selected_model"], meta["challenger_model"]


def all_scores(f, y):
    t = time.perf_counter()
    selected_name, _ = selected_models()
    pool = []
    audit = []
    for j in range(5):
        # The fixed benchmark covers both tests. Earlier observations use out-of-plot estimates.
        if j == 0:
            model = joblib.load(MODEL / "selected.joblib")
            held = f.split.isin(["temporal", "unseen"])
            train = f.split.eq("fit")
            cal = f.split.eq("calibrate")
        else:
            held = f.fold.eq(j) & ~f.split.eq("temporal")
            train = f.split.eq("fit") & f.fold.ne(j)
            cal = f.split.eq("calibrate") & f.fold.ne(j)
            model, _ = fit(f, y, train, cal, selected_name)
        assert not ((train | cal) & held).any()
        blocked = set(f.loc[held & f.split.ne("temporal"), "plot_id"])
        assert blocked.isdisjoint(f.loc[train | cal, "plot_id"])
        assert (
            hashlib.sha256("".join(f.record_id[train]).encode()).hexdigest()
            == model["training_hash"]
        )
        out = score(f[held], model, True)
        out["model_fold"] = j
        pool.append(out)
        audit.append(
            dict(
                model_fold=j,
                model=selected_name,
                training=train.sum(),
                calibration=cal.sum(),
                scored=held.sum(),
                training_ID_hash=model["training_hash"],
            )
        )
    result = pd.concat(pool).sort_index()
    assert result.index.equals(f.index)
    save(pd.DataFrame(audit), "scoring_audit.csv")
    result.insert(0, "record_id", f.record_id)
    result.to_parquet(OUT / "predictions.parquet", compression="zstd", index=False)
    timing("Scoring and local explanations", t, len(f))
    return result


def paired(predictions):
    selected_name, _ = selected_models()
    rng = np.random.default_rng(SEED)
    rows = []
    references = [k for k in ["A", "B", "HGB-B", "D", "HGB-D"] if k != selected_name]
    for split in ["temporal", "unseen"]:
        for reference in references:
            a = predictions[selected_name].query("split==@split")
            b = predictions[reference].loc[a.index]
            pairs = pd.DataFrame(
                dict(
                    plot=a.plot_id,
                    delta_brier=(a.risk - a[Y]) ** 2 - (b.risk - b[Y]) ** 2,
                    valid=a[Y].notna().astype(int),
                    sq_a=(a.loss - a[Z]) ** 2,
                    sq_b=(b.loss - b[Z]) ** 2,
                    n=1,
                    coverage=a[Z].between(a.lower, a.upper).astype(int)
                    - b[Z].between(b.lower, b.upper).astype(int),
                )
            )
            blocks = pairs.groupby("plot").sum().to_numpy()
            samples = []
            for _ in range(400):
                de, valid, s1, s2, n, cv = blocks[rng.integers(len(blocks), size=len(blocks))].sum(
                    axis=0
                )
                samples.append([de / valid, np.sqrt(s1 / n) - np.sqrt(s2 / n), cv / n])
            for k, v in zip(["Brier", "RMSE", "Coverage"], np.array(samples).T):
                rows.append(
                    dict(
                        split=split,
                        comparison=f"{selected_name} minus {reference}",
                        measure=k,
                        low=np.quantile(v, 0.025),
                        high=np.quantile(v, 0.975),
                    )
                )
    return save(pd.DataFrame(rows), "paired_intervals.csv")
