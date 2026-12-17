import sys, time, resource, hashlib, json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW, DATA, OUT, REPORT, MODEL = [ROOT / p for p in ("data", "data", "results", "results", "models")]
SEED = 404
Y = "stress_event_next_7d"
Z = "yield_loss_pct_next_7d"
SENSORS = ["soil_moisture_pct", "air_temperature_c", "rainfall_mm", "canopy_index", "growth_day"]
LIMITS = [(0, 100), (-80, 70), (0, 2000), (0, 1), (0, 366)]
IDS = ["record_id", "plot_id", "farm_id", "observed_at", "crop_type"]


def load_context():
    defaults = {
        "valid_farms": [f"G0{i}" for i in range(1, 9)],
        "capacity_rate": 0.15,
        "miss_cost": 60,
        "false_alarm_cost": 4,
        "visit_cost": 1,
        "horizon_days": 7,
    }
    ctx_path = DATA / "Business_Context.json"
    if ctx_path.is_file():
        loaded = json.loads(ctx_path.read_text(encoding="utf-8"))
        defaults.update({k: v for k, v in loaded.items() if k in defaults})
        defaults["context_source"] = "Business_Context.json"
    else:
        defaults["context_source"] = "UC04 PDF defaults (Business_Context.json absent)"
    return defaults


CONTEXT = load_context()
VALID_FARMS = tuple(CONTEXT["valid_farms"])
CAPACITY_RATE = float(CONTEXT["capacity_rate"])
MISS_COST = int(CONTEXT["miss_cost"])
FALSE_ALARM_COST = int(CONTEXT["false_alarm_cost"])
VISIT_COST = int(CONTEXT["visit_cost"])
HORIZON_DAYS = int(CONTEXT["horizon_days"])


def save(frame, name, folder=OUT):
    frame.to_csv(folder / name, index=False)
    return frame


def read(name, folder=OUT):
    return pd.read_csv(folder / name)


def parquet(frame, name):
    frame.to_parquet(DATA / name, index=False, compression="zstd")


def digest(path):
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if sys.platform == "darwin" else 1024
    )


def timing(name, start, n):
    elapsed = time.perf_counter() - start
    path = REPORT / "benchmarks.csv"
    a = read(path.name, REPORT) if path.exists() else pd.DataFrame(columns=["stage"])
    a = a[a.stage != name].to_dict("records")
    a.append(
        dict(
            stage=name,
            seconds=elapsed,
            rows=n,
            rows_per_second=n / elapsed,
            process_peak_MiB=peak(),
        )
    )
    save(pd.DataFrame(a), path.name, REPORT)


def numeric(series, field):
    low, high = LIMITS[SENSORS.index(field)]
    v = pd.to_numeric(
        series.astype("string").str.strip().str.replace(",", ".", regex=False), errors="coerce"
    ).astype(float)
    return v.where(v.between(low, high) & ((field != "growth_day") | v.mod(1).eq(0)))


def capacity(n):
    if CAPACITY_RATE == 0.15:
        return int(n) * 15 // 100
    return int(int(n) * CAPACITY_RATE)
