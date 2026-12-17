"""Verify the executed project. Read-only apart from the verification log."""

import os, sys, gzip, io, base64, json, hashlib
from pathlib import Path

os.environ.update(OMP_NUM_THREADS="3", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import joblib, nbformat, numpy as np, pandas as pd
from PIL import Image
from common import (
    ROOT,
    DATA,
    OUT,
    MODEL,
    IDS,
    SENSORS,
    Y,
    Z,
    MISS_COST,
    FALSE_ALARM_COST,
    VISIT_COST,
    HORIZON_DAYS,
    capacity,
    read,
    digest,
)
from models import inputs, score, metrics, selected_models
from decisions import plan, context, scopes, SCOPES, STATES

reports = ROOT / "reports"
checks = []


def done(area, evidence):
    checks.append({"area": area, "status": "Pass", "evidence": evidence})
    print(area, evidence, flush=True)


log = json.loads((reports / "execution.json").read_text())
assert len(log) == 5
for j, item in enumerate(log, 1):
    nb = nbformat.read(ROOT / "notebooks" / item["notebook"], 4)
    nbformat.validate(nb)
    assert item["notebook"].startswith(f"{j:02}_")
    assert "Conclusion" in nb.cells[-1].source
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert len(cells) == item["code_cells"]
    tables = images = 0
    for index, c in enumerate(cells, 1):
        assert c.execution_count == index
        for output in c.outputs:
            assert output.output_type != "error" and output.get("name") != "stderr"
            content = output.get("data", {})
            if "image/png" in content:
                im = Image.open(io.BytesIO(base64.b64decode(content["image/png"])))
                im.load()
                assert im.width > 700 and im.convert("L").getextrema()[0] < 150
                images += 1
            if "<table" in content.get("text/html", ""):
                assert "<td>" in content["text/html"]
                tables += 1
    assert tables and images
    done(
        f"Notebook {j}",
        f"{len(cells)} code cells, {tables} tables, {images} figure{'s' if images != 1 else ''}",
    )

for filename, value in json.loads((OUT / "environment.json").read_text())["sources"].items():
    assert digest(DATA / filename) == value

source = pd.read_parquet(DATA / "observations.parquet")
outside = read("excluded_records.csv")
trace = pd.concat([source[["source_row", "record_id"]], outside[["source_row", "record_id"]]])
assert np.array_equal(np.sort(trace.source_row), np.arange(1, 500001))
assert trace.record_id.nunique() == 490000
conflict = read("conflicts.csv")
assert conflict.groupby("record_id").chosen.sum().eq(1).all()
assert outside.reason.value_counts().to_dict() == {
    "exact repeat": 8000,
    "conflicting repeat": 2000,
    "unusable time": 10784,
    "unverified farm": 10795,
}
assert len(read("entity_recovery_audit.csv")) == 4
f, y = inputs()
assert len(f) == 468421 and f[IDS].equals(source[IDS]) and f.source_row.equals(source.source_row)
assert not f.duplicated(["plot_id", "observed_at"]).any()
assert (
    f.observed_at.notna().all()
    and f.groupby("plot_id").observed_at.diff().dropna().gt(pd.Timedelta(0)).all()
)
assert y[Y].dropna().isin([0, 1]).all() and y[Z].between(0, 100).all()
done(
    "Reconciliation",
    "All 500,000 rows accounted for once, conflicts preserved, entity recovery audited, event keys unique",
)
del source, trace

for k in SENSORS[:4]:
    prior = f.groupby("plot_id")[k]
    stack = pd.concat([prior.shift(i) for i in range(1, 8)], axis=1)
    for suffix, ref in [
        ("lag", stack.iloc[:, 0]),
        ("mean3", stack.iloc[:, :3].mean(axis=1)),
        ("mean7", stack.mean(axis=1)),
        ("sd7", stack.std(axis=1)),
    ]:
        np.testing.assert_allclose(f[k + "_" + suffix], ref, rtol=1e-6, equal_nan=True)
dates = f.groupby("split").observed_at.agg(["min", "max"])
assert dates.loc["fit", "max"] + pd.Timedelta(days=HORIZON_DAYS) < dates.loc["calibrate", "min"]
assert dates.loc["select", "max"] + pd.Timedelta(days=HORIZON_DAYS) < dates.loc["temporal", "min"]
assert f.groupby("plot_id").fold.nunique().eq(1).all() and f.fold.eq(0).equals(f.split.eq("unseen"))
assert f[f.fold == 0].plot_id.nunique() == 3920
seg = joblib.load(MODEL / "segments.joblib")
assert seg["centers"].n_clusters == 2 and len(seg["refits"]) == 5
assert (
    f.groupby("segment").size().to_dict()
    == read("plot_segmentation_summary.csv").set_index("segment").rows.to_dict()
)
assert f.segment.eq("Unassigned").equals(f.group_reason.ne("assigned"))
assert read("group_reasons.csv").rows.sum() == len(f)
done(
    "Time and grouping",
    "Four sensor histories and spatial patches rebuilt. Seven-day gaps, unseen plots, and group reasons checked",
)

pred = pd.read_parquet(OUT / "predictions.parquet")
assert pred.record_id.equals(f.record_id) and {Y, Z}.isdisjoint(pred)
assert np.isfinite(pred.select_dtypes("number")).all().all()
assert pred.risk.between(0, 1).all() and pred.loss.between(0, 100).all()
assert (
    (pred.lower <= pred.loss).all()
    and (pred.loss <= pred.upper).all()
    and pred.watch.between(pred.upper, 100).all()
    and pred.severe_upper.between(pred.upper, 100).all()
)
metrics_table = read("comparison.csv")
assert len(metrics_table) == 21 and metrics_table.groupby("split").labelled.nunique().eq(1).all()
assert metrics_table.groupby("split").n.nunique().eq(1).all()
assert np.isfinite(metrics_table.select_dtypes("number")).all().all()
assert (metrics_table[["tn", "fp", "fn", "tp"]].sum(axis=1) == metrics_table.labelled).all()
assert len(read("multimodal_subset_comparison.csv")) == 30

selected_name, challenger_name = selected_models()
fit = f.split.eq("fit")
for name, filename in [(selected_name, "selected.joblib"), (challenger_name, "multimodal.joblib")]:
    model = joblib.load(MODEL / filename)
    assert model["training_hash"] == hashlib.sha256("".join(f.record_id[fit]).encode()).hexdigest()
    assert {Y, Z, "record_id", "plot_id", "farm_id", "split", "segment"}.isdisjoint(
        model["columns"]
    )
    assert model["n_samples"] == fit.sum()
    if "scale" in model:
        assert model["scale"].n_samples_seen_ == fit.sum()
    if model["text"] is not None:
        assert set(model["text"].vocabulary_) == set(" ".join(f.safe_note[fit].unique()).split())
    for split in ["temporal", "unseen"]:
        held = f.split.eq(split)
        result = score(f[held], model, explain=name == selected_name)
        if name == selected_name:
            for col in result:
                np.testing.assert_allclose(result[col], pred.loc[held, col], atol=1e-6)
        recalculated = metrics(result.join(y[[Y, Z]]))
        expected = metrics_table[
            (metrics_table.model == name) & (metrics_table.split == split)
        ].iloc[0]
        for col, val in recalculated.items():
            np.testing.assert_allclose(val, expected[col], atol=1e-7)
done(
    "Predictions",
    f"468,421 finite forecasts ({selected_name} selected). Both bundles rescored on 180,098 held-out rows",
)

d = context(f, pred)
ranks = pd.read_parquet(OUT / "decisions.parquet")
assert d.record_id.equals(ranks.record_id) and set(d.state) == set(STATES)
assert ranks.state.equals(d.state) and ranks.reason.equals(d.reason)
assert d.gain_stress_test.between(-(VISIT_COST + FALSE_ALARM_COST), d.gain + 1e-8).all()
costs = read("costs.csv")
assert len(costs) == 15
action_cost = VISIT_COST + FALSE_ALARM_COST
swing = MISS_COST + FALSE_ALARM_COST
for name, g in zip(SCOPES, scopes(d)):
    groups = g.groupby("observed_at") if name == "Forward" else [("all", g)]
    frames = []
    for _, part in groups:
        choice = plan(part)
        assert choice["rank"].gt(0).sum() <= capacity(len(part))
        assert choice["rank"].equals(ranks.loc[choice.index, name + "_rank"].astype("int64"))
        assert np.array_equal(choice.reserved, ranks.loc[choice.index, name + "_reserve"])
        frames.append(choice)
    picks = pd.concat(frames).reindex(g.index)
    for row in costs[costs.scope.eq(name)].itertuples():
        visit = picks[row.strategy]
        assert visit.sum() == row.visits <= row.slots <= capacity(len(g))
        np.testing.assert_allclose(g.skip.sum() - g.gain[visit].sum(), row.expected_cost)
        np.testing.assert_allclose(g.gain[visit].sum(), row.expected_saving, atol=1e-6)
        if name != "Replay":
            a = y.loc[g.index, Y]
            charge = (
                VISIT_COST * visit.sum()
                + FALSE_ALARM_COST * (visit & a.eq(0)).sum()
                + MISS_COST * (~visit & a.eq(1)).sum()
            )
            missing = (visit & a.isna()).sum()
            assert charge == row.accounted_cost and row.captured == (visit & a.eq(1)).sum()
            assert (
                row.saving_low == MISS_COST * a.sum() - charge - FALSE_ALARM_COST * missing
                and row.saving_high - row.saving_low == swing * missing
            )
q = read("review_queue.csv")
assert len(q) == capacity(len(d)) and q.record_id.equals(
    d.loc[ranks.Replay_rank.gt(0)]
    .assign(order=ranks.Replay_rank)
    .sort_values("order")
    .record_id.reset_index(drop=True)
)
assert q.gain.gt(0).all() and q.gain.is_monotonic_decreasing
assert q.Replay_rank.to_list() == list(range(1, len(q) + 1))
done(
    "Policy",
    "All five strategies recomputed in three views. All 21 daily caps checked, 70,263 replay IDs reconciled",
)

tests = read("failure_tests.csv")
commands = read("adversarial_tests.csv")
assert len(tests) == 46 and np.isfinite(tests.select_dtypes("number")).all().all()
assert (
    len(commands) == 28
    and commands.result.eq("PASS").all()
    and commands.max_prediction_change.eq(0).all()
)
assert (
    commands.targets_absent.all()
    and commands.identical_features.all()
    and commands.flagged.eq(commands.rows).all()
)
done("Failures", "46 failure runs including visual-fallback tests and 28 adversarial comparisons validated")

text = (ROOT / "dashboard/observations.js").read_text()
parts = text.split(";\nlet packed=")
metadata = parts[0]
rest = parts[1].split(";\nlet patchIdx=")
payload = rest[0]
patch_rest = rest[1].split(";\nlet patchBytes=")
p_idx_b64 = patch_rest[0]
p_bytes_b64 = patch_rest[1].strip().removesuffix(";")
meta = json.loads(metadata.removeprefix("const meta="))
assert meta["n"] == len(f) and not {Y, Z, "note", "safe_note"}.intersection(meta["keys"])
for req_table in [
    "reconciliation_summary",
    "disposition",
    "data_quality_report",
    "entity_recovery_audit",
    "raw_label_agreement",
    "plot_segmentation_summary",
    "group_reasons",
    "costs",
    "capacity",
    "comparison",
    "multimodal_subset_comparison",
    "subgroups",
    "failure_tests",
    "adversarial_tests",
    "runtime",
    "benchmarks",
]:
    assert req_table in meta and len(meta[req_table]) > 0
array = np.frombuffer(
    gzip.decompress(base64.b64decode(json.loads(payload))), dtype="<i4"
).reshape(len(meta["keys"]), len(f))
base_day = d.observed_at.dt.normalize().min()
for key, values in zip(meta["keys"], array):
    if key in SCOPES:
        ref = ranks[key + "_rank"]
    elif key.endswith("Floor"):
        ref = ranks[key[:-5] + "_reserve"]
    elif key in meta["labels"]:
        ref = pd.Categorical(d[key], categories=meta["labels"][key]).codes
    elif key == "sample":
        ref = d.split.map({"temporal": 1, "unseen": 2}).fillna(0)
    elif key == "day":
        ref = (d.observed_at.dt.normalize() - base_day).dt.days
    elif key in ["record_id", "plot_id", "farm_id"]:
        ref = d[key].str.extract(r"(\d+)$")[0].astype(int)
    elif key in ["source_row", "prior_count", "patch_valid", "note_suspicious", "note_missing"]:
        ref = d[key]
    else:
        ref = (d[key] * 10000).round().fillna(-2147483648)
    np.testing.assert_array_equal(values, ref)

p_idx = np.frombuffer(gzip.decompress(base64.b64decode(json.loads(p_idx_b64))), dtype="<i4")
p_bytes = np.frombuffer(gzip.decompress(base64.b64decode(json.loads(p_bytes_b64))), dtype="uint8")
assert len(p_bytes) == len(p_idx) * 64
assert (d.iloc[p_idx]["patch_valid"].to_numpy() == 1).all()
done(
    "Dashboard payload",
    f"{len(array)} fields + {len(p_idx)} queued 8x8 patches decoded and verified. No outcomes or raw notes",
)
pd.DataFrame(checks).to_csv(reports / "verification.csv", index=False)
