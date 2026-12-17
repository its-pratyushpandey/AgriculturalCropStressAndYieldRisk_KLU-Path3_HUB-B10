import base64, gzip, json
import orjson
import numpy as np
import pandas as pd
from common import DATA, OUT, ROOT, SENSORS, CONTEXT, read
from models import DRIVERS
from decisions import SCOPES


def dashboard(d):
    # Store compact, numeric display data. No row outcomes or raw note strings reach the browser.
    cols = {}
    lookups = {}
    for k in ["record_id", "plot_id", "farm_id"]:
        cols[k] = d[k].str.extract(r"(\d+)$")[0].astype(int)
    for k in ["crop_type", "state", "reason", "segment", "group_reason"]:
        cols[k], text = pd.factorize(d[k])
        lookups[k] = list(text)
    base_day = d.observed_at.dt.normalize().min()
    cols["day"] = (d.observed_at.dt.normalize() - base_day).dt.days.astype(int)
    cols["sample"] = d.split.map({"temporal": 1, "unseen": 2}).fillna(0)
    for name in SCOPES:
        cols[name] = d[name + "_rank"]
        cols[name + "Floor"] = d[name + "_reserve"]
    for k in ["source_row", "prior_count", "patch_valid", "note_suspicious", "note_missing"]:
        cols[k] = d[k]
    scaled_cols = (
        SENSORS
        + [
            "risk",
            "loss",
            "upper",
            "watch",
            "severe_upper",
            "gain",
            "gain_stress_test",
            "margin",
            "gap_days",
            "pixel_mean",
            "pixel_sd",
            "pixel_diag_contrast",
            "soil_moisture_pct_mean3",
            "canopy_index_mean3",
            "soil_moisture_pct_mean7",
            "canopy_index_mean7",
        ]
        + DRIVERS
    )
    for k in scaled_cols:
        cols[k] = (d[k] * 10000).round().fillna(-2147483648)

    meta = {
        "keys": list(cols),
        "n": len(d),
        "base_date": base_day.strftime("%Y-%m-%d"),
        "num_days": int(cols["day"].max() + 1),
        "labels": lookups,
        "drivers": DRIVERS,
        "context": CONTEXT,
        "selection": json.loads((OUT / "model_selection.json").read_text()),
    }
    for name in [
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
        "policy_sensitivity",
    ]:
        table = pd.read_csv(OUT / f"{name}.csv", keep_default_na=name != "raw_label_agreement")
        if name == "data_quality_report":
            table = table[table.deliveries.gt(0)]
        meta[name] = json.loads(table.to_json(orient="records"))

    matrix = np.array(list(cols.values()), dtype="<i4")
    packed = base64.b64encode(gzip.compress(matrix.tobytes(), compresslevel=3, mtime=0)).decode()

    obs = pd.read_parquet(DATA / "observations.parquet", columns=["record_id", "patch"])
    assert obs.record_id.equals(d.record_id)
    queued_patch = (
        (d.Replay_rank.gt(0) | d.Forward_rank.gt(0) | d.Unseen_rank.gt(0))
        & d.patch_valid.eq(1)
    )
    patch_indices = np.flatnonzero(queued_patch).astype("<i4")
    if len(patch_indices):
        patch_arrays = [
            np.asarray(orjson.loads(s), dtype="uint8").reshape(64)
            for s in obs.loc[queued_patch, "patch"]
        ]
        patch_bytes = np.concatenate(patch_arrays)
    else:
        patch_bytes = np.empty(0, dtype="uint8")
    packed_patch_idx = base64.b64encode(
        gzip.compress(patch_indices.tobytes(), compresslevel=3, mtime=0)
    ).decode()
    packed_patch_bytes = base64.b64encode(
        gzip.compress(patch_bytes.tobytes(), compresslevel=3, mtime=0)
    ).decode()

    (ROOT / "dashboard/observations.js").write_text(
        "const meta="
        + json.dumps(meta, separators=(",", ":"))
        + ';\nlet packed="'
        + packed
        + '";\nlet patchIdx="'
        + packed_patch_idx
        + '";\nlet patchBytes="'
        + packed_patch_bytes
        + '";\n'
    )
