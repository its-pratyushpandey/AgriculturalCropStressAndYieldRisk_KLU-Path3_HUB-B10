import time
import numpy as np
import pandas as pd
from common import (
    DATA,
    OUT,
    Y,
    Z,
    IDS,
    SEED,
    SENSORS,
    MISS_COST,
    FALSE_ALARM_COST,
    VISIT_COST,
    save,
    capacity,
    timing,
)
from models import DRIVERS

STRATEGIES = ["No visits", "Random", "Cost only", "Guarded", "Coverage floor"]
STATES = ["Complete", "Partial", "Weak"]
SCOPES = ["Replay", "Forward", "Unseen"]
ACTION_COST = VISIT_COST + FALSE_ALARM_COST
SWING = MISS_COST + FALSE_ALARM_COST


def states(d):
    out = d.copy()
    flags = [
        (d[SENSORS].isna().any(axis=1), "Sensor gap"),
        (d.no_history.eq(1), "First observation"),
        (d.conflicting_delivery, "Delivery conflict"),
        (d.group_reason.eq("outside training radius"), "Atypical history"),
        (d.thin, "Less reliable calibration"),
        (d.group_reason.eq("refits disagree"), "Unstable group"),
        (d.prior_count.lt(3) & d.prior_count.gt(0), "Short history"),
        (d.crop_type.eq("unspecified"), "Unknown crop"),
        (d.note_suspicious.eq(1), "Text screened"),
        (d.note_missing.eq(1) & d.note_suspicious.eq(0), "No field note"),
        (d.patch_valid.eq(0), "Patch unavailable"),
    ]
    out["state"] = np.select(
        [
            np.logical_or.reduce([x for x, _ in flags[:5]]),
            np.logical_or.reduce([x for x, _ in flags[5:]]),
        ],
        ["Weak", "Partial"],
        default="Complete",
    )
    reason = pd.Series("", index=d.index)
    for flag, label in flags:
        reason.loc[flag] += label + " · "
    out["reason"] = reason.str.rstrip(" ·").replace("", "All inputs available")
    return out


def context(f, p):
    assert f.record_id.equals(p.record_id) and {Y, Z}.isdisjoint(p)
    keep = (
        IDS
        + [
            "source_row",
            "split",
            "segment",
            "group_reason",
            "prior_count",
            "no_history",
            "conflicting_delivery",
            "patch_valid",
            "note_missing",
            "note_suspicious",
            "gap_days",
            "pixel_mean",
            "pixel_sd",
            "pixel_diag_contrast",
            "soil_moisture_pct_mean3",
            "canopy_index_mean3",
            "soil_moisture_pct_mean7",
            "canopy_index_mean7",
        ]
        + SENSORS
    )
    d = states(f[keep].join(p.drop(columns="record_id")))
    d["skip"] = MISS_COST * d.risk
    d["visit"] = ACTION_COST - FALSE_ALARM_COST * d.risk
    d["gain"] = d.skip - d.visit
    d["gain_stress_test"] = SWING * (d.risk - d.margin).clip(lower=0) - ACTION_COST
    np.testing.assert_allclose(d.gain, SWING * d.risk - ACTION_COST, atol=1e-9)
    return d


def plan(batch, ratio=0.05):
    assert {Y, Z}.isdisjoint(batch.columns)
    # Give each segment a small minimum, then maximize the remaining expected savings.
    cap = capacity(len(batch))
    d = batch.sort_values(
        ["gain", "margin", "loss", "record_id"], ascending=[False, True, False, True]
    )
    ok = d.gain.gt(0)
    groups = d.groupby("segment")
    minimum = np.floor(groups.record_id.transform("size") * cap * ratio / len(d)).astype(int)
    floor = ok & groups.cumcount().lt(minimum)
    chosen = ok & ~floor
    chosen = floor | (chosen & chosen.cumsum().le(cap - int(floor.sum())))
    assert chosen.sum() <= cap
    cost = ok & ok.cumsum().le(cap)
    picks = pd.DataFrame(
        {
            "No visits": False,
            "Random": False,
            "Cost only": cost,
            "Coverage floor": chosen,
            "reserved": chosen & ~cost,
        },
        index=d.index,
    )
    conservative = d[d.gain_stress_test.gt(0)].nlargest(cap, "gain_stress_test")
    picks["Guarded"] = picks.index.isin(conservative.index)
    seed = SEED + int(d.observed_at.min().dayofyear)
    picks.loc[np.random.default_rng(seed).choice(d.index, size=cap, replace=False), "Random"] = True
    picks["rank"] = np.where(chosen, chosen.cumsum(), 0)
    assert (picks[STRATEGIES].sum() <= cap).all()
    return picks


def evaluate(d, picks, scope, outcomes, cap):
    rows = []
    for name in STRATEGIES:
        mask = picks[name].reindex(d.index)
        expected = np.where(mask, d.visit, d.skip).sum()
        row = dict(
            scope=scope,
            strategy=name,
            eligible=len(d),
            slots=cap,
            visits=mask.sum(),
            share=mask.mean(),
            expected_cost=expected,
            expected_saving=d.skip.sum() - expected,
        )
        if outcomes is not None:
            actual = d.record_id.map(outcomes)
            unknown = actual.isna()
            hits = (mask & actual.eq(1)).sum()
            missed = (~mask & actual.eq(1)).sum()
            false = (mask & actual.eq(0)).sum()
            unresolved = (mask & unknown).sum()
            field = VISIT_COST * mask.sum() + FALSE_ALARM_COST * false
            cost = field + MISS_COST * missed
            base = MISS_COST * (missed + hits)
            row.update(
                known=int(actual.notna().sum()),
                captured=hits,
                missed=missed,
                unnecessary=false,
                unknown_visits=unresolved,
                field_cost=field,
                miss_cost=missed * MISS_COST,
                accounted_cost=cost,
                cost_upper=cost
                + MISS_COST * (unknown & ~mask).sum()
                + FALSE_ALARM_COST * unresolved,
                saving_low=base - cost - FALSE_ALARM_COST * unresolved,
                saving_high=base - cost + MISS_COST * unresolved,
            )
        rows.append(row)
    return rows


def scopes(d):
    return [d, d[d.split.eq("temporal")], d[d.split.eq("unseen")]]


def policy(f, p):
    t = time.perf_counter()
    d = context(f, p)
    plan_frames = []
    daily = []
    for name, g in zip(SCOPES, scopes(d)):
        batches = g.groupby("observed_at") if name == "Forward" else [("All", g)]
        selections = []
        for date, batch in batches:
            pick = plan(batch)
            selections.append(pick)
            daily.append(
                dict(
                    scope=name,
                    batch=str(date)[:10],
                    eligible=len(batch),
                    limit=capacity(len(batch)),
                    visits=(pick["rank"] > 0).sum(),
                )
            )
        plan_frames.append(pd.concat(selections))
    # Nothing above this point can access future labels.
    labels = pd.read_parquet(DATA / "outcomes.parquet").set_index("record_id")[Y]
    costs = []
    schedule = save(pd.DataFrame(daily), "capacity.csv")
    for name, g, picks in zip(SCOPES, scopes(d), plan_frames):
        cap = schedule.loc[schedule.scope.eq(name), "limit"].sum()
        costs.extend(evaluate(g, picks, name, None if name == "Replay" else labels, cap))
        d.loc[g.index, name + "_rank"] = picks["rank"].reindex(g.index)
        d.loc[g.index, name + "_reserve"] = picks.reserved.reindex(g.index).astype("int8")
    costs = save(pd.DataFrame(costs), "costs.csv")
    for name in SCOPES:
        for suffix in ["_rank", "_reserve"]:
            col = name + suffix
            d[col] = d[col].fillna(0).astype("int32")
    d["action"] = np.where(d.state.eq("Weak"), "Verify inputs first", "Check conditions")
    columns = ["record_id", "state", "reason", "gain", "gain_stress_test", "action"] + [
        n + s for n in SCOPES for s in ["_rank", "_reserve"]
    ]
    d[columns].to_parquet(OUT / "decisions.parquet", compression="zstd", index=False)
    q = d[d.Replay_rank > 0].sort_values("Replay_rank").copy()
    assert q.Replay_rank.to_list() == list(range(1, len(q) + 1)) and len(q) <= capacity(len(d))
    save(
        q[
            ["Replay_rank"]
            + IDS
            + [
                "risk",
                "loss",
                "upper",
                "watch",
                "severe_upper",
                "state",
                "reason",
                "action",
                "gain",
                "gain_stress_test",
                "Replay_reserve",
                "segment",
            ]
            + DRIVERS
        ],
        "review_queue.csv",
    )
    timing("Capacity allocation and decisions", t, len(d))
    return d, costs


def load_decisions():
    f = pd.read_parquet(DATA / "analytical.parquet")
    d = context(f, pd.read_parquet(OUT / "predictions.parquet"))
    ranks = pd.read_parquet(OUT / "decisions.parquet")
    assert ranks.record_id.equals(d.record_id)
    return d.join(ranks[[k for k in ranks if k not in d]])
