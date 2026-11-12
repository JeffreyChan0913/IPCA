# One to ten latent IPCA factors

This sensitivity experiment changes only the number of latent factors in Instrumented Principal Component Analysis (IPCA). It uses the existing public-data adaptation, rather than the original ICE experiment. The original K=5 result and all earlier runs remain unchanged.

## Fixed design

- Same 29 released characteristic scores plus a constant, same rank treatment and return-risk adjustment.
- Same 690,341 estimation rows, starting September 2002 and ending December 2020.
- First 36 completed months for initial training, followed by an expanding history.
- Same 609,202 test bond-months and 184 test months, September 2005–December 2020. Exact key order was validated for all ten runs.
- Original-author conditional least-squares objective, parameter tolerance 0.0001 and maximum 2001 updates. All 1,840 expanding estimates converged. The largest iteration count was 467.
- Six worker processes, with one numerical thread per worker. Monthly checkpoints allow interrupted runs to resume.

The new solver batches the same matrix algebra instead of looping over Kronecker products in Python. Independent update comparisons for K=1, 5 and 10 passed. Across the full K=5 test panel, the maximum fitted-return difference from the retained baseline was **4.14 × 10⁻¹⁵**.

## Results

The main table uses the article's metric aggregation. Forecast R² uses only historical factor means. Higher fitted-return R² does not establish the same advance forecasting ability.

| Factors | Individual-bond Total R² | Managed-portfolio Total R² | Individual-bond forecast R² |
|---|---:|---:|---:|
| 1 | 40.98% | 92.30% | -0.169% |
| 2 | 43.65% | 95.36% | -0.228% |
| 3 | 45.93% | 97.64% | -0.173% |
| 4 | 47.39% | 98.83% | -0.178% |
| 5 | 47.84% | 99.07% | -0.073% |
| 6 | 49.05% | 99.44% | 0.051% |
| 7 | 49.34% | 99.50% | 0.086% |
| 8 | 49.58% | 99.54% | 0.108% |
| 9 | 49.80% | 99.58% | 0.133% |
| 10 | 50.07% | 99.62% | 0.145% |

The gain from five to ten factors is 2.23 percentage points of pooled individual-bond fit. Additional flexibility can explain more common return variation, but the same already-used test period cannot independently choose a preferred K. An untouched validation/test design is needed for model selection. K=10 also changes the paper's five-factor configuration.

Full four-metric results, convergence information, source signature and the exact common-key hash are retained in [factor_sweep_summary.json](factor_sweep_summary.json). This includes both article-formula and public-author-code metric profiles.

## What the weights mean

`Gamma` contains 30-by-K coefficients translating characteristic scores into factor exposures. A bond's `beta` is its characteristic vector multiplied by Gamma, and beta weights factor returns in the bond's fitted return. Neither Gamma nor beta is a portfolio allocation, and their entries need not sum to one. Characteristic-managed portfolios use a separate score-divided-by-bond-count rule.

The [coefficient summary](coefficient_summary.json) reports all 150 Gamma entries for K=5, their histogram and exposure quantiles for 4,540 December 2020 bonds. This is one common training window through November 2020. It avoids mixing factor labels that can rotate across successive model fits. Gamma columns are orthonormal under the existing normalization. Entries and signs depend on the factor coordinate convention. A large coefficient or row norm is not causal feature importance. Row norms remain unchanged under orthogonal rotations, but that property alone does not turn them into economic importance scores.

The [presentation](replication_report.html) shows the coefficient distribution, bond-exposure quantiles, and an appendix with every Gamma coefficient. No bond-level records are committed.

## Reproduce with the existing environment

```bash
python -m unittest test_factor_sweep -v
python factor_sweep.py --workers 6
python summarize_factor_sweep.py
python docs/build_replication_report.py
```

Compile the generated `docs/replication_report.tex` twice with `pdflatex` to update the template-based PDF. The report builder reads committed aggregate summaries, so building the presentation itself does not require licensed inputs or re-estimation. Re-estimation requires the local prepared model panel.

Numerical code reuses the estimator normalization documented in `author_als.py`. Methods references: [original article](https://doi.org/10.1111/jofi.13233), [author research page / replication package](https://sethpruitt.net/research.html).
