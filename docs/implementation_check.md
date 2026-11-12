# Implementation validation and fixed-sample experiments

Audit date: 5 November 2026. The checks follow `1596d92`; raw inputs, prior fits and historical experiments are preserved. [Current report](replication_report.html) · [Aggregate evidence](implementation_check_summary.json).

## Conclusions

1. Independent ALS checks passed. No solver / metric error large enough to explain percentage-point R² differences was found.
2. Float32 metric accumulation was fixed. Maximum impact was approximately **0.000003 percentage points**; displayed two-decimal results are unchanged.
3. Same-named features are not necessarily identical. Provider age is years divided by tenor; KPP says years. Provider industry momentum is FF17 portfolio momentum; the local diagnostic uses an industry-adjusted bond measure. The [full feature comparison](feature_comparison.md) additionally documents volatility, VaR and VIX-beta differences.
4. On identical keys, switching the 19 shared feature sources changes Total R² by **0.32–0.83 points**; changing target return sources changes it by **2.55–3.06 points**. The evidence does not support “it must only be features.”
5. Neither route contains original ICE returns for a direct counterfactual, so this cannot identify every cause of the gap to Kelly.

## Documentation update: 12 November 2026

The unchanged empirical model code passed a fresh **50-test** unittest run. The initial English report version was checked in desktop and mobile browser views, including keyboard navigation and notes; all 23 pages in that initial presentation version fit without content overflow. That initial 23-page PDF was rendered and inspected. Definitions were expanded by comparing the provider paper with KPP Appendix A. No new empirical model estimation was performed.

## Factor-count extension: 12 November 2026

The separate [factor-count sensitivity](factor_count_experiment.md) completed K=1 through K=10 on identical test keys. A batched implementation of the same author ALS updates passed independent K=1/5/10 update comparisons. Its full-sample K=5 fitted returns agree with the retained baseline to 4.14 × 10⁻¹⁵. All ten runs converged. The extended suite passed 52 tests. No original model outputs were overwritten.

## Numerical validation

| Check | Independent method | Result |
|---|---|---|
| Four metrics | Asset × month matrix calculation, separate from production groupby | Maximum difference <2.3 × 10⁻¹⁵ after precision fix |
| ALS step | Observation-level regression / pooled least squares rather than moment normal equations | Early / late maximum fitted-return difference <7 × 10⁻¹⁵ |
| Converged ALS | Independent SciPy QR estimator | Two windows of 3,600 observations; both implementations 33 iterations; relative fitted-return RMSE <9 × 10⁻¹⁵ |
| Actual feature timing | Source score / 2, formation t to calendar t+1 | All 690,341 rows agree |
| Return / DtS construction | Recompute from saved raw returns, Treasury returns, duration and spread | Maximum difference zero |
| Regression suite | Existing tests plus independent reference / precision cases | **50 tests passed** |

Source review covered author `num_IPCA_estimate_ALS.m`, `Table_4.m`, `JF2_scaling_choices.m`, `r2_ts.m`, `r2_cs.m` and `alphanorm.m`: Nt weighting, vectorization order, Cholesky / SVD normalization, signs, stopping rules, realized factors, 36-position rolling windows, >24 completeness and minT / minN.

### MATLAB was attempted, but did not execute

A later inspection found `/Applications/MATLAB_R2023a.app`, correcting the earlier PATH-only conclusion that MATLAB was absent. Its x86_64 executables returned **Bad CPU type in executable**. Rosetta was not installed and MATLAB was not replaced. Therefore independent Python / SciPy validation passed, but **original MATLAB runtime equivalence did not pass**. Fixtures and the generated driver remain under local `results/implementation_check/matlab/`; `check_matlab.py` provides the rerun path.

## Precision correction

Some saved targets were float32. Production metric squaring / accumulation retained this lower precision, whereas the independent reference used float64. `paper_metrics` now explicitly casts returns, fits and forecasts to float64. Metrics and benchmark summaries were refreshed from the **same predictions**, without re-estimating, changing parameters, samples or returns. Largest R² change: 2.96 × 10⁻⁸. Original values and changes are retained in local `metric_precision_fix.json` and aggregate evidence.

## Feature-definition checks

DNR October 2024 Table A.5 defines age scaled by tenor and FF17 industry-portfolio momentum. KPP Appendix A defines years since issuance and industry-adjusted bond momentum.

| Feature comparison | Mean within-month rank correlation | Interpretation |
|---|---:|---|
| ML coupon vs local | 0.9997 | Strong agreement supports key alignment |
| Face value | 0.9915 | Strong agreement |
| Equity momentum | 0.9960 | Strong agreement |
| ML age vs years | **0.0766** | Not the same quantity |
| ML age vs years / original tenor | **0.8396** | More consistent with provider definition, not exact equality |
| ML industry momentum vs local residual | **−0.0397** | Different concepts |

These are adapter / definition differences, not proof that OSBAP is wrong or the IPCA solver is broken. Having all 29 named fields did not establish exact definitions. Consult the current feature table for additional provider-history and transformation differences.

## Controlled feature and target switches

All cases fix keys, available months, K=5, zero alpha, 36 initial months, expanding estimation, the same DtS denominator, monthly ranking and metric conventions. Main 19-feature cases require all raw local shared features to be present and at least 30 bonds in a month. These are diagnostic complete cases, not the original article sample.

- Training-inclusive panel: **221,710 observations**, April 2008–December 2020, 153 months.
- OOS: **189,190 observations**, April 2011–December 2020, 117 months.
- All six cases have identical test `(bond_id,date)` keys.
- Local target is an earlier price / coupon / Treasury approximation; OSBAP target is `ret_vw − tret`. Neither is the original ICE target.

| Features | Target | Total R² |
|---|---|---:|
| ML 19 shared | OSBAP | **52.44%** |
| Local 19 shared | OSBAP | **52.77%** |
| ML 19 shared | Local approximate | **54.99%** |
| Local 19 shared | Local approximate | **55.82%** |
| ML all 29 candidates | OSBAP | **52.75%** |
| ML 29, age replaced with actual years | OSBAP | **52.38%** |

With OSBAP target fixed, switching 19-feature sources changes fit by 0.32 points; with the local target, 0.83 points. Target switching changes fit by 2.55 points with ML features and 3.06 with local features. Adding ten ML features adds 0.31 points on these keys. Correcting age to years reduces fit by 0.37 points: higher fit is not evidence of a more faithful definition.

Unscaled credit returns have correlation 0.9729 but mean absolute difference **41.06 bps per month**. Correlation does not imply numerical identity. These diagnostic values cannot be treated as improvements over the main 47.84% or common-benchmark 36.09%, since dates and assets differ. Without original ICE targets, they do not identify which source explains the original-paper gap.

## Outstanding verification

Original ICE returns / OAS / spread duration / raw missing masks; all original feature recipes, ranking universes and publication / restatement rules; compatible original MATLAB execution; complete BBW, portfolio, bootstrap and investment-cost exhibits. The methods deck remains methods-only.

## Reproduction and retained evidence

```bash
python -m unittest discover -q
python check_replication.py --stage numeric
python check_replication.py --stage controlled
python check_matlab.py --stage prepare
# Run the generated local run_author_checks.m in compatible MATLAB first.
python check_matlab.py --stage compare
```

Controlled cases have checkpoints; the first five were successfully reused when adding the age sensitivity. Bond-level data and predictions remain local. Git contains code, reports and [aggregate JSON](implementation_check_summary.json).

Sources: [KPP article, equations 1–10 / Appendix A](https://doi.org/10.1111/jofi.13233), [original author package](https://sethpruitt.net/research.html), [DNR October 2024, Table A.5 and §2.1](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf#page=83).
