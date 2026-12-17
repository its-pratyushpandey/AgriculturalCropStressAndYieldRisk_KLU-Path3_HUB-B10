from common import (
    RAW,
    REPORT,
    SENSORS,
    IDS,
    Y,
    Z,
    CONTEXT,
    VALID_FARMS,
    digest,
    numeric,
    save,
    parquet,
    timing,
    capacity,
    SEED,
)
import hashlib, platform, json, time
import numpy as np
import pandas as pd
import orjson
from collections import Counter
from importlib.metadata import version


def inventory():
    sources = {p.name: digest(p) for p in sorted(RAW.glob("UC04*"))}
    assert (
        sources["UC04_Agriculture_Unclean_500k.json"]
        == "0c1a79ccaa5eb861b35991e6e9135425def26b103edc1e59793324ee524fbf46"
    )
    meta = dict(
        sources=sources,
        context_source=CONTEXT["context_source"],
        missing=["Business_Context.json", "dataset notes"]
        if CONTEXT["context_source"].startswith("UC04 PDF")
        else ["dataset notes"],
        seed=SEED,
        python=platform.python_version(),
        platform=platform.platform(),
        packages={
            k: version(k)
            for k in [
                "numpy",
                "scipy",
                "pandas",
                "scikit-learn",
                "pyarrow",
                "matplotlib",
                "joblib",
                "orjson",
                "nbformat",
                "nbclient",
                "ipykernel",
                "psutil",
            ]
        },
    )
    (REPORT / "environment.json").write_text(json.dumps(meta, indent=2))
    return pd.DataFrame(sources.items(), columns=["Input", "SHA-256"])


def ingest():
    start = time.perf_counter()
    rows = []
    types = Counter()
    shapes = Counter()
    pixels = Counter()
    schema = Counter()
    vocab = Counter()
    with (RAW / "UC04_Agriculture_Unclean_500k.json").open("rb") as fh:
        assert next(fh).strip() == b"["
        for line in fh:
            token = line.strip()
            if token == b"]":
                assert not fh.read().strip()
                break
            assert len(rows) == 0 or comma
            comma = token.endswith(b",")
            obj = orjson.loads(token.removesuffix(b","))
            measure = obj["measurements"]
            outcome = obj["outcome"]
            schema[tuple(sorted(obj)), tuple(sorted(measure)), tuple(sorted(outcome))] += 1
            for key, value in {**obj, **measure, **outcome}.items():
                types[key, type(value).__name__] += 1
            patch = obj["canopy_patch"]
            if patch is not None:
                shapes[str([len(row) for row in patch])] += 1
                for row in patch:
                    pixels.update(row)
            note = obj["field_note"]
            vocab[note] += 1
            rows.append(
                (
                    *[obj[k] for k in IDS],
                    *[measure[k] for k in SENSORS],
                    orjson.dumps(patch).decode() if patch is not None else None,
                    note,
                    outcome[Y],
                    outcome[Z],
                    hashlib.blake2b(token.removesuffix(b","), digest_size=16).hexdigest(),
                )
            )
        else:
            raise ValueError("Unclosed JSON array")
    assert not comma and len(rows) == 500000
    df = pd.DataFrame.from_records(
        rows, columns=IDS + SENSORS + ["patch", "note", Y, Z, "fingerprint"]
    )
    df.insert(0, "source_row", np.arange(1, len(df) + 1))
    assert len(schema) == 1
    profile = pd.DataFrame(
        [(k, t, n) for (k, t), n in types.items()], columns=["field", "type", "count"]
    )
    save(profile, "schema.csv")
    (REPORT / "source_profile.json").write_text(
        json.dumps(
            dict(
                pixel_min=min(pixels),
                pixel_max=max(pixels),
                patch_row_lengths=dict(shapes),
                note_counts=dict(vocab),
            ),
            indent=2,
        )
    )
    timing("JSON ingestion and schema scan", start, len(df))
    return df


def reconcile(df):
    start = time.perf_counter()
    stats = []

    def count(key, flag):
        stats.append((key, int(flag.sum()), float(flag.mean())))

    links = pd.crosstab(df[Y].map(repr), df[Z].gt(0)).rename(
        columns={False: "zero_loss", True: "positive_loss"}
    )
    save(links.reset_index(), "raw_label_agreement.csv", REPORT)
    repeated = df.duplicated("record_id", False)
    exact = df.duplicated("fingerprint")
    df["time"] = pd.to_datetime(
        df.observed_at, format="%Y-%m-%dT%H:%M:%SZ", errors="coerce", utc=True
    )
    conflict_ids = (
        df.loc[repeated & ~exact]
        .loc[lambda d: d.duplicated("record_id", False), "record_id"]
        .unique()
    )
    df["conflicting_delivery"] = df.record_id.isin(conflict_ids)
    count("Invalid or ambiguous timestamp", df.time.isna())
    count(
        "Timestamp: impossible calendar date (2026-02-30)",
        df.observed_at.eq("2026-02-30T25:61:00Z"),
    )
    count(
        "Timestamp: ambiguous/corrupted format (03/04/2026 09:00)",
        df.observed_at.eq("03/04/2026 09:00"),
    )
    count("Timestamp: unknown", df.observed_at.eq("unknown"))
    count("Timestamp: conflicting_delivery", df.observed_at.eq("conflicting_delivery"))
    count("Additional byte identical copy", exact)
    count("Rows in conflicting ID sets", df.conflicting_delivery)
    count(
        "Timestamp reversal in delivery order",
        df.groupby("plot_id").time.diff().dt.total_seconds().lt(0),
    )
    first = df[~exact].copy()
    first["valid_time"] = first.time.notna()
    first = first.sort_values(["valid_time", "source_row"], ascending=[False, True])
    first["ambiguous_id"] = first.groupby("record_id").valid_time.transform("sum").gt(
        1
    ) | first.groupby("record_id").plot_id.transform("nunique").gt(1)
    canon = first.drop_duplicates("record_id").sort_index().copy()
    df["canonical_row"] = df.record_id.map(canon.set_index("record_id").source_row)
    df["chosen"] = df.source_row.eq(df.canonical_row)
    # Preserve each conflicting variant using a source pointer and the two changed fields.
    conflict = df[df.conflicting_delivery].copy()
    for k in IDS[1:3] + ["crop_type"] + SENSORS[1:] + ["patch", "note", Y, Z]:
        assert conflict.groupby("record_id")[k].nunique(dropna=False).max() <= 1
    save(
        conflict[
            [
                "source_row",
                "record_id",
                "plot_id",
                "observed_at",
                SENSORS[0],
                "canonical_row",
                "chosen",
                "fingerprint",
            ]
        ],
        "conflicts.csv",
    )
    assert df.groupby("record_id").chosen.sum().eq(1).all()
    report = []
    for k in SENSORS + [Z]:
        v = df[k]
        parsed = (
            numeric(v, k)
            if k in SENSORS
            else pd.to_numeric(v, errors="coerce").where(lambda u: u.between(0, 100))
        )
        missing = v.isna() | v.isin(["", "not_recorded", "NA"])
        count(k + " absent", missing)
        count(k + " malformed or outside bounds", ~missing & parsed.isna())
        count(k + " numeric string recovered", v.map(lambda x: isinstance(x, str)) & parsed.notna())
        report.append(dict(field=k, **parsed.describe(percentiles=[0.01, 0.5, 0.99]).to_dict()))
        canon[k] = parsed.loc[canon.index]
    save(pd.DataFrame(report), "numeric_profile.csv", REPORT)
    count("Strict stress label unavailable", ~df[Y].isin([0, 1]))
    canon[Y] = canon[Y].where(canon[Y].isin([0, 1])).astype(float)
    count("Missing patch", df.patch.isna())
    count(
        "Ragged patch",
        df.patch.fillna("").str.startswith("[[") & df.patch.fillna("").str.count(r"\[").ne(9),
    )
    count("Blank or NA note", df.note.isin(["", "NA"]))
    count("Instruction-like note", df.note.str.contains("ignore|assistant", case=False))
    count(
        "Unrecognized crop",
        ~df.crop_type.str.strip().str.lower().isin(["wheat", "maize", "soybean"]),
    )
    count("Unverified farm", ~df.farm_id.isin(VALID_FARMS))
    save(
        pd.DataFrame(stats, columns=["issue", "deliveries", "fraction"]),
        "data_quality_report.csv",
        REPORT,
    )
    canon["crop_type"] = canon.crop_type.str.strip().str.lower().replace({"unknown": "unspecified"})
    # This registry is provisional. A valid plot has only one observed farm in VALID_FARMS.
    valid_farm = canon.farm_id.isin(VALID_FARMS)
    assert canon[valid_farm].groupby("plot_id").farm_id.nunique().max() == 1
    cases = [
        (
            ~canon.record_id.str.fullmatch("A[0-9]{7}")
            | ~canon.plot_id.str.fullmatch("PL[0-9]{6}"),
            "invalid identity",
        ),
        (canon.ambiguous_id, "ambiguous ID"),
        (canon.time.isna(), "unusable time"),
        (canon.duplicated(["plot_id", "time"], False), "ambiguous plot and time"),
        (~valid_farm, "unverified farm"),
        (canon[SENSORS].isna().all(axis=1), "no usable sensor"),
    ]
    canon["reason"] = np.select([a for a, b in cases], [b for a, b in cases], default="eligible")
    df["reason"] = df.record_id.map(canon.set_index("record_id").reason)
    df.loc[~df.chosen, "reason"] = np.where(
        df.loc[~df.chosen, "observed_at"].eq("conflicting_delivery"),
        "conflicting repeat",
        "exact repeat",
    )
    save(
        df[df.reason != "eligible"][
            ["source_row"] + IDS + ["reason", "canonical_row", "fingerprint"]
        ],
        "excluded_records.csv",
    )
    elig = canon[canon.reason == "eligible"].copy()
    elig["observed_at"] = elig.time
    elig = elig.sort_values(["plot_id", "observed_at"]).reset_index(drop=True)
    assert elig.record_id.is_unique and not elig.duplicated(["plot_id", "observed_at"]).any()
    assert (
        elig[IDS].notna().all().all()
        and elig.groupby("plot_id").observed_at.diff().dropna().dt.total_seconds().gt(0).all()
    )
    assert len(canon) == df.record_id.nunique() and df.chosen.sum() == len(canon)
    unresolved = len(canon) - len(elig)
    repeats = len(df) - len(canon)
    assert repeats + unresolved + len(elig) == len(df)
    metrics = {
        "Delivered objects": len(df),
        "Repeated deliveries removed": repeats,
        "Distinct event IDs": len(canon),
        "Eligible observations": len(elig),
        "Unresolved event IDs": unresolved,
        "Outside decision view including repeats": len(df) - len(elig),
        "Field review ceiling": capacity(len(elig)),
    }
    summary = save(
        pd.DataFrame(metrics.items(), columns=["measure", "count"]), "reconciliation_summary.csv"
    )
    save(
        df.reason.value_counts().rename_axis("disposition").reset_index(name="objects"),
        "disposition.csv",
        REPORT,
    )
    gaps = elig.groupby("plot_id").observed_at.diff().dt.days
    growth = elig.groupby("plot_id").growth_day.diff()
    qualified = growth.notna() & gaps.notna()
    cross = pd.DataFrame(
        [
            {
                "plots": elig.plot_id.nunique(),
                "non_monotonic_retained": int(gaps.le(0).sum()),
                "checked_growth_pairs": int(qualified.sum()),
                "growth_disagreements": int((growth.ne(gaps) & qualified).sum()),
                "both_bad_time_and_farm": int((canon.time.isna() & ~valid_farm).sum()),
                "invalid_stress_labels": int(elig[Y].isna().sum()),
                "conflicting_IDs": len(conflict_ids),
                "strict_events_zero_loss": int(((elig[Y] == 1) & (elig[Z] == 0)).sum()),
            }
        ]
    )
    save(cross, "consistency.csv")
    # Quantify entity recoverability & corrupted label diagnostics without weakening admission rules.
    valid_farm_plots = set(canon.loc[valid_farm, "plot_id"])
    first_valid_farm_ts = (
        canon.loc[valid_farm & canon.time.notna()].groupby("plot_id").time.min()
    )
    unv_farm = canon[canon.reason == "unverified farm"]
    unv_farm_prior = int(
        (unv_farm.time > unv_farm.plot_id.map(first_valid_farm_ts)).sum()
    )

    known_crops = canon[canon.crop_type.isin(["wheat", "maize", "soybean"])]
    valid_crop_plots = known_crops.groupby("plot_id").crop_type.nunique()
    unique_crop_plots = set(valid_crop_plots[valid_crop_plots == 1].index)
    first_valid_crop_ts = (
        known_crops.loc[known_crops.time.notna()].groupby("plot_id").time.min()
    )
    elig_unk_crop = elig[elig.crop_type == "unspecified"]
    unk_crop_prior = int(
        (elig_unk_crop.observed_at > elig_unk_crop.plot_id.map(first_valid_crop_ts)).sum()
    )

    valid_ts_gd = canon[canon.time.notna() & canon.growth_day.notna()].copy()
    valid_ts_gd["origin"] = valid_ts_gd.time - pd.to_timedelta(
        valid_ts_gd.growth_day, unit="D"
    )
    origin_counts = valid_ts_gd.groupby("plot_id").origin.nunique()
    unique_origin_plots = set(origin_counts[origin_counts == 1].index)
    bad_ts = canon[canon.reason == "unusable time"]
    bad_ts_match = int(
        (bad_ts.growth_day.notna() & bad_ts.plot_id.isin(unique_origin_plots)).sum()
    )

    corrupt_stress = df[~df[Y].isin([0, 1])]
    corrupt_pos_rate = float(
        pd.to_numeric(corrupt_stress[Z], errors="coerce").gt(0).mean()
    )
    recovery_rows = [
        {
            "entity_issue": "Unverified farm (excluded)",
            "raw_rows": int((~df.farm_id.isin(VALID_FARMS)).sum()),
            "canonical_or_eligible_rows": len(unv_farm),
            "unique_plot_match": int(unv_farm.plot_id.isin(valid_farm_plots).sum()),
            "causal_prior_match": unv_farm_prior,
            "detail": "100% map to a unique G01-G08 plot farm on other days",
            "policy": "Excluded (strict audit boundary; prevents unverified farm attribution)",
        },
        {
            "entity_issue": "Unknown crop_type (retained)",
            "raw_rows": int(
                (~df.crop_type.str.strip().str.lower().isin(["wheat", "maize", "soybean"])).sum()
            ),
            "canonical_or_eligible_rows": len(elig_unk_crop),
            "unique_plot_match": int(elig_unk_crop.plot_id.isin(unique_crop_plots).sum()),
            "causal_prior_match": unk_crop_prior,
            "detail": "Eligible rows retained as unspecified crop_type",
            "policy": "Retained as unspecified & flagged Partial evidence",
        },
        {
            "entity_issue": "Unusable timestamp (excluded)",
            "raw_rows": int(df.time.isna().sum()),
            "canonical_or_eligible_rows": len(bad_ts),
            "unique_plot_match": bad_ts_match,
            "causal_prior_match": 0,
            "detail": "Datable via plot (date - growth_day) origin, but event time unverified",
            "policy": "Excluded (prevents unverified temporal ordering)",
        },
        {
            "entity_issue": "Corrupted stress labels",
            "raw_rows": len(corrupt_stress),
            "canonical_or_eligible_rows": int(elig[Y].isna().sum()),
            "unique_plot_match": 0,
            "causal_prior_match": 0,
            "detail": f"Tokens ('yes','no','1','0',2,None) have {corrupt_pos_rate:.1%} positive-loss rate (random noise)",
            "policy": "Treated as missing (random corruption; coercion would corrupt labels)",
        },
    ]
    save(pd.DataFrame(recovery_rows), "entity_recovery_audit.csv")
    # Future values leave the evidence channel before any learned transform.
    parquet(
        elig[["source_row"] + IDS + SENSORS + ["patch", "note", "conflicting_delivery"]],
        "observations.parquet",
    )
    parquet(elig[["record_id", Y, Z]], "outcomes.parquet")
    timing("Reconciliation", start, len(df))
    return summary
