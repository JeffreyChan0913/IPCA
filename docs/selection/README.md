# Which corporate bond factors improve forecasts?

**September 2005 – December 2020 · 184 test months · 609,202 bond-months**

Chronos achieved the strongest forecast in this comparison by choosing **five of ten factors each month**. Forecast R² reached **1.546%**. Letting the number change each month reduced it to **1.011%**. All three methods did better with five selected factors than with all ten.

The original five-factor Instrumented Principal Component Analysis (IPCA) model scored **-0.073%**. That model fits five factors from scratch. Here we fit ten together and decide which five forecasts to keep. The five identities can change every month.

## 1. How much did selection help?

![Forecast accuracy by forecasting method and selection rule](forecasts.png)

| Forecast method | All ten | Select five | Adaptive | Mean adaptive count |
| --- | ---: | ---: | ---: | ---: |
| Bootstrap | 0.145% | 0.663% | 0.531% | 5.99 |
| Quantile trees | -1.298% | 0.406% | 0.196% | 6.11 |
| Chronos | -0.811% | 1.546% | 1.011% | 5.55 |

Each month we multiply the bond’s exposures by the selected factor forecasts and sum them. The other forecasts are set to zero. Forecast R² measures the reduction in total squared error relative to predicting zero for every bond. A negative value means the zero forecast was better. The earlier **47.84%** measures fit using realized returns from the same month, so it answers a different question.

## 2. Which factors helped?

![Selection counts and forecast contribution by factor position](factors.png)

The upper panel counts months in which each factor was among the five selected. In the lower panel we remove one selected factor at a time without refitting or replacing it. Positive values mean removing it hurt the forecast. A dash means it was never selected. Effects can interact and should not be added.

- **F6 and F7** helped across all three methods. Chronos selected them in 146 and 177 months. Removing them individually cost 0.437 and 0.385 percentage points.
- **F4** had the largest Chronos contribution (+0.557 points) in only 23 months. Its effect is concentrated.
- **F9** was selected in every Chronos month, yet dropping it improved the score by 0.054 points. Low estimated uncertainty alone cannot establish usefulness.

F1–F10 identify positions in each month’s re-estimated factor matrix. Their signs, order and underlying exposures can change. These comparisons describe positions across windows. Identifying persistent economic drivers such as credit or liquidity requires separate loading analysis.

## 3. Does uncertainty add more than a simple volatility filter?

| Method | Random five | Quietest five | Ranked five | Random adaptive | Quietest adaptive | Ranked adaptive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bootstrap | -0.178% | 0.796% | 0.663% | -0.089% | 0.669% | 0.531% |
| Quantile trees | -0.645% | 0.685% | 0.406% | -1.027% | 0.084% | 0.196% |
| Chronos | -0.245% | 1.050% | 1.546% | -0.352% | 0.892% | 1.011% |

The random control averages squared error over all equally likely subsets of the same size. The quietest control ranks historical factor standard deviations. Both keep each method’s own point forecasts. Chronos beat the quietest five by about half a percentage point. Bootstrap and quantile trees both trailed that simple rule.

### Difference in forecast R², in percentage points

| Select five using | Compared with | Difference | 95% interval |
| --- | ---: | ---: | ---: |
| Bootstrap | All ten | +0.518 | -0.238 to +1.262 |
| Bootstrap | Adaptive count | +0.132 | -0.639 to +0.654 |
| Bootstrap | Low volatility | -0.134 | -0.478 to +0.138 |
| Quantile trees | All ten | +1.704 | +0.061 to +3.444 |
| Quantile trees | Adaptive count | +0.211 | -0.658 to +1.019 |
| Quantile trees | Low volatility | -0.279 | -1.240 to +0.196 |
| Chronos | All ten | +2.357 | +0.761 to +3.761 |
| Chronos | Adaptive count | +0.535 | +0.181 to +1.127 |
| Chronos | Low volatility | +0.497 | +0.063 to +1.472 |

Each interval resamples paired monthly errors and target sums of squares in 5,000 circular 12-month block draws. These descriptive intervals condition on the saved forecasts. They do not adjust for trying multiple strategies. An interval spanning zero leaves the direction uncertain.

Starting the score in January 2010 gives **1.469%** for Chronos selecting five and **1.151%** for adaptive Chronos. This excludes crisis months from scoring only. Training still includes earlier history.

## 4. Would better forecasts have improved a portfolio?

![Adaptive factor counts and simulated net wealth](paths.png)

The top chart shows the three adaptive rules. The bottom chart compares the original model with the three Chronos rules. Each simulation starts with one dollar. We charge 0.10% of the traded amount, including initial purchases.

| Portfolio | Gross growth | Net growth | Volatility | Sharpe | Sortino | Worst drawdown | Turnover |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original five | 0.43% | -0.48% | 1.70% | -0.28 | -0.31 | -11.30% | 76% |
| Bootstrap · all | 1.60% | 0.51% | 1.05% | 0.49 | 0.69 | -4.24% | 90% |
| Bootstrap · five | 1.48% | 0.43% | 1.28% | 0.34 | 0.47 | -5.70% | 87% |
| Bootstrap · adaptive | 1.51% | 0.42% | 1.30% | 0.33 | 0.44 | -5.87% | 90% |
| Quantile trees · all | 1.44% | 0.06% | 1.19% | 0.06 | 0.07 | -5.70% | 114% |
| Quantile trees · five | 1.14% | -0.47% | 1.36% | -0.34 | -0.42 | -9.62% | 133% |
| Quantile trees · adaptive | 1.24% | -0.31% | 1.37% | -0.22 | -0.27 | -7.93% | 129% |
| Chronos · all | 1.68% | 0.54% | 1.09% | 0.50 | 0.71 | -5.39% | 94% |
| Chronos · five | 1.80% | 0.60% | 1.08% | 0.57 | 1.19 | -4.01% | 98% |
| Chronos · adaptive | 1.74% | 0.49% | 1.17% | 0.42 | 0.78 | -6.71% | 103% |

Growth is compounded annually. Volatility and the two ratios use annualized monthly net excess returns with a zero hurdle. Sharpe divides the mean by volatility. Sortino uses downside deviation. Drawdown is the worst decline from a prior peak. Turnover is the monthly average sum of absolute changes in weights after return drift.

**Execution limits.** These are retrospective simulations on matched rows. Of 732,082 formation candidates, 41,741 had no next-month match. They are excluded from scoring and portfolio construction. Actual exits, defaults, quotes and release times for all 29 inputs remain unresolved. No retained start preceded or matched the recorded signal day. Chronos was released after the test period and its pretraining history may overlap the evaluation dates. Neither the model nor these returns are established as historically tradable.

## 5. How the experiment works

We adapt [Engel, Chen, Polak and Boier (2025), equations 7–8 and pages 5–6](https://arxiv.org/abs/2511.17462v1) to the existing [bond replication](https://github.com/JeffreyChan0913/IPCA). Their conditional autoencoder extracts 50 equity factors. We use ten monthly bond factors from IPCA, starting with 36 training months and expanding by one month. Each forecast uses the historical factors in that month’s training checkpoint. Later estimates never replace earlier forecasts.

1. **Forecast.** Bootstrap uses the historical mean and 4,096 resampled monthly vectors for the 5th and 95th percentiles. Quantile trees use 37 lagged and rolling inputs, three peers ranked by absolute expanding correlation, 50 rounds, depth 3 and learning rate 0.05. We use CPU XGBoost with one exponential observation-weight draw per factor fit as an approximation to Bayesian weighting. Chronos-Bolt Base predicts nine deciles without fine-tuning.
2. **Rank.** For each factor, average the absolute gaps between its forecast quantiles and its central forecast. Use the median for both trees and Chronos. Trees include the median in the three-term average. Smaller values rank first. Factor scale can affect the ranking.
3. **Choose the count.** For the adaptive rule, start with five for 12 months. Track gross returns for every count from one to ten. Use only the last 12 completed months to score each count by its Sortino ratio. Smooth the scores with the paper’s log-sum-exp objective and penalize changes in log count (λ = 1, η = 2, denominator offset 10⁻⁸). Round the resulting count.
4. **Simulate.** Solve for tangency weights using the selected history’s sample covariance and forecast vector. Normalize factor weights to sum to one. Map them through the full IPCA exposure pseudoinverse and reverse each bond’s return scaling. Retain the 300 largest absolute bond weights, normalize gross exposure to one and apply unscaled Treasury-hedged credit returns. No explicit market-neutrality constraint is imposed. The cost assumption follows the equity paper and has not been calibrated to bond trades.

This extension tests factor selection. It does not retrain the stock autoencoder, impose its six-month stock reporting lag or reproduce the paper’s equity ensembles.
