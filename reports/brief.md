# Fieldbook · Sponsor brief
**Use the queue for a supervised shadow simulation. Defer live field dispatch.**

The field team can review at most 15% of eligible observations. On the 21-day forward holdout, the proposed review queue (Model `B`) captured **5,345 of 20,252 known stress events** (26.4% recall), while **14,907 known events remained outside the ceiling**. A low score should never be treated as evidence that a plot is safe.

## Where the visits go

| Decision view | Observations | Reviews | Share |
|---|---:|---:|---:|
| Full historical replay | 468,421 | 70,263 | 15.00% |
| Forward test · daily limits | 86,488 | 12,964 | 14.99% |
| Unseen plots | 93,610 | 14,041 | 15.00% |

From 500,000 raw deliveries, 8,000 exact repeats, 2,000 conflicting repeats, 10,784 unusable timestamps, and 10,795 unverified-farm records were separated into traceable audit logs, leaving **468,421 eligible observations** across 19,600 plots. All 10,908 corrupted non-binary stress labels are excluded from stress accuracy metrics rather than guessed.

## What the extra group checks buy

Pure cost-only ranking found **5,377** known events on later dates, **zero** of them in the `Greener` group. Allocating up to a 5% group minimum redirected 336 visits to `Greener` plots, capturing **88 greener-group events** (1.3% group recall) while trading away 118 `Drier` and 2 `Unassigned` hits. Total known hits shifted to **5,345** and accounted cost rose by **2,048 units** (`936,680` vs `934,632`).

Under the UC04 schedule (60 units per miss, 1 per visit, 4 extra per false alarm), the daily queue saves **277,260–296,140 units** compared with no visits on the forward holdout (reflecting uncertainty across 295 reviewed records lacking usable binary stress labels). Choose cost-only ranking if expected cost savings are the sole priority.

## Modality tradeoffs and uncertainty

Recent soil moisture and canopy readings drive most predictive separation (`Drier` averages 26.1% moisture, 0.57 canopy, 33.8% stress, and 5.28% mean yield loss; `Greener` averages 36.2% moisture, 0.75 canopy, 15.0% stress, and 1.42% mean loss). Across all eligible rows, the regularized linear history model (`B`) outperforms `A`, `C`, `D`, `HGB-B`, and `HGB-D` on overall average precision and parsimony. However, on rows where valid 8×8 canopy patches coincide with missing moisture/canopy sensors, visual patch features improve discrimination (`B+patch` forward AP 0.4046 vs 0.3975 for `B`) and `HGB-D` lowers sensor-outage sensitivity (`2.90 pp` mean shift when four sensors drop vs `7.86 pp` for `B`).

| Model B (CQR uncertainty) | Forward test | Unseen plots |
|---|---:|---:|
| Average precision | 0.3762 | 0.3630 |
| ROC AUC | 0.6778 | 0.6764 |
| Loss MAE (percentage points) | 4.49 | 4.15 |
| Marginal 90% loss coverage | 90.3% | 90.4% |
| Marginal 90% coverage when loss ≥ 20% | 17.0% | 12.8% |
| Conditional 90% event ceiling when loss ≥ 20% | 48.6% | 42.1% |

Because zero-loss days dominate the marginal distribution, tail losses (`≥ 20%`) remain substantially under-covered even with conformalized quantile regression and conditional severity ceilings.

## Pre-pilot gates & limitations

1. **Supply `Business_Context.json` and confirm the farm register** (`G01`–`G08` defaults were used because `Business_Context.json` and dataset notes were absent).
2. **Validate across independent seasons** and randomly audit skipped plots to measure true field prevalence.
3. **Add operational routing constraints** (travel distance and repeat-visit limits are absent from the simulation).
4. **Keep untrusted text isolated** (all 28 prompt-injection tests produced `0.0` prediction change).
5. **No diagnosis or treatment claim:** All 500,000 records, 8×8 canopy arrays, and 7-day outcomes are synthetic and deliberately unclean; historical simulated associations do not establish agronomic efficacy or crop disease diagnosis.

[Open the interactive dashboard](../dashboard/index.html) · [Review requirement audit](audit.md) · [Explore subgroup errors](../results/subgroups.csv)
