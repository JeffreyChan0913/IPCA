# Historical workflows

Archived README text retained for provenance. Commands and status notes below describe earlier experiments, not the recommended reproduction route. Follow the root README for the headline results.

## Research presentation

Open the [HTML replication presentation](replication_report.html). The [PDF](replication_report.pdf) uses the Madrid / dolphin Beamer template from the supplied Phase 1 deck. The [editable LaTeX source](replication_report.tex) is included.

The main run imports **all 29 precomputed feature scores** from the supplier. Our code reconstructs **none** of these features from raw records. It rescales the supplied scores, constructs the adjusted credit return, joins formation and return months, and estimates IPCA. The separate local 19-feature diagnostic is not the source of the headline result.

The feature file is published by **Open Source Bond Asset Pricing (OSBAP)**. Its released rank scores use [-1, +1]; dividing those scores by two puts them in the paper's [-0.5, +0.5] range. This does not halve bond prices or returns. Return-risk adjustment is a separate operation, following the paper's approach with the disclosed alternative inputs.

The 690,341 prepared rows contain **81,139 rows in the initial 36 training months** and **609,202 rows in the following 184 evaluation months**. Initial training rows are used rather than discarded. A completed evaluation month can subsequently enter the expanding training history. The 36-month starting rule follows the paper's Table IV.

The downloaded volatility feature uses up to 36 monthly returns, with a 12-observation minimum. The paper specifies 24 months. We have not rebuilt the 24-month version in the main run. This feature lookback is separate from model training: training starts with 36 months and grows to 219 months for the final December 2020 test. The experiment then stops.

The presentation covers the overview and result, original data, our data, feature construction differences, expanding training and testing, potential limitations, Instrumented Principal Component Analysis, defined evaluation metrics, and comparisons. It defines individual bonds and characteristic-managed portfolios before reporting their performance. Thirty-one main slides are followed by eighteen reference slides. The full feature-by-feature tables are in the appendix, after a visual 29-feature summary in the main presentation.

In HTML, select **Presentation / reading view**, navigate with arrow keys, and press **N** for speaker notes. The [feature comparison](feature_comparison.md) explains concrete differences and missing evidence instead of using unexplained status labels.

Rebuild using the existing environment: `python docs/build_replication_report.py`. Compile the generated LaTeX file twice with `pdflatex` for the PDF. Documentation builds do not run empirical estimation or download inputs. The [older methods-only deck](methods_deck.html) remains available.

## Factor-count experiment and coefficients

The completed [one-to-ten factor experiment](factor_count_experiment.md) holds every test key and month fixed. Individual-bond Total R² is 40.98% at one factor, 47.84% at five and 50.07% at ten. This is a sensitivity analysis, not an independent test for choosing the number of factors. The coefficient summary distinguishes Gamma, bond exposures and managed-portfolio weights.

Reproduce with the existing environment: `python factor_sweep.py --workers 6`, then `python summarize_factor_sweep.py`. The worker count is six and each worker uses one numerical thread. Do not create another environment. Only aggregate experiment results and coefficients are tracked; test predictions and licensed inputs stay local.


# Kelly–Palhares–Pruitt corporate bond IPCA: local TRACE research pipeline

## Implementation and data-source checks

[Independent numeric checks and fixed-sample experiments](implementation_check.md)
compare the production ALS with an observation-level QR least-squares estimator,
recalculate all four metrics independently and swap features/returns on identical
test observations. A float32 metric-accumulation issue was fixed without changing
predictions. Known provider age and industry-momentum definition differences are
now explicit. These checks do not establish equivalence to the original ICE data.

## New ML-feature route

`--revision ml_osbap` reads the existing
`../data/OSBAP_ML_Panel_Oct_2024.pkl`, projects only the 29 selected features,
and caches them in Parquet. Supplied ML model forecasts never enter the design.
The pickle reader allows only the inspected pandas/numpy serialization helpers.

```bash
python run.py --revision ml_osbap --stage audit
python run.py --revision ml_osbap --stage all
```

This route preserves the provider's ranked scores and divides them by two.
The provider replaces missing characteristics with monthly cross-sectional
medians before ranking. Finite released scores therefore do not certify an
original complete-case sample. This route performs no additional imputation.
It joins formation month t to OSBAP returns ending in calendar month t+1 by
exact CUSIP/month. Scaling uses raw OSBAP formation-month modified duration
and credit spread with the author-code 4.25 conversion and 0.25 floor.
Ranked duration/spread/DtS are never used for scaling or raw-value screens.
The sample ends in December 2020 to retain the paper's end date, although the
input ML panel continues through November 2022.

The estimator uses all 29 features plus a constant, K=5, zero alpha, 36 initial
training months, expanding estimation and the author-code metric conventions.
MKT and official FF5 comparisons use common observations. BBW remains separate
and unavailable until the original factor input is provided. See
[new-data results and provenance](ml_osbap_update.md).

This is a declared ICE-feature/OSBAP-return adaptation. Provider ranking samples,
raw analytics, return hedges, historical coverage and trading endpoints differ
from the original paper. Strict `paper` and `author_code` inputs are not silently
filled or marked verified. The methods presentation below still excludes findings.

## Methods presentation and replication audit

- [25-slide PDF presentation](methods_deck.pdf), previewable on GitHub
- [Standalone HTML presentation](methods_deck.html), with speaker notes
- [Replication audit and remaining comparisons](replication_audit.md)
- [Machine-readable local coverage audit](replication_audit.json)

The presentation explains the data, all 29 characteristics, IPCA/ALS, statistical
metrics and benchmark design. It intentionally excludes empirical findings.
Download the HTML and open it in a browser: arrow keys navigate, `N` shows notes,
`O` shows an overview and `F` enters fullscreen. No network connection is needed.

The November 5, 2026 audit reran 37 passing tests and confirmed that the strict
real-data run stops at its input contract. The main remaining task is completing
and verifying the canonical feature/return panel. Existing alternative fields do
not establish an exact ICE replication. The audit distinguishes implemented code
from completed empirical tables, and documents unfinished paper comparisons.

Reinspect existing local data without rebuilding the pipeline:

```bash
python audit_replication.py
```

## Current default: strict paper configuration

`run.py` now defaults to `--revision paper`. See `PAPER_CONFIGURATION.md` for
the verified article/author-code profiles, exact input contract, source hashes,
tests and remaining empirical blockers. `--revision author_code` follows the
downloaded MATLAB implementation, whose spread screen, DtS conversion and
evaluation weights differ from the article text. The strict default does not
silently run osbap_stable or fill missing paper inputs with proxies.

The previous sections below are historical alternative-data workflows.

## Current repair: use the OSBAP return panel

The earlier alternative-data default was `osbap_stable`. The original baseline and every
subsequent attempt remain in separate directories. Baseline notes below describe
the original implementation and must not be read as the current recommended run.

```
/Users/jeffreychan/ml/bin/python -u run.py --revision repair_v2 --stage trace
/Users/jeffreychan/ml/bin/python -u run.py --revision repair_v2 --stage features
/Users/jeffreychan/ml/bin/python -u run.py --revision osbap_stable --stage all
```

`repair_v2` reconciles messages using execution date and original sequence, with
original dissemination/report dates where supplied. It normalizes the three
status families. Missing report dates do not force whole-bond deletion. Remaining
unresolved events quarantine their execution day, known original execution day,
and potential original-candidate days. Other dates for the same bond survive.
Exact predecessor ids, unresolved messages and excluded dates are exported as
Parquet audit ledgers. Dates are never assigned to messages just because another
trade was nearby. This is an audited local-data adaptation, not a claim of byte-
identical output to WRDS or OSBAP's cleaner. Duplicate message payloads with a
missing report date in one extract are enriched from the other before counting;
contradictory known report dates quarantine the associated day.

Public OSBAP archives have been downloaded and inspected in `external/`:
`stage1_osbap_0k_volume_2025.parquet` and `main_panel_2025.parquet`.
`source_manifest.json` records actual schemas, SHA256 and source URLs. These
2025 vintage files differ from the current 2026 GitHub schema: e.g. monthly
ratings are public IG/HY bands, never 1-22 ratings. No assumption is made from
the presence of a column that it contains unrestricted original data.

`osbap_stable` uses the published **ret_vw - tret** as its target. Coupon accrual
and duration-times-yield-change proxies are retained only for diagnostic
comparisons; they do not replace the vendor target. Exact CUSIP/date joins link
monthly rows to the daily panel, and date-valid CCM links map the published
PERMNO to local accounting data. Public bond age and face value are included.
Local CRSP/Compustat features remain useful: no replacement of the raw files.
`lib`, `libd`, ML forecasts and other future-looking vendor diagnostics are never
used as model instruments. All selected characteristics are lagged one month.

Early months with no rolling history created nearly unidentified factor loadings
when missing instruments were indiscriminately replaced with zero. The stable
revision requires each selected nonconstant characteristic to be observed on at
least 30 bonds and 5% of that month's formation cross-section, before zero
imputation. This rule uses availability, not returns or subsequent performance.
It produces a history sample beginning August 2004 and a 60-month initial
training window, so forecasts begin August 2009. The final period is December
2020. The altered sample means its headline R2 cannot be compared directly with
the earlier 2007-start run as a controlled experiment.

`results/osbap_stable/formation_history_coverage.csv` records this screen;
`factor_conditioning.csv` records the beta design's condition number and factor
norms. The stabilized run is still an unscaled alternative-data K=5 exercise,
not the paper's exact ICE/DtS specification. Exact OAS, full numerical ratings,
paper D2D and some other characteristics remain unresolved. The published panel
also has distressed/default returns; large returns are reported, not deleted to
improve fit. Neither positive R2 nor converged ALS proves a successful replication.

Run-specific outputs are under `data/<revision>/` and `results/<revision>/`.
The original unqualified `results/` files are historical baseline outputs.

---

## Historical baseline notes

This project operates on the existing CSV files in `../data` and preserves the
original notebook and data. It uses the existing `/Users/jeffreychan/ml` Python
environment (`mlve`), with DuckDB as the sole added dependency. No new venv.

This is a **TRACE approximation study, not an exact replication of the ICE-based
2023 Journal of Finance paper**. The local TRACE extract is disseminated BTDS,
not Enhanced TRACE, and has capped volume and missing historical identifiers.

## Resources and running

`config.py` defaults to a DuckDB 60GB memory limit and 6 threads on the user's
96GB/12-core Mac. BLAS is also capped at 6 threads. Stages execute sequentially;
DuckDB's setting limits its buffer manager, not total process RSS. The workflow
does not try to allocate 60GB when a smaller amount suffices. Intermediate
Parquet and spill files live in this project, never the raw data folder.

From this directory:

```
/Users/jeffreychan/ml/bin/python -m unittest discover -v
/Users/jeffreychan/ml/bin/python -u run.py --stage all
```

Stages: `inventory`, `trace`, `features`, `model`, `all`. The current work was
executed directly by Codex; these commands are provided for reproducibility.
Do not run concurrent processes against the same DuckDB database.

## Inspect outputs

- `results/inventory.json`: actual paths, file sizes, headers and read errors.
- `data/*.checkpoint.json`: dependency fingerprints, row counts and timing.
- `results/trace_status_audit.csv`: counts of every observed status/as-of pair.
- `results/trace_cleaning_audit.json`: unresolved mutations and excluded bonds.
- `results/characteristic_coverage.csv`: all 29 paper characteristics, availability
  and exact/approximate/unavailable labels. No zero-valued fake characteristics.
- `results/model_instruments.json`: selected instruments and target definition.
- `results/als_diagnostics.csv`: convergence at each out-of-sample estimation.
- `results/oos_metrics.json`: exploratory fit and forecast metrics.
- `results/oos_proxy_portfolios.csv`: gross equal-weight and long-short results.
- `results/last_failure.txt`: latest failure, if a stage stops. An old failure
  should not be interpreted as the current status after a successful rerun.

## TRACE reconciliation

The observed status families are legacy `T/C/W`, BTDS `M/N/O`, and historical
144A `G/H/I`: new/cancel/correct. `asof_cd=R` identifies reversals. The two local
files overlap in 144A messages; message identity omits the source filename,
and final trade rows are deduplicated across the extracts.

Cancellation/correction matching uses bond, status channel and original message
sequence; known original dissemination date, execution date/time, price and
volume constrain the match. Original report date is NOT inferred from execution
date for delayed/as-of messages. When missing report dates leave multiple
candidates, the event is ambiguous. Reversals without original sequence require
an exact execution date/time/price/volume/side match. Every identified predecessor
in a correction chain is suppressed; only resolved terminal corrected nodes
can survive. Cancellation and reversal messages never become trades.

Sequence-only candidates also require a known original report/execution date,
or same-day non-as-of execution dates on both messages. A unique sequence match
somewhere in a twenty-year tape is not accepted without such a date anchor.

**Conservative resolved subset:** a bond with any unresolved or ambiguous
mutation, unknown status, missing sequence/date, or unsupported delayed-reversal
code is entirely quarantined. This intentionally sacrifices sample coverage
instead of silently retaining a potentially cancelled trade. It can generate
substantial selection bias: results apply only to the reported resolved subset.
This is not proof of complete TRACE reconciliation or a substitute for Enhanced
TRACE fields. Correction cycles and future-report anomalies are additional
reasons to inspect the audit before interpreting results. Message ids use a
64-bit hash; collision probability is small but not mathematically zero.

Whole-bond quarantine uses the full historical tape, including later mutations;
this is a retrospective sample restriction and introduces selection based on
future data. The out-of-sample exercise excludes future returns from estimation,
but is not a live investable universe backtest. Treat the proxy portfolio numbers
as descriptive diagnostics, not evidence of an implementable strategy.

Only positive prices below 1000 and ordinary sale-condition rows are retained.
Special trades marked Y/S are excluded. Capped volume is retained as text and
never treated as exact volume. Dealer identities and commission flags required
for Enhanced TRACE agency/dealer duplicate rules are absent: exact economic
trade deduplication cannot be guaranteed. Monthly price is the unweighted mean
of trades on the final observed trading day within seven calendar days of month
end; that is a declared transaction-price approximation, not an ICE evaluated
price. Data repair is not attempted for malformed/shifted records.

## Returns and Treasury approximations

`core.monthly_returns` supports coupon-inclusive total returns if actual accrued
interest, coupon and principal cash per 100 face are supplied. It supports credit
excess returns if actual matched Treasury holding returns are supplied. Missing
months are never bridged. Those required cash-flow inputs are absent locally.

The executed pipeline therefore uses separately named proxies:

- `price_return_proxy`: ratio of consecutive monthly clean transaction prices.
- `total_return_accrual_proxy`: price return plus annual coupon/12 divided by
  previous price. This is continuous coupon accrual, not actual coupon payment
  timing, accrued interest, default recovery or redemption accounting.
- `ytm_proxy`, `duration_proxy`: inferred from a simplified semiannual fixed
  coupon bond model, maturity rounded up to coupon periods and accrued interest
  ignored. Restricted to master FXPV, CORP, nonconvertible rows. Callable bonds
  cannot be excluded with the provided fields. No proprietary spread duration.
- `spread_proxy`: approximate YTM less interpolated constant-maturity Treasury
  yield, not option-adjusted spread.
- `treasury_return_proxy`: previous yield/12 minus previous approximate bond
  duration times the change in matched-tenor Treasury yield. This omits convexity,
  carry conventions, roll-down and actual Treasury coupon holdings; the tenor
  also rolls with maturity. No yield spread is presented as an observed return.
- `credit_excess_return_proxy`: the difference of the two return approximations.

No ICE/FISD data is fabricated. No exact maturity cash payment, default return,
issue size, issuance date, historical numerical rating, or ICE OAS is available.

## Links and information timing

Bond–CRSP uses the explicit `CUSIP` link file and its link_startdt/link_enddt.
CCM restricts link types LC/LU and primary flags P/C and respects LINKDT/LINKENDDT
(E/open ends are treated as open). Ambiguous overlaps are removed instead of
choosing an arbitrary issuer; unmatched bonds remain without issuer features.
TRACE master attributes must be valid at month end using stdt/enddt. Master
stdt is NOT used as issuance date. No CUSIP6 issuer shortcut is used.

CRSP monthly distribution duplicates are collapsed only if all selected monthly
fields agree, then uniqueness is asserted. Existing CIZ MthRet is used as exported;
no extra legacy delisting return is added. It remains the researcher's obligation
to verify CIZ release metadata and export completeness. Market cap is converted
from thousands to millions to match Compustat. Equity volatility is 365-calendar-
day daily return volatility annualized by sqrt(252), with 120 observations minimum.

Annual Compustat uses six-month reporting lag and a 550-day staleness limit.
Quarterly data uses the later of rdq and period end plus 120 days. Annual
profitability change requires an exact five-year fiscal-date match. Quarterly
turnover volatility uses one year of reported sales/assets; this window is an
explicit implementation choice. USD INDL/STD/consolidated rows are used.
Downloaded fundamentals can contain later restatements: reporting lags do not
make this a genuine historical-vintage point-in-time dataset.

Every model instrument is shifted one consecutive calendar month before the
target return; ranks use only that formation cross section, ties averaged,
[-0.5,0.5], missing ranks imputed to neutral zero. Instrument rank selection uses
only the first 60 training months. Missingness is not evidence of an observed zero.

## 29 characteristics and model

The complete Appendix A/Table AI list is declared in `features.CHARACTERISTICS`.
Available accounting/equity variables are constructed. Bond return moments and
spread momentum necessarily inherit return/OAS approximations. Numerical rating,
face value and age remain missing. Book/market leverage without minority interest,
a naive distance-to-default and spread/default-probability ratio are separate
proxy columns, not the exact paper measures. VIX is loaded, but VIX beta is left
unavailable because DEF and TERM *return factors* are absent; Treasury/Moody's
yield differences are not substituted as if they were return factors. Likewise
VaR of exact credit returns is unavailable; a separately labeled second-smallest
proxy credit return uses 36 calendar months, with 24 observations minimum.

Bond volatility uses about 24 calendar months (12 observations minimum), skewness
about 60 months (24 observations minimum). These lower minimums are approximation
choices and differ from requiring complete histories. Momentum uses five observed
consecutive months ending before the formation month; no missing-month bridging.
Industry adjustment uses SIC two-digit equal-weight industry momentum.

K=5 zero-alpha IPCA uses ALS and monthly sufficient statistics Z'Z/Z'r/r'r, avoiding
repeated observation-level Kronecker matrices. Loading matrices are QR normalized.
Factors are estimated per month; expected factors are their training-sample mean.
The expanding evaluation uses a 60-month initial training period and re-estimates
monthly. Target is UNSCALED proxy credit excess return, not the paper's main
duration-times-spread scaled ICE return. Nonconvergence stops evaluation.

Completed reconciliation and model evaluation have additional stage checkpoints.
Model reuse requires the same lagged panel values, factor data, instrument list,
training length and implementation fingerprint. Raw CSV metadata checkpoints use
path/size/mtime, not a full raw content hash. Python feature tables are rebuilt
from cached inputs; SQL materializations are atomically replaced. An interrupted
model run restarts estimation; only a fully completed model run is reused.

Benchmarks are zero, historical mean and pooled characteristic regression;
FF3+UMD conditional observed-factor fits are included when all monthly factors
are available. These are not FF bond five factors or BBW. Missing DEF/TERM/BBW
sources are a substantive replication gap.

Forecast R2 is one-step prediction. Contemporaneous total R2 estimates realized
test-month factors with frozen training loadings, a descriptive fit measure,
not a tradable forecast. Long-short results are equal-weight top-minus-bottom
quintiles, gross of costs, subject to the cleaned-subset sample selection.
Full in-sample factors/loadings are saved separately in ipca_k5.npz.

## Primary references

- Published five-factor paper, DOI 10.1111/jofi.13233:
  https://onlinelibrary.wiley.com/doi/10.1111/jofi.13233
- Author's research index and official code/data links:
  https://sethpruitt.net/research
- FINRA BTDS M/N/O cancellation/correction semantics:
  https://www.finra.org/sites/default/files/BTDS-specs-v4.6A.pdf
- Historical 144A G/H/I semantics:
  https://www.finra.org/sites/default/files/AppSupportDoc/p459641.pdf
- Historical message identifiers and reporting-day uniqueness:
  https://www.sec.gov/comments/sr-finra-2013-046/finra2013046-3.pdf

The official publisher replication ZIP returned HTTP 403 during this session;
the author Dropbox code link timed out. The old ChatGPT starter ZIP was not
present in Downloads. The previously tested core was improved directly here.
