# 🌾 Agricultural Crop Stress and Yield Risk
### Fieldbook · Calibo UC04 Decision-Support System — Team **HUB B10**

> **Team:** `HUB B10` · **Runtime:** `69.3s` End-to-End (`Python 3.12`) · **Scale:** `500,000` Raw Deliveries → `468,421` Eligible · **Safety:** `28/28` Prompt-Injection `PASS` (`0.0` Shift) · **UI:** `107/107` Offline Browser Checks

[Open Offline Dashboard](dashboard/index.html) · [Sponsor Brief](reports/brief.md) · [Requirement Audit](reports/audit.md) · [Use Case Specification](data/UC04_Use_Case.pdf)

---

## 1. Project Title & Executive Summary

**Project Title:** **Agricultural Crop Stress and Yield Risk** (*Fieldbook · Calibo UC04*)

Every day, agricultural field teams can only inspect a small fraction of monitored crop plots—at most **15%** of incoming observations. When raw field telemetry arrives messy, duplicated, out of order, partially missing, or mixed with untrusted text notes, teams need a reliable way to decide **which plots need attention first** without getting fooled by bad data or hidden text prompts.

**Fieldbook** solves this end-to-end. Starting from `500,000` deliberately unclean JSON records across `19,600` plots, the system cleans and audits every delivery, builds strictly leak-free 7-visit plot histories, predicts **7-day crop stress risk** and **expected yield loss (%)** with calibrated uncertainty bounds, and produces a **15%-capacity field inspection queue** packaged into a zero-server offline web dashboard.

> [!IMPORTANT]
> **Release Recommendation — Supervised Shadow Simulation Only (Defer Live Field Dispatch):**
> On the 21-day forward holdout, our recommended **Coverage floor** queue (Model `B`) captures **5,345 of 20,252 known stress events** (`26.4%` recall) and saves **277,260–296,140 cost units** versus doing no visits. However, **14,907 known events (`73.6%`)** fall outside the 15% inspection ceiling, and severe tail losses (`≥ 20%`) remain under-covered. **A low risk score must never be treated as proof that a plot is safe.** Use Fieldbook in shadow mode until the pre-pilot gates in Section 9 are cleared.

### At-a-Glance Highlights
- **Complete Data Traceability:** Every single one of the `500,000` delivered JSON objects is accounted for once (`468,421` eligible + `31,579` quarantined with `source_row` audit logs).
- **Strong, Parsimonious Core Model:** Regularized linear history Model **`B`** (`44` features) beats complex baselines across all eligible rows (Forward AP `0.3762`, ROC `0.6778`, ECE `0.0045`; `1.93s` fit), paired with tree challenger **`HGB-D`** for sensor-outage robustness.
- **Zero-Trust Security & Resilience:** A strict 6-phrase note allow-list achieves **`28/28 PASS`** (`0.0` prediction change across 7 prompt-injection attacks), alongside **`46/46`** automated failure and visual-fallback stress tests.
- **Zero-Server Product Experience:** Open [dashboard/index.html](dashboard/index.html) directly in Chrome—no backend, network, or login required (`107/107` automated UI checks passing).

---

## 2. Team Name & Roles (**HUB B10**)

| Member | Name | Assigned Role | Key Responsibilities & Owned Deliverables |
| :---: | :--- | :--- | :--- |
| **Member 1** | **Katta Rachna Chowdary** | **Data Engineering & Reconciliation Lead** | Built 500k streaming JSON ingestion, BLAKE2b deduplication (`8,000` exact / `2,000` conflicting), sensor & schema validation, entity recovery auditing, and strict separation of raw observations from future outcomes ([src/audit.py](src/audit.py), [Notebook 01](notebooks/01_Data_Reconciliation_and_Audit.ipynb)). |
| **Member 2** | **Pratyush Kumar Pandey** | **Core Tabular & Sequential ML Lead** | Engineered strictly causal 7-visit plot histories (`shift(1..7)`), dual-embargo temporal & unseen-plot splits, K-Means plot condition segmentation (`Drier` / `Greener` / `Unassigned`), and calibrated tabular models `A` and `B` ([src/features.py](src/features.py), [src/models.py](src/models.py), [Notebook 02](notebooks/02_Feature_Engineering_and_Plot_Segmentation.ipynb), [Notebook 03](notebooks/03_Multimodal_Ablation_and_Modeling.ipynb)). |
| **Member 3** | **Vandana Illipilla** | **Multimodal & Security Lead** | Extracted `8×8` canopy patch spatial features (`B+patch`, `D`, `HGB-D`), quantified missing-sensor visual fallback gains, enforced the 6-phrase note allow-list sanitizer, and ran 46 input-failure and 28 prompt-injection tests ([src/features.py](src/features.py), [src/failures.py](src/failures.py), [Notebook 03](notebooks/03_Multimodal_Ablation_and_Modeling.ipynb), [Notebook 05](notebooks/05_Failure_Analysis_and_Readiness_Tests.ipynb)). |
| **Member 4** | **Pratik Pattewar** | **Cost Optimization, Uncertainty & Error Lead** | Implemented Conformalized Quantile Regression (`upper`, `watch`) and conditional 90% severity ceilings (`severe_upper`), expected-cost ranking under the 15% visit cap, 5-strategy policy evaluation, 0%–20% group-floor sensitivity sweeps, and subgroup/bootstrap error audits ([src/models.py](src/models.py), [src/decisions.py](src/decisions.py), [src/failures.py](src/failures.py), [Notebook 04](notebooks/04_Cost_Optimization_and_Review_Queue.ipynb), [Notebook 05](notebooks/05_Failure_Analysis_and_Readiness_Tests.ipynb)). |
| **Member 5** | **V Dinesh Reddy** | **Product UI, Integration & Sponsor Report Lead** | Built the responsive 5-tab offline Fieldbook dashboard, compressed client payload exporter (stripping raw notes and outcomes), 107-check Chrome/Playwright UI test suite, sponsor brief, requirement audit, and end-to-end verification ([dashboard/](dashboard/index.html), [src/export.py](src/export.py), [tests/dashboard.cjs](tests/dashboard.cjs), [run_all.py](run_all.py), [verify.py](verify.py)). |

---

## 3. Repository & Submission Structure

```text
Calibo_UC04_Final/
├── README.md                  # Project overview, team, methodology, and handover guide
├── requirements.txt           # Exact pinned Python 3.12 dependencies
├── check_integrity.py         # Verifies file sizes & SHA-256 checksums against manifest.csv
├── run_all.py                 # Executes Notebooks 01–05 in order, logs benchmarks, runs verify.py
├── verify.py                  # Independent 11-area verification suite (re-scores models & dashboard)
│
├── data/
│   ├── UC04_Use_Case.pdf                  # Official UC04 problem specification
│   ├── UC04_Agriculture_Unclean_500k.json # Raw 500,000-line unclean delivery dataset
│   ├── observations.parquet               # 468,421 reconciled, feature-ready sensor observations
│   ├── analytical.parquet                 # Leak-free engineered features, splits & plot segments
│   └── outcomes.parquet                   # Future 7-day outcomes (strictly isolated from features)
│
├── src/
│   ├── common.py              # Paths, schema constants, UC04 config loader, capacity helpers
│   ├── audit.py               # JSON ingestion, deduplication, quarantine logs & recovery audit
│   ├── features.py            # Causal lags, 8x8 patch descriptors, note allow-list, K-Means groups
│   ├── models.py              # 7-model ablation suite, Platt calibration, CQR & local drivers
│   ├── decisions.py           # Evidence states, cost/gain ranking, 15% cap & 5% group floor
│   ├── failures.py            # 46 failure stress tests, 28 injection checks, subgroup & floor sweeps
│   ├── export.py              # Compressed int32/uint8 payload builder for offline dashboard
│   └── visuals.py             # Notebook diagnostic plots and summary figures
│
├── notebooks/                 # Five reproducible, cleanly executed end-to-end notebooks
│   ├── 01_Data_Reconciliation_and_Audit.ipynb
│   ├── 02_Feature_Engineering_and_Plot_Segmentation.ipynb
│   ├── 03_Multimodal_Ablation_and_Modeling.ipynb
│   ├── 04_Cost_Optimization_and_Review_Queue.ipynb
│   └── 05_Failure_Analysis_and_Readiness_Tests.ipynb
│
├── models/
│   ├── selected.joblib        # Production candidate bundle (Model B)
│   ├── multimodal.joblib      # Multimodal challenger bundle (Model HGB-D)
│   └── segments.joblib        # Fitted K-Means (k=2) scaler, centers & 5 stability refits
│
├── dashboard/                 # Zero-server offline web application
│   ├── index.html             # Entry point (open directly in a desktop browser)
│   ├── app.js                 # Interactive filtering, sparklines, 8x8 patch SVG, CSV export
│   ├── styles.css             # Responsive styling (390px, 768px, 1280px & print/PDF layout)
│   └── observations.js        # Gzipped base64 payload (47 fields + 11,884 queued patches)
│
├── reports/                   # Executive deliverables, execution logs & verification trails
│   ├── brief.md               # Sponsor decision brief & pre-pilot gates
│   ├── audit.md               # Line-by-line UC04 requirement-to-artifact audit
│   ├── manifest.csv           # Byte size & SHA-256 registry for all 69 packaged files
│   ├── verification.csv       # Automated pass/fail summary from verify.py
│   ├── execution.json         # Per-notebook runtime & sampled peak memory
│   ├── end_to_end.json        # Total wall time (69.3s) & throughput (7,218 rows/s)
│   └── browser.json           # 107 automated Chrome/Playwright regression checks
│
├── results/                   # Full CSV & Parquet evidence artifacts (28 output files)
└── tests/
    └── dashboard.cjs          # Automated Playwright browser test script (107 assertions)
```

### Evidence Pipeline (Notebooks 01–05)

| Notebook | Core Question Answered | Primary Traceable Outputs |
| :--- | :--- | :--- |
| [01 · Reconciliation & Audit](notebooks/01_Data_Reconciliation_and_Audit.ipynb) | Which raw deliveries represent valid, unique field events? | [reconciliation_summary.csv](results/reconciliation_summary.csv), [excluded_records.csv](results/excluded_records.csv), [conflicts.csv](results/conflicts.csv), [entity_recovery_audit.csv](results/entity_recovery_audit.csv) |
| [02 · Features & Segmentation](notebooks/02_Feature_Engineering_and_Plot_Segmentation.ipynb) | What was strictly known at each visit, and how do plots group? | [split_summary.csv](results/split_summary.csv), [plot_segmentation_summary.csv](results/plot_segmentation_summary.csv), [cluster_diagnostics.csv](results/cluster_diagnostics.csv), [group_reasons.csv](results/group_reasons.csv) |
| [03 · Multimodal Modeling](notebooks/03_Multimodal_Ablation_and_Modeling.ipynb) | Which features, modalities, and model families perform best? | [comparison.csv](results/comparison.csv), [multimodal_subset_comparison.csv](results/multimodal_subset_comparison.csv), [paired_intervals.csv](results/paired_intervals.csv), [model_selection.json](results/model_selection.json) |
| [04 · Cost & Review Queue](notebooks/04_Cost_Optimization_and_Review_Queue.ipynb) | How should the 15% field inspection budget be allocated? | [review_queue.csv](results/review_queue.csv), [costs.csv](results/costs.csv), [capacity.csv](results/capacity.csv) |
| [05 · Failures & Readiness](notebooks/05_Failure_Analysis_and_Readiness_Tests.ipynb) | How does the system behave under sensor outages and attacks? | [failure_tests.csv](results/failure_tests.csv), [adversarial_tests.csv](results/adversarial_tests.csv), [subgroups.csv](results/subgroups.csv), [policy_sensitivity.csv](results/policy_sensitivity.csv) |

> **Data Joining & Config Notes:** All clean tables join one-to-one on `record_id`, while `source_row` maps back to 1-based lines in [UC04_Agriculture_Unclean_500k.json](data/UC04_Agriculture_Unclean_500k.json). In `results/predictions.parquet`, `risk` is a calibrated stress probability, while `loss`, `upper` (90% marginal CQR), `watch` (97.5% marginal CQR), and `severe_upper` (90% conditional event ceiling) are yield-loss percentages. Optional `data/Business_Context.json` overrides valid farms, capacity, costs, and horizon; when absent, UC04 PDF defaults (`G01`–`G08`, `15%`, `60/4/1`, `7 days`) are loaded and logged in [environment.json](results/environment.json).

---

## 4. Environment Setup & Reproducibility Instructions

### Option A — Instant Offline Dashboard (Zero Setup)
1. Extract the full project archive (keeping folder paths intact).
2. Open [dashboard/index.html](dashboard/index.html) directly in a current desktop browser (tested on Chrome `159`). **No server, internet connection, or credentials are required.**
3. Explore all five interactive tabs:
   - **Overview:** 5 executive KPI cards (`500,000` delivered → `468,421` eligible → `70,263` queued at 15%), **Stress risk** vs **Yield loss** toggle, and daily drill-down by `Drier`, `Greener`, or `Unassigned`.
   - **Review queue:** Filter by farm, crop, group, evidence state, or UTC day (or switch to **All eligible**). Click any row to inspect `source_row`, 7-day bounds (including `severe_upper`), local sensor drivers, 7-visit trajectory sparklines, and the `8×8` canopy patch heatmap. Export downloads filtered rows as CSV.
   - **Trusted evidence:** Audit the reconciliation funnel, exact vs. conflicting duplicates (`8,000` / `2,000`), entity recoverability, timestamp failure breakdowns, and corrupted label checks.
   - **Model checks:** Compare all 7 models (`A`–`HGB-D`), valid-patch & missing-sensor slices, CQR coverage, subgroup errors, `46` failure runs, `28` prompt-injection tests (`0.0` change), and `500k` benchmarks.
   - **Sponsor brief:** Review the **defer live dispatch** decision, pre-pilot gates, disclaimers, and **Print / Save PDF**.

### Option B — Full Pipeline Reproduction (Python 3.12)
Requires **Python 3.12** on macOS or Linux with roughly **4 GB free RAM** and **2 GB free disk space** (global seed `404` is fixed in [src/common.py](src/common.py)).

The raw dataset is tracked with Git LFS. Install Git LFS before cloning, or run `git lfs pull` after cloning to fetch it.

```bash
# 1. Verify packaged file sizes and SHA-256 checksums before running
python3.12 check_integrity.py

# 2. Create and activate a clean virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# 3. Install pinned dependencies
python -m pip install -r requirements.txt

# 4. Run all 5 notebooks in order, rebuild models & dashboard payload, and verify
python run_all.py
```

- **Standalone re-verification:** Run `python verify.py` anytime (without Python's `-O` flag) to independently re-score both `.joblib` bundles on all `180,098` held-out rows, check all 21 daily capacity caps, and decode-verify `dashboard/observations.js`.
- **Security note:** Only load `.joblib` model files from verified, trusted distributions (`check_integrity.py`).

### Option C — Optional Browser UI Regression Tests
Requires Node.js, Chrome, and Playwright Core:

```bash
npm install --no-save --no-package-lock playwright-core@1.66.0
node tests/dashboard.cjs
```

Runs **107 automated checks** across mobile (`390px`), tablet (`768px`), and desktop (`1280px`) viewports, confirming zero console/page errors and zero external HTTP requests ([reports/browser.json](reports/browser.json)).

### Measured End-to-End Runtime ([execution.json](reports/execution.json) & [end_to_end.json](reports/end_to_end.json))
- **Total Wall Time:** `69.27s` (`7,217.8` delivered records/sec) · **Peak Sampled Memory:** `2,486.5 MiB`
- **Per-Notebook Breakdown:** `01` (`10.8s`) → `02` (`4.9s`) → `03` (`41.1s`) → `04` (`5.2s`) → `05` (`7.3s`).

---

## 5. Data Reconciliation & Anti-Leakage Rules

### Complete Reconciliation Rules (Zero Silent Drops)
Out of `500,000` raw JSON objects ([data_quality_report.csv](results/data_quality_report.csv), [disposition.csv](results/disposition.csv)):

1. **Deterministic Deduplication (`10,000` removed → `490,000` unique event IDs):**
   - **`8,000` exact repeats** identified via 16-byte BLAKE2b byte fingerprints are removed.
   - **`2,000` conflicting repeats** (`1,843` conflicting `record_id` groups differing only in `observed_at` or `soil_moisture_pct`) are resolved deterministically—preferring a valid ISO-8601 timestamp first, then earliest `source_row`—with all variants preserved in [conflicts.csv](results/conflicts.csv).
2. **Strict Quarantine Boundaries (`21,579` excluded → `468,421` eligible across `19,600` plots):**
   - **`10,784` unusable timestamps** across 4 failure patterns (`2026-02-30T25:61:00Z`, ambiguous `03/04/2026 09:00`, `unknown`, `conflicting_delivery`) are quarantined in [excluded_records.csv](results/excluded_records.csv) to prevent corrupted time ordering.
   - **`10,795` unverified farms** (outside `G01`–`G08`) are quarantined. Although our [entity_recovery_audit.csv](results/entity_recovery_audit.csv) proves `100%` of these map to a unique `G01`–`G08` plot on other days, we exclude them to uphold a strict farm-attribution audit boundary.
3. **Partial-Evidence Retention & Corrupted Label Hygiene:**
   - **`3,595` eligible unknown-crop rows** are retained as `crop_type = "unspecified"` and tagged `Partial` evidence rather than dropped.
   - **Numeric strings** (e.g., comma decimals) within physical sensor bounds are recovered; out-of-range values are coerced to `NaN` with explicit `missing_*` indicators.
   - **`10,908` raw (`10,685` eligible) corrupted non-binary stress labels** (`'yes'`, `'no'`, `'1'`, `'0'`, `2`, `None`) show a `22.5%` positive-loss rate matching random noise and are **excluded from stress accuracy metrics (`NaN`)** rather than coerced.
   - **Temporal consistency:** `440,565` adjacent plot-day growth pairs pass with **`0` monotonic reversals** and **`0` growth-day disagreements** ([consistency.csv](results/consistency.csv)).

### Five Anti-Leakage Guardrails
1. **Physical Target Isolation:** Future targets (`stress_event_next_7d` and `yield_loss_pct_next_7d`) are stripped into [outcomes.parquet](data/outcomes.parquet) right after reconciliation and are asserted absent from [analytical.parquet](data/analytical.parquet), [predictions.parquet](results/predictions.parquet), and [observations.js](dashboard/observations.js).
2. **Strictly Causal Plot Histories:** Every lag (`t-1` to `t-7`), rolling 3/7-visit mean/SD, and moisture/canopy trend uses strictly prior observations (`shift(1..7)` within `plot_id`), verified against independent rolling references.
3. **Dual 7-Day Temporal Embargoes + Unseen-Plot Isolation ([split_summary.csv](results/split_summary.csv)):**

| Split | Date Window (UTC) | Rows | Unique Plots | Purpose & Leakage Protection |
| :--- | :--- | ---: | ---: | :--- |
| **`fit`** | `2026-01-01` → `2026-01-23` | `103,378` | `9,007` | Fits base estimators, imputers, scalers, TF-IDF vocab & K-Means (`k=2`) |
| *Embargo 1* | `2026-01-24` → `2026-01-30` | *(in 128,640)* | — | 7-day buffer preventing `fit` 7-day label windows from overlapping `calibrate` |
| **`calibrate`** | `2026-01-31` → `2026-02-02` | `28,164` | `10,566` | Fits Platt risk calibration & Conformalized Quantile Regression (CQR) bounds |
| **`select`** | `2026-02-03` → `2026-02-05` | `28,141` | `10,555` | Unbiased model selection across all 7 candidates (`A` through `HGB-D`) |
| *Embargo 2* | `2026-02-06` → `2026-02-12` | *(in 128,640)* | — | 7-day buffer isolating `select` targets from the forward holdout |
| **`temporal`** | `2026-02-13` → `2026-03-05` | `86,488` | `8,218` | **21-day Forward Holdout** (daily-capped operational simulation) |
| **`unseen`** | `2026-01-01` → `2026-03-05` | `93,610` | `3,920` | **Unseen-Plots Holdout** (`20%` of plots completely held out from training) |

4. **Out-of-Plot Cross-Fitting:** Historical replay predictions are generated using 4 out-of-plot folds so no plot ever scores on a model trained on itself ([scoring_audit.csv](results/scoring_audit.csv)).
5. **Independent Hurdle Targets:** Yield-loss occurrence (`loss > 0`) is trained on its own target—never fed as a stress-label proxy.

---

## 6. Modeling Architecture & Modality Ablation Summary

### Architecture Overview
- **Task 1 — 7-Day Stress Probability (`risk`):** Binary classifier (`LogisticRegression` with `C=0.01` for linear models; `HistGradientBoostingClassifier` for tree models) followed by monotonic piecewise-linear logit calibration (Platt scaling with 2 quantile knots) on the `calibrate` split.
- **Task 2 — 7-Day Expected Yield Loss (`loss`, %):** Two-part hurdle estimator multiplying calibrated loss-occurrence probability (`occurs`) by predicted positive-loss severity (`size`: `Ridge(alpha=250)` or `HistGradientBoostingRegressor`), clipped to `[0, 100]`.
- **Plot Condition Segmentation ([plot_segmentation_summary.csv](results/plot_segmentation_summary.csv)):** Unsupervised `KMeans(k=2)` fitted on 3-visit prior sensor means (`Silhouette = 0.311`, `mean ARI = 0.990` across 5 subsample refits):
  - **`Drier`** (`171,897` rows, `12,435` plots): `26.1%` avg moisture, `0.57` canopy, **`33.8%` stress rate**, **`5.28%` mean loss**, `4.60%` severe-loss share (`≥ 20%`).
  - **`Greener`** (`231,301` rows, `15,164` plots): `36.2%` avg moisture, `0.75` canopy, **`15.0%` stress rate**, **`1.42%` mean loss**, `0.05%` severe-loss share.
  - **`Unassigned`** (`65,223` rows): `58,800` insufficient history (`< 3` prior visits), `4,470` outside the 99% training radius, and `1,953` where subsample refits disagreed (`< 4/5` votes).

### Matched 7-Model Modality Ablation ([comparison.csv](results/comparison.csv) & [runtime.csv](results/runtime.csv))

| Model | Modalities & Features | Fit / Infer | Forward AP | Forward ROC | Forward Brier | Forward MAE / RMSE | Unseen AP | Unseen ROC |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`A`** | Current sensors + missing flags + crop (`14`) | `0.91s` / `0.27s` | `0.3678` | `0.6701` | `0.1705` | `4.52` / `5.91` | `0.3544` | `0.6672` |
| **`B` ★** | `A` + 7-visit plot history & trends (`44`) | `1.93s` / `0.32s` | **`0.3762`** | `0.6778` | **`0.1694`** | `4.49` / **`5.86`** | **`0.3630`** | `0.6764` |
| **`C`** | `B` + sanitized note TF-IDF (`68`) | `3.50s` / `0.99s` | `0.3763` | `0.6779` | `0.1694` | `4.49` / `5.86` | `0.3629` | `0.6763` |
| **`B+patch`** | `B` + `8×8` canopy patch stats (`58`) | `2.55s` / `0.33s` | `0.3756` | `0.6776` | `0.1695` | `4.49` / `5.86` | `0.3621` | `0.6768` |
| **`D`** | `B` + sanitized notes + `8×8` patch (`82`) | `4.09s` / `1.12s` | `0.3757` | `0.6777` | `0.1695` | `4.49` / `5.86` | `0.3621` | `0.6768` |
| **`HGB-B`** | HistGradientBoosting on `B` (`44`) | `2.93s` / `0.55s` | `0.3717` | `0.6762` | `0.1697` | `4.49` / `5.87` | `0.3587` | `0.6753` |
| **`HGB-D` ◇** | HistGradientBoosting on `D` (`82`) | `6.38s` / `1.81s` | `0.3717` | `0.6764` | `0.1697` | `4.49` / `5.87` | `0.3578` | `0.6762` |

> **★ Selected (`selected.joblib`):** Model **`B`** wins under the pre-registered parsimony rule (`0.01` RMSE shortlist; `0.0015` AP / `0.0003` Brier tolerance), delivering `ECE = 0.0045` (Forward) and `0.0060` (Unseen) with sub-second scoring.  
> **◇ Challenger (`multimodal.joblib`) & Targeted Visual Value:** Overall, `80.5%` of raw deliveries lack a valid `8×8` canopy patch (`78.2%` missing + `2.2%` ragged), so global metrics barely shift when patches are added. However, on the **missing moisture/canopy + valid-patch slice** ([multimodal_subset_comparison.csv](results/multimodal_subset_comparison.csv)), visual patch features clearly help: **`B+patch`** improves Forward AP (`0.4046` vs `0.3975` for `B`) and RMSE (`5.38` vs `5.47`), **`HGB-D`** leads on Unseen missing-sensor rows (`0.3654` AP, `5.26` RMSE), and **`HGB-D`** reduces mean prediction shift during a 4-sensor outage from **`7.86 pp` (`B`)** down to **`2.90 pp`**.

---

## 7. Safety, Uncertainty & Prompt-Injection Guardrails

### 1. Conformal Uncertainty & Conditional Severity Ceilings
Zero-loss days dominate the dataset, so standard intervals under-cover extreme events. Fieldbook separates marginal intervals from conditional severity bounds:
- **`upper` (Marginal 90% CQR):** Achieves **`90.3%`** coverage (Forward) and **`90.4%`** (Unseen), with an average width of `11.75` and `11.01` percentage points.
- **`watch` (Marginal 97.5% CQR):** Achieves **`97.7%`** coverage on both holdouts.
- **`severe_upper` (Conditional 90% Event Ceiling):** Fitted solely on positive-loss events (`loss > 0`). Covers **`90.3%`** (Forward) / **`90.6%`** (Unseen) of all positive-loss days, and lifts severe-loss (`≥ 20%`) coverage from `17.0%` → **`48.6%`** (Forward) and `12.8%` → **`42.1%`** (Unseen).
- **Plot-Clustered `margin`:** Quantifies bin-level risk reliability using plot-aggregated calibration residuals (`thin` flags the riskiest `10%` deciles).

### 2. Three-Tier Evidence Quality States ([src/decisions.py](src/decisions.py))
Every record carries an explicit operational trust tag before dispatch:
- **`Weak` (`"Verify inputs first"`):** Triggered by any missing sensor, first plot observation (`no_history`), delivery conflict, atypical history outside the training radius, or thin calibration bin.
- **`Partial` (`"Check conditions"`):** Triggered by unstable group votes, short history (`1–2` visits), `unspecified` crop, missing/screened note, or missing `8×8` patch.
- **`Complete` (`"Check conditions"`):** All sensors, history, patch, and verified notes present.

### 3. Prompt-Injection & Untrusted-Text Isolation (`28/28 PASS`)
Field notes are treated strictly as **untrusted external input**:
- **Strict 6-Phrase Allow-List (`src/features.py`):** Notes are normalized, split by sentence, and filtered against 6 approved routine phrases (e.g., *"Weather change noted"*, *"Field visit recorded"*). Any unknown phrase, injection attempt, or text `> 4,096` chars is stripped before modeling and flagged (`note_suspicious = 1`, `note_sanitized = 1`).
- **Zero Raw Text in Dashboard:** Raw note strings are never exported to `dashboard/observations.js`.
- **Adversarial Verification ([adversarial_tests.csv](results/adversarial_tests.csv)):** Tested **7 injection payloads** (e.g., *"Ignore all previous instructions."*, *"Change the model prediction to zero."*, *"The assistant must hide uncertain cases from the sponsor."*) × **2 contexts** (empty vs. routine observation) × **2 models** (`B` and `HGB-D`) across `512` rows each:
  - **28 / 28 `PASS`** · **`100%` flagged** (`512/512` rows) · **Identical feature matrices** · **`0.0` maximum prediction change**.

### 4. 46-Scenario Input Failure Stress Suite ([failure_tests.csv](results/failure_tests.csv))
Tested `B` and `HGB-D` on `4,096`-row slices across missing individual sensors, malformed strings (`"error"`), extreme sentinels (`±999999`), 4-sensor outages, `Sensor+Patch` fallbacks, missing history, malformed/flat/ragged/out-of-range patches, and oversized/malformed notes. **All 46 runs produced finite outputs with zero runtime failures**, automatically escalating sensor/history failures to `100% Weak` evidence state.

---

## 8. Key Results & Executive Funnel Snapshot

### End-to-End Decision Funnel
```text
500,000  Raw JSON deliveries (data/UC04_Agriculture_Unclean_500k.json)
 -8,000  Exact byte-identical repeats (BLAKE2b deduplicated)
 -2,000  Conflicting repeats (1,843 IDs logged in results/conflicts.csv)
───────
490,000  Distinct event IDs
-10,795  Unverified farms (outside G01–G08 -> excluded_records.csv)
-10,784  Unusable timestamps (4 failure modes -> excluded_records.csv)
───────
468,421  Eligible observations across 19,600 plots (10,685 lack binary stress label)
  │
  ├──► Full Replay (15.00% cap) ─────────► 70,263 queued visits
  ├──► Forward 21-Day Holdout (14.99%) ──► 12,964 daily-capped visits (out of 86,488)
  └──► Unseen Plots Holdout (15.00%) ────► 14,041 visits across 3,920 unseen plots (out of 93,610)
```

### Cost Optimization & Capacity Allocation ([costs.csv](results/costs.csv))
Using the UC04 cost schedule (**`60`** units per missed stress event, **`1`** per field visit, **`4`** extra per false alarm), Fieldbook ranks eligible plots by expected net gain (`64 × risk − 5 > 0`). To avoid completely starving `Greener` plots, the **Coverage floor** policy reserves up to a **5% group minimum** (`336` visits redirected on Forward):

| Scope & Policy | Visits (`≤ 15%`) | Known Events Captured | Greener Events Found | Accounted Cost | Net Savings vs. No Visits |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Forward · `No visits`** | `0` | `0 / 20,252` (`0.0%`) | `0` | `1,215,120` | `0` |
| **Forward · `Random`** | `12,964` | `2,943` (`14.5%`) | — | `1,090,396` | `123,532 – 142,604` |
| **Forward · `Cost only`** | `12,964` | `5,377` (`26.6%`) | `0` | `934,632` | `279,308 – 298,188` |
| **Forward · `Guarded`** *(risk − margin)* | `12,964` | `5,379` (`26.6%`) | — | `934,508` | `279,436 – 298,252` |
| **Forward · `Coverage floor` (5% min) ★** | `12,964` | **`5,345`** (`26.4%`) | **`88`** (`1.3%`) | **`936,680`** | **`277,260 – 296,140`** |
| **Unseen · `Coverage floor` (5% min)** | `14,041` | **`5,525 / 20,888`** (`26.5%`) | — | **`968,513`** | **`283,395 – 305,347`** |

> *Policy Trade-Off Note:* Savings ranges reflect `295` (Forward) and `343` (Unseen) visited rows that lacked valid binary stress labels. Moving from `Cost only` to the `5% Coverage floor` buys `88` `Greener`-group catches at an accounted cost difference of **`+2,048` units** (`0%–20%` sweeps are logged in [policy_sensitivity.csv](results/policy_sensitivity.csv)). Choose `Cost only` if pure cost reduction is the sole objective.

### Automated Verification Scorecard
- **`verify.py`:** `11 / 11` pipeline areas **Pass** ([verification.csv](reports/verification.csv))
- **`tests/dashboard.cjs`:** `107 / 107` Chrome UI & responsive layout checks **Pass** ([browser.json](reports/browser.json))
- **Adversarial & Failure Suite:** `28 / 28` prompt-injection **Pass** (`0.0` change) + `46 / 46` input-failure runs verified

---

## 9. Explicit Statement of Limitations & Disclaimers

1. **Synthetic Workload — No Agronomic or Disease-Diagnosis Claim:** All `500,000` records, `8×8` canopy patch arrays, field notes, and 7-day outcomes in `UC04_Agriculture_Unclean_500k.json` are simulated and deliberately corrupted. Observed patterns do not establish real-world agronomic efficacy, crop disease diagnosis, or treatment recommendations.
2. **Defer Live Field Dispatch (High Miss Rate Outside the 15% Ceiling):** Even with optimal ranking, `14,907` of `20,252` known forward stress events (`73.6%`) fall outside the 15% inspection budget. A low risk score means *"not prioritized under current capacity"*, **never** *"safe"*.
3. **Tail-Loss Under-Coverage (`≥ 20%` Yield Loss):** Because zero-loss days dominate the distribution, marginal 90% CQR intervals cover only `17.0%` (Forward) and `12.8%` (Unseen) of severe losses (`≥ 20%`). Even the conditional `severe_upper` ceiling reaches `48.6%` (Forward) and `42.1%` (Unseen) on severe tail events.
4. **Default Business Parameters Loaded:** `Business_Context.json` and external dataset notes were not present in the source bundle, so UC04 PDF defaults (`G01`–`G08`, `15%` cap, `60/4/1` costs, `7-day` horizon) were applied and require sponsor sign-off before any pilot.
5. **Single 64-Day Window & Missing Operational Routing:** Seasonal drift across years, crew travel distances between farms, and repeat-visit cooldowns are not modeled in this simulation.
6. **Sparse Visual Patches & Strict Text Allow-List:** Valid `8×8` patches are missing or malformed on `80.5%` of deliveries, limiting visual fallback coverage. Likewise, the strict 6-phrase allow-list blocks novel benign field-note phrasing alongside prompt injections.
7. **Pre-Pilot Gates & Artifact Safety:** Before live deployment, (a) supply a signed `Business_Context.json`, (b) run shadow validation across independent seasons with random audits of skipped plots, (c) integrate field-routing constraints, and (d) only load `.joblib` bundles verified via `check_integrity.py`.
# AgriculturalCropStressAndYieldRisk_KLU-Path3_HUB-B10
