# ML / OSBAP dataset integration

Run audit: 5 November 2026. This `ml_osbap` route is separate from the strict `paper` / `author_code` branches; prior data and estimates are retained. Later [implementation checks](implementation_check.md) validated numerics and refreshed float64 metrics. The [current report](replication_report.html) and [feature comparison](feature_comparison.md) add the documented volatility, VaR and VIX-beta differences alongside age and industry momentum.

## Source inspection

The existing `ml` environment read the user-supplied `OSBAP_ML_Panel_Oct_2024.pkl`; no environment or dependency installation was needed.

- 1,102,569 rows, 381 columns, July 2002–**November 2022**, based on actual file dates rather than the website’s December endpoint.
- No duplicate `(cusip,date)` keys. ICE index labels include H0A0 / C0A0.
- All selected 29 scores are finite, including counterparts to the ten previously empty local canonical fields. `RATING_NUM` spans 1–22.
- `dts`, duration and spread predictor scores are ranked, not raw units; they cannot supply raw DtS or screens.
- **The provider already median-imputed missing characteristics before ranking.** No additional project imputation does not mean original complete-case data. The raw missing mask cannot be recovered by deleting zero scores.
- Pickle globals are restricted to audited pandas / NumPy serialization helpers; projected Parquet is cached for downstream runs.

## Predictor / target alignment

The explicit `ml_osbap.py` map selects only the 29 characteristics. Lasso, ridge, neural-network and other precomputed forecasts are excluded. Equity momentum uses `ret_6_1`, consistent with the author WRDS mapping. A field name alone does not certify its raw construction.

| Setting | Actual implementation |
|---|---|
| Predictor scores | Preserve provider ranks; divide by two; no post-join reranking or arbitrary sign changes |
| Timing | Formation month t to next **calendar month** t+1 |
| Join | Exact CUSIP and month; no interpolation or skipping over missing months |
| Credit excess return | OSBAP `ret_vw − tret` |
| Raw analytics | Formation-month `md_dur`, `cs`; `sig_dt <= formation_date` |
| Denominator | `max(md_dur × cs × 4.25, 0.25)`, public-code normalization |
| Screens | Duration ≥0.25 years; spread 20–2,000 bps |
| Instruments | All 29 scores plus constant |
| Model | K=5, zero alpha, author-style ALS, 36 initial months, expanding OOS |
| Evaluation | Author-code weights / minT / minN; same-fit article-formula sensitivity retained |
| End date | December 2020; 2021–2022 source records audited but excluded from estimation |

Monthly `cs` / `md_dur` were checked against daily `credit_spread` / `mod_dur` using CUSIP plus signal date: 1,794,218 joins, with median and 99th-percentile differences zero. These are QuantLib yield / Treasury credit spread and modified duration, not certified ICE OAS and proprietary spread duration. Current online dictionaries may describe a later release than the downloaded files.

## Sample attrition

| Step | Remaining rows | Removed at step |
|---|---:|---:|
| Formation records with target through Dec 2020 | 961,759 | 0 |
| All 29 supplied scores finite | 961,759 | 0 |
| Raw formation analytics available | 745,229 | 216,530 |
| Signal available by formation | 745,229 | 0 |
| Finite target | 702,574 | 42,655 |
| Valid return endpoints | 702,574 | 0 |
| Duration screen | 702,550 | 24 |
| Spread screen / final | **690,341** | 12,209 |

The final panel contains 17,265 bonds across 220 months, September 2002–December 2020. Every monthly instrument matrix has rank 30; maximum condition number is 52.84. The DtS floor binds for 39.27% of rows. The largest attrition now comes from intersecting ICE-derived predictors with TRACE analytics / targets, not empty predictor columns.

## Main estimates

OOS: September 2005–December 2020, 184 months, 609,202 individual-bond observations. All 184 expanding estimates converged; maximum 140 iterations.

| Author-code metric | Individual bonds | 30 managed portfolios |
|---|---:|---:|
| Total R² | 47.84% | 99.07% |
| Time-series R² | 40.75% | 87.64% |
| Cross-sectional R² | 30.92% | 96.13% |
| Relative pricing error | 43.43% | 4.96% |

These are realized-factor fits. Supplementary historical-factor-mean forecast R² is **−0.073%** for individual bonds and **−0.853%** for managed portfolios. The fitted R² is not equivalent forecasting ability.

Author-code TS / RPE use assets with more than 36 OOS observations (7,128 assets). Total uses all scored rows. Same-fit article-formula metrics have different eligibility / aggregation; do not mix columns. See the report’s full comparison appendix.

## Completed common-sample benchmarks

All three models use the same **277,255** bond-months, 172 OOS months, September 2005–December 2019. Rolling-history requirements shrink the sample. Do not compare this IPCA row directly with 47.84% above as a model improvement or deterioration.

| Model | Total R² | TS R² | CS R² | Relative pricing error |
|---|---:|---:|---:|---:|
| Own-sample bond market | 25.85% | 32.51% | 21.18% | 45.10% |
| Equity FF5 | −4.52% | −7.22% | −18.32% | 61.63% |
| K=5 IPCA | 36.09% | 38.87% | 28.15% | 30.74% |

Official FF5 percentages were converted to decimals; download vintage and SHA-256 are retained. This is the current official history, not frozen 2023 data. Original BBW factors are unavailable. Observable managed, size–maturity and industry comparisons, alpha bootstrap, trading costs and tangency exhibits remain incomplete.

## Interpretation limits

1. Predictor and target vendors, vintages and universes differ. Provider ranking and upstream median imputation differ from the original complete-case design. Zero-score mass points (e.g. volatility / skewness 13.34%, VIX beta 12.40%, D2D 10.11%) are not proof that every zero was originally missing.
2. Pre-2002 records cannot be reconstructed from this release. This is an alternate-data methodology replication, not exact ICE-sample reproduction.
3. Return-based predictors may use ICE histories while targets use TRACE histories.
4. 316,934 return intervals start before formation calendar month-end; 317,934 end before target month-end. Stale endpoints / asynchronous pricing remain. Passing calendar checks does not certify a tradable strategy.
5. Provider age, industry momentum, volatility, VaR and VIX-beta definitions have documented differences. Other raw formulas, histories and release lags are not fully certified.
6. Strict data-contract flags were not bypassed. Original licensed inputs and complete article exhibits are still absent.

## Reproduction

```bash
python run.py --revision ml_osbap --stage audit
python run.py --revision ml_osbap --stage all
python -m unittest discover -v
```

This integration-stage snapshot passed **46 tests** (later implementation validation passed 50). Local `results/ml_osbap/` retains predictions, source hashes, monthly counts, diagnostics and sensitivity metrics. Git contains only code, documentation and aggregate summaries; no raw pickle or bond-level records. Machine-readable evidence: [ml_osbap_summary.json](ml_osbap_summary.json).

Sources: [provider ML documentation](https://openbondassetpricing.com/machine-learning-data/), [DNR October 2024 §2.1 / Table A.5](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf), [stage 1 dictionary](https://github.com/Alexander-M-Dickerson/trace-data-pipeline/blob/main/stage1/DATA_DICTIONARY.md), [monthly dictionary](https://github.com/Alexander-M-Dickerson/trace-data-pipeline/blob/main/stage2/DATA_DICTIONARY.md), [official FF5](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html), and locally inspected author MATLAB preprocessors, ALS and metrics.
