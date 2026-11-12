# Historical replication audit

Audit date: 5 November 2026. Baseline: initial GitHub upload `5a70834` and local Parquet/run-status evidence. This is the **historical local-panel audit**, not the current main-run status. The subsequent ML dataset supplied counterparts to the ten previously empty columns. See the [ML update](ml_osbap_update.md), [implementation checks](implementation_check.md), and [current presentation report](replication_report.html).

## What blocked the original strict run?

The exploratory ETL did not produce a fully verified 29-characteristic canonical input with documented definitions, units and availability dates. This combined unfinished feature engineering, missing inputs and source differences. More RAM or CPU cores could not resolve that data contract.

It was inaccurate to reduce this to “no ICE / missing dates.” Returns, dates, duration and spread proxies existed. Their presence did not establish equivalence to the article. Some gaps were implementable from existing records; others required an additional source or an explicitly labeled TRACE adaptation.

| Check at this historical stage | Result | Interpretation |
|---|---|---|
| Existing environment, unittest discovery | 37 tests passed | Specified software checks passed; not empirical reproduction |
| Default `run.py --stage all` | Exit 1: Paper data contract not satisfied | Stopped before strict empirical ALS |
| `audit_replication.py` | Finite counts and alternative fields recorded separately | Empty canonical placeholders did not mean all source data were absent |
| Article / MATLAB source review | Metrics, benchmarks and exhibits compared | Scope and outstanding work documented |

Verified `data/paper_input.parquet` and `data/paper_factors.parquet` were absent. The strict runner accepted prepared canonical inputs; it was not an end-to-end raw-WRDS builder. Verification flags were not forced true.

## Historical panel inventory

Numbers below are finite-value counts, not definition certificates. Full evidence: [replication_audit.json](replication_audit.json).

| OSBAP plus local issuer panel | Finite bond-months | Interpretation |
|---|---:|---|
| All rows | 1,347,263 | Aug 2002–Dec 2020 |
| OSBAP credit excess return | 1,347,220 | `ret_vw − tret` existed |
| Duration proxy | 1,293,065 | Not certified ICE spread duration |
| Spread proxy | 1,293,065 | Not certified proprietary OAS |
| Rating band only | 1,347,263 | IG/HY is not numerical 1–22 rating |
| Book leverage without verified minority interest | 1,075,414 | Existing accounting inputs, unfinished definition check |
| Market leverage without verified minority interest | 1,071,893 | Same boundary |
| Naive distance-to-default proxy | 1,095,104 | Simplified formula, not certified D2D |
| VaR proxy | 620,719 | Window, return source and timing needed verification |
| All 29 canonical characteristics complete | **0** | Ten intentionally empty canonical placeholders |

The ten empty canonical fields were duration, spread, rating, momentum × rating, book leverage, market leverage, distance to default, spread-to-D2D, VaR and VIX beta. The separate repaired local TRACE panel had 1,756,052 rows and additionally lacked canonical age and face value. These are historical branch-specific counts. They do not describe the later ML route.

Zero complete cases did not mean zero useful records. Copying a proxy into a canonical column without documenting its meaning would not repair the experiment.

## Repair priorities recorded at that stage

| Priority | Work | Input boundary |
|---|---|---|
| P0 | Build canonical inputs with formula, source, units, availability and run profile | Do not change verification flags without evidence |
| P0 | Recover numerical historical ratings | Inspect local / WRDS FISD or vendor coverage |
| P0 | Validate OAS and spread-duration alternatives | Original ICE route requires original vendor analytics; TRACE adaptation must be labeled |
| P1 | Check D2D, default-risk ratio and leverage / minority interest | Existing accounting inputs may cover part of the work |
| P1 | Implement second-lowest-return VaR, 36 calendar months, minimum 24 valid returns | Tie to a declared return target and formation date |
| P1 | Estimate VIX beta with current / lagged VIX, Mkt−RF, SMB, HML, DEF and TERM | Treasury yield levels are not DEF / TERM returns |
| P1 | Verify volatility windows, industry classification and accounting release lags | Requires code and source verification, not only data purchases |
| P1 | Obtain FF5 and original-vintage BBW | Do not silently substitute corrected factors |
| P2 | Complete portfolio, K sweep, bootstrap, cost and integration exhibits | Requires valid inputs first |

No interpolation can create the missing 1999–2002 transaction history or identify a cancellation. Relative to Table IV’s January 1999 start, the August 2002 OSBAP panel begins 43 months later; the July 2002 local panel begins 42 months later.

## Metrics and comparisons: historical scope

`paper.py::paper_metrics` implemented Total R², observation-weighted asset TS R², monthly CS R², and relative pricing error, with separate article-text and author-code aggregation. Author-code filters include `T_i > 36` and `N_t > 5`. These are realized-factor-fit metrics, not historical-factor-mean forecasts. The historical strict branch had no empirical results for them. Later ML-route results are reported separately.

Thirty characteristic-managed portfolios aggregate the same bond fits; they are not a separately estimated 30-factor model. Re-estimated observable-model CS slopes, paper-consistent investment metrics and full portfolio comparisons were not complete.

| Comparison / exhibit | Historical implementation | Outstanding scope |
|---|---|---|
| Own-sample bond market | Scaled equal-weight market and rolling regression | Empirical common-sample run, completed later on ML route |
| Original BBW four factors | Regression code | Verified original input and empirical run |
| Equity FF5 | Regression code | Official five-factor input, obtained later |
| Common-sample IPCA comparison | Date intersection and refit support | Strict input absent; later ML comparison is separate |
| Managed, 25 size–maturity, industry portfolios | IPCA managed aggregation only | Full observable-model / portfolio comparisons |
| K=1…5 and in-sample tables | Solver accepts factor count; strict runner fixes K=5 | Full sweep and article tables |
| Alpha / wild bootstrap | Methods reviewed | Implementation and runs |
| Tangency, turnover, trading costs and bond–equity integration | Original source reviewed | Full port and validation |

Observable benchmarks use the latest 36 retained positions, require more than 24 complete observations, estimate an intercept in training but exclude it from factor fits, and use expanding historical factor means. The article Table V window is July 2004–December 2019. Earlier historical-mean, pooled-characteristic and FF3+UMD comparisons were exploratory substitutes, not all original comparisons.

## Why earlier results looked inconsistent

1. Forecast R² and realized-factor Total R² answer different questions.
2. The exploratory stable route used 60 initial months, selected features, missing-value handling and unscaled returns; the strict setup uses 36 months, 29 plus constant and DtS scaling.
3. Early exploratory fits had weakly identified directions and extreme factors; availability screening stabilized that branch, but changed the design.
4. Vendor, hedging and universe differences matter, but substantial useful returns and issuer data existed. “The data are unusable” was not supported.

## Methods deck and sources

The [25-page methods deck](methods_deck.html) and its [PDF](methods_deck.pdf) remain methods-only, now with English speaker notes in HTML. Arrows navigate, N opens notes, O opens overview, F enters fullscreen. Teaching charts are synthetic; they are not findings. The new [20-minute report](replication_report.html) includes results and updated caveats.

Sources: [KPP article](https://doi.org/10.1111/jofi.13233), [author research page](https://sethpruitt.net/research.html), [official FF5 definitions](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html), [OSBAP ML documentation](https://openbondassetpricing.com/machine-learning-data/). The local author manifest records package hashes. The deliberately zeroed MAT sample is not empirical data. Licensed inputs and third-party packages are not redistributed.
