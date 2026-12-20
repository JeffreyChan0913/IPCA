# Corporate bond returns with Instrumented Principal Components Analysis

This project applies Instrumented Principal Components Analysis (IPCA) to the corporate-bond setting of Kelly, Palhares and Pruitt (2023). The headline experiment combines Trade Reporting and Compliance Engine (TRACE)-based returns with 29 feature scores published by Open Source Bond Asset Pricing (OSBAP). The focus is **replicating the paper’s IPCA modeling method on alternative bond data**. The original paper uses proprietary Intercontinental Exchange (ICE) data.

[Presentation: HTML](docs/replication_report.html) · [Presentation: PDF](docs/replication_report.pdf) · [Feature comparison](docs/feature_comparison.md) · [Numerical implementation checks](docs/implementation_check.md)

## Reproduce the headline results

**Cloning the code alone is not enough.** Large input files and model outputs are excluded from Git. Obtain the two exact input snapshots below, use the pinned dependencies, and run the reproduction command. Raw WRDS exports, the daily TRACE panel and original ICE files are not required for this route.

### 1. Clone and use the tested environment

```bash
git clone https://github.com/JeffreyChan0913/IPCA.git
cd IPCA
python --version
python -m pip install -r requirements.txt
```

Use an existing Python **3.11** environment; the recorded run used **3.11.13**. On the author's Mac, `mlve` activates the existing `ml` environment. No new environment is required. Skip installation if the versions already match. The pinned versions are NumPy 1.26.4, pandas 2.1.1, SciPy 1.11.4, PyArrow 14.0.2 and DuckDB 2.0.0. The checker rejects a different dependency set rather than silently claiming numerical equivalence.

The default uses six numerical threads. The feature loader reads the full 3.34 GB pickle into memory before selecting columns; this step is not a streaming reader. Allow RAM for that DataFrame and the prepared panel, plus disk space for the inputs and derived files. The optional benchmark regressions can take longer than the headline fit.

### 2. Download the two data files

The project data snapshots are shared here:

| Data | Download | Save as | Expected size |
|---|---|---|---:|
| Monthly bond returns, duration and credit spread | [Google Drive: main panel](https://drive.google.com/file/d/1IWLq-M91mWZ4_QIe3VUV8Wqwi1BuB7nK/view?usp=share_link) | `external/main_panel_2025.parquet` | 1,246,586,875 bytes |
| The 29 precomputed characteristic scores | [Google Drive: October 2024 feature panel](https://drive.google.com/file/d/1--alPADFGOYAV3_BKY1rxI1Y2czwiPdu/view?usp=sharing) | `../data/OSBAP_ML_Panel_Oct_2024.pkl` | 3,344,235,193 bytes |

Open each Google Drive link and use **Download**. From the cloned repository root, create the destination folders:

```bash
mkdir -p ../data external
```

Save or move each downloaded file to its destination above. Use the filenames exactly as shown, including capitalization and extensions. Do not save a Drive preview page as the data file. If Drive requests access, ask the owner to enable access for your account or for anyone with the link.

The shared files are the project owner’s download locations for these inputs. The checksum command below checks whether your actual download matches the recorded input. The original sources are the [October 2024 OSBAP machine-learning archive](https://openbondassetpricing.com/wp-content/uploads/2024/10/OSBAP_ML_Panel_Oct_2024.zip) and the [2025 monthly public-beta archive](https://openbondassetpricing.com/wp-content/uploads/2026/01/osbap_main_data_2025_public_beta.zip). Preserve these versions when reproducing the reported values.

The `../data/` folder is beside the cloned repository; `external/` is inside it:

```text
parent/
├── data/
│   └── OSBAP_ML_Panel_Oct_2024.pkl
└── IPCA/
    ├── reproduce.py
    ├── reproduction_reference.json
    └── external/
        └── main_panel_2025.parquet
```

If the feature file is elsewhere, add `--ml-input /path/to/OSBAP_ML_Panel_Oct_2024.pkl` to the input-check and run commands. No code edit is needed. Only use a trusted provider pickle; the project reader restricts the inspected serialization helpers.

[reproduction_reference.json](reproduction_reference.json) records full SHA-256 hashes, file sizes, dependency versions, sample counts and full-precision expected metrics. The checker hashes the actual input files. If a source link disappears or its contents change, the exact snapshot must be obtained from an authorized archive. The manifest can detect a replacement; it cannot recover an unavailable file. Data downloads are hosted separately from the Git repository. The shared files retain their original sources and applicable usage terms.

### 3. Check, run and verify

From the cloned repository root:

```bash
python -m unittest discover -v
python reproduce.py --check-inputs
python reproduce.py --run
```

`--run` first checks input hashes and versions, then calls the existing `ml_osbap` data preparation and five-factor estimator. It verifies the resulting sample, monthly convergence, both metric profiles, and actual/fitted/forecast managed-portfolio returns. A clean clone has no saved estimation checkpoints, so this performs estimation rather than loading committed results. The default reproduction command runs the headline IPCA experiment without downloading factor data or running optional benchmarks.

Success prints `Reproduction PASSED` and writes `results/ml_osbap/reproduction_check.json`. A mismatch exits with a nonzero status and reports the failing input, sample count or metric. Metrics are compared in decimal units with absolute tolerance **0.000001**, equivalent to **0.0001 percentage points**, allowing minor numerical-library differences. Integer sample counts must match exactly.

To check previously generated outputs without rerunning estimation:

```bash
python reproduce.py --verify
```

This recalculates metrics from saved predictions and checks portfolio aggregation; it does not re-estimate or recheck raw input provenance. That distinction is recorded in the check report. Repeated `--run` calls can reuse valid completed checkpoints. Use a new checkout, or move existing `data/ml_osbap/` and `results/ml_osbap/` aside, to force a cache-free rerun. Keep old outputs if comparing experiments.

### 4. Load and inspect the prepared data

You do not need to load the raw files manually before running `reproduce.py --run`. The pipeline reads the feature pickle through `ml_osbap.load_features`, reads the monthly Parquet through `ml_osbap.read_monthly`, aligns formation-month features with next-month returns, and writes the model-ready dataset.

After the run, load that dataset in Python:

```python
import pandas as pd
import paper_config

panel = pd.read_parquet("data/ml_osbap/model_panel.parquet")
print(panel.shape)
print(panel[["bond_id", "formation_date", "date", "return"]].head())

# Exactly the instrument order used by the main estimator:
features = panel[paper_config.instruments("author_code")]
target = panel["return"]
print(features.shape)  # (690341, 30): 29 scores plus a constant
```

Each row is one bond in one return month. `formation_date` is the feature month, `date` is the following return month, and `return` is the scaled monthly credit excess return used as the target. The fitted returns are in `results/ml_osbap/paper_predictions.parquet`, not in the input panel. Use the expanding-window experiment below or the reproduction runner to preserve the time-based evaluation instead of fitting all rows together.

### 5. Expected sample and numerical values

| Quantity | Expected value |
|---|---:|
| Prepared estimation panel | 690,341 bond-months; 17,265 bonds; 220 months |
| Panel calendar | September 2002–December 2020 |
| Initial training | 36 months; 81,139 rows |
| Evaluation sample | 609,202 bond-months; 184 months |
| Evaluation calendar | September 2005–December 2020 |
| Managed portfolios | 30 series × 184 months = 5,520 rows |

The presentation's paper comparison uses **article-formula aggregation** (`paper_text`) applied to our saved fits. The original pipeline also saves **public-author-code aggregation** (`author_code`). The predictions are identical; time-series history filters, month weights and pricing-error weights differ. Do not compare one profile with a reference value from the other.

| Evaluation unit | Metric | Article-formula aggregation | Public-code aggregation |
|---|---|---:|---:|
| Individual bonds | Total R² | 47.8361% | 47.8361% |
| Individual bonds | Time-series R² | 35.7088% | 40.7505% |
| Individual bonds | Cross-sectional R² | 29.4185% | 30.9193% |
| Individual bonds | Relative pricing error | 64.1288% | 43.4257% |
| Managed portfolios | Total R² | 99.0733% | 99.0733% |
| Managed portfolios | Time-series R² | 87.6417% | 87.6417% |
| Managed portfolios | Cross-sectional R² | 96.1268% | 96.1268% |
| Managed portfolios | Relative pricing error | 4.9575% | 4.9575% |

Higher R² is better; lower relative pricing error is better. The managed portfolios use one feature at a time to weight both actual and fitted bond returns, plus a constant-weighted portfolio. These high portfolio R² values describe contemporaneous return fit. They do not represent advance prediction accuracy. The supplementary individual-bond forecast R² is approximately **−0.0728%**.

The machine-readable check contains both profiles under `outputs.metrics`. The production `paper_metrics.json` uses the public-code profile; it is not the article-aggregation comparison table above.

### 6. Output locations

| File | Contents |
|---|---|
| `data/ml_osbap/model_panel.parquet` | Prepared features and adjusted target |
| `results/ml_osbap/paper_predictions.parquet` | Actual, contemporaneously fitted and forecast individual-bond returns |
| `results/ml_osbap/managed_predictions.parquet` | The corresponding 30 feature-weighted portfolio series |
| `results/ml_osbap/als_diagnostics.csv` | Monthly convergence and iteration counts |
| `results/ml_osbap/sample_audit.json` | Sample-screen attrition |
| `results/ml_osbap/source_audit.json` | Feature source hash, mapping and coverage |
| `results/ml_osbap/experiment_specification.json` | Actual configuration and declared differences |
| `results/ml_osbap/reproduction_check.json` | Pass/fail result, provenance scope, sample and both metric profiles |

## What the headline configuration does

The main route preserves all 29 supplied feature scores and divides their range [−1, 1] by two to obtain [−0.5, 0.5]. It performs no new feature imputation or re-ranking. The provider has already filled missing characteristics and ranked them. Formation-month scores and raw duration/spread are matched to the next calendar month's returns.

The target is `(ret_vw - tret) / max(formation_md_dur * formation_cs * 4.25, 0.25)`. It uses the public-author-code 20–2,000-basis-point spread screen, five latent factors, a constant instrument, zero alpha, 36 initial training months and monthly expanding estimation through December 2020. Alternating least squares (ALS) uses the author-code initialization and normalization, a 0.0001 parameter-change tolerance and at most 2,001 updates. Nonconvergence stops the run.

The feature lookback and model-training window are different settings: the supplied volatility score uses up to 36 months with at least 12 observations, while the paper describes 24 months. The separate local 24-versus-36 sensitivity experiment is not the source of the headline numbers above.

Do not use bare `python run.py` to reproduce these numbers: its default is the strict `paper` profile, which requires verified canonical inputs that are not included. The underlying preparation command for this adaptation is `python run.py --revision ml_osbap --stage features`. The full legacy entry point `python run.py --revision ml_osbap --stage all` additionally runs the observable-factor comparisons below.

## Return dates and missing exits

Run `python reproduce.py --run` to rebuild the sample. The `timing` section of
`results/ml_osbap/sample_audit.json` counts candidate bond-months before requiring
a subsequent return. Several diagnostic counts can refer to the same row.
`python reproduce.py --verify` also checks the dates in a saved panel.

A return must start in the formation month **after** the recorded signal day
(`sig_dt`) and end in the following month. With dates alone we exclude same-day
starts. A Thursday signal followed by a Friday start qualifies even if the month
ends on Saturday. We reject an invalid return in full because changing its start
date without repricing would keep the original profit or loss.

| Check on the frozen inputs | Bond-months |
|---|---:|
| Eligible using formation information alone | 732,082 |
| No matching next-month row | 41,741 |
| Matched returns starting before or on the recorded signal day | 0 |
| Additional rows removed by the date checks | 0 |
| Retained for replication | 690,341 |
| Of those, Friday starts immediately before a weekend month-end | 133,767 |

The five-factor run retained all 609,202 test observations. Forecast R² stayed
at −0.0728%. The 41,741 missing rows were already outside the replication.
Their returns are unknown. We do not assign zero returns or infer default.

The recorded signal day does not establish when all 29 inputs became available.
The monthly files lack timestamped quotes and a confirmed executable price.
Unknown timing fields appear as null in the audit. Before reporting a trading
strategy, track every formation holding through exit or default, define how
missing exits are valued, and reprice from the first executable price after
all inputs became available. Report stale quotes separately from early starts.

## Optional benchmark comparisons

To reproduce the saved bond-market and Fama–French five-factor comparisons, also provide `external/F-F_Research_Data_5_Factors_2x3_CSV.zip` with SHA-256 `17d7a575e71d6764a70ddec3f8d887756c0eebf3a60f64d6ba95d2adde3fed26` (11,971 bytes), then run:

```bash
python reproduce.py --run --include-benchmarks
```

The [official Fama–French download](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_CSV.zip) is updated over time and may no longer serve this frozen archive. A new vintage cannot be claimed to reproduce the recorded benchmark numbers. The headline IPCA reproduction does not require this file.

The observable-factor comparison uses a smaller common evaluation sample: **277,255 observations over 172 months**, through December 2019. Its Total R² values are approximately **25.8544%** for the bond-market factor, **−4.5217%** for equity Fama–French factors and **36.0900%** for IPCA. These are not the full-panel 47.8361% result. The Bai–Bali–Wen factor comparison and the complete original paper's additional portfolio/investment exercises remain unavailable or unfinished.

## Run the factor-count experiment

After `python reproduce.py --run` has prepared and checked the data, compare one through ten latent factors:

```bash
python factor_sweep.py --workers 6
python summarize_factor_sweep.py
```

The experiment loads `data/ml_osbap/model_panel.parquet` automatically. Monthly checkpoints, predictions and diagnostics for each factor count are written under `results/factor_sweep/K01/` through `K10/`. `summarize_factor_sweep.py` requires all ten completed runs and updates the aggregate summaries in `docs/`.

To run only the five-factor version on an already prepared model panel:

```bash
python factor_sweep.py --factors 5 --workers 1
```

The sweep holds the same observations fixed. Individual-bond Total R² is approximately 40.98% at one factor, 47.84% at five and 50.07% at ten. This is a sensitivity exercise on an already used test sample, not an independent factor-count selection test. See [factor-count results](docs/factor_count_experiment.md). The summary command updates aggregate documentation locally.

## Uncertainty-aware factor selection

[Read the results and figures](docs/selection/README.md) · [Standalone HTML download](https://raw.githubusercontent.com/JeffreyChan0913/IPCA/main/docs/selection/report.html) · [Metrics](docs/selection/metrics.json)

This experiment adapts [Engel et al. (2025)](https://arxiv.org/abs/2511.17462v1) to monthly IPCA estimates. Chronos choosing five of ten factors achieved forecast R² of 1.546%, compared with 1.011% for an adaptive count. The original five-factor fit had forecast R² of −0.073%. Portfolio results use the matched return panel and remain retrospective simulations.

After the headline run, install the optional packages in your existing Python 3.11 environment. The commands below use a pinned public Chronos-Bolt Base checkpoint (about 783 MiB). Run them from the repository root. If the complete factor sweep already exists, skip the factor sweep command.

```bash
python -m pip install -r requirements-selection.txt
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python factor_sweep.py --factors 5 10 --workers 2
mkdir -p external/chronos-bolt-base
for file in config.json model.safetensors; do
  curl -fLsS "https://huggingface.co/amazon/chronos-bolt-base/resolve/64e60f42d25e2774fb7b95e1f6ea8d9999d6dcd3/$file" -o "external/chronos-bolt-base/$file" || exit 1
done
echo '31f875483a3215bc6880a0837ea608a13ce55f88ad90538c3cdd0b29aeb60b36  external/chronos-bolt-base/model.safetensors' | shasum -a 256 -c -
python selection_forecasts.py
python factor_selection.py
python selection_report.py
python -m unittest discover
```

Forecasts are cached by method under `results/selection/`. The same directory holds monthly strategy returns, factor removals and matched controls in `monthly.csv`, `slots.csv` and `controls.csv`. The report builder writes Markdown, self-contained HTML, figures and aggregate scores to `docs/selection/`. Results can vary slightly across numerical libraries and processors.

## Presentation

Open the [HTML presentation](docs/replication_report.html), select presentation mode, and use arrow keys. Press `N` for speaker notes. The [PDF](docs/replication_report.pdf) and [editable LaTeX](docs/replication_report.tex) use the supplied Madrid/dolphin template.

```bash
python docs/build_replication_report.py
cd docs
pdflatex -interaction=nonstopmode -halt-on-error replication_report.tex
pdflatex -interaction=nonstopmode -halt-on-error replication_report.tex
```

The PDF build additionally requires a TeX distribution with Beamer and the packages in the generated preamble. Documentation builds do not run estimation or download data.

## Scope and remaining differences

The exact original ICE bond-by-month list, early 1999–2001 history and original raw measurements are not available here. The article's spread floor differs from its public-data code, supplied feature constructions differ, and upstream historical input availability is not fully certified. Similar R² does not establish an identical-data replication.

[Paper configuration and input contract](PAPER_CONFIGURATION.md) · [Implementation checks](docs/implementation_check.md) · [Historical workflows](docs/historical_workflows.md)

The historical workflows are preserved for provenance; their alternative samples, feature counts, training windows and status notes do not define the headline experiment. Reproduction steps above target the current local adaptation. Model outputs, large inputs and licensed data remain untracked.

## References

- Kelly, Palhares and Pruitt (2023), [Modeling Corporate Bond Returns](https://doi.org/10.1111/jofi.13233).
- [Author research page and replication links](https://sethpruitt.net/research/).
- [Open Source Bond Asset Pricing: machine-learning data](https://openbondassetpricing.com/machine-learning-data/).
