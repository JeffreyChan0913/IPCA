# Feature-definition comparison

Definitions are compared with KPP Appendix A and the October 2024 DNR provider paper, Table A.5. All supplied scores were median-imputed and ranked by the provider; no row is certified an exact source-level replication.

| # | Feature / field | Paper construction | Current construction | Strictly identical? |
|---|---|---|---|---|
| 1 | Bond age | Years since issuance. | Provider age divided by tenor. | No: tenor normalization |
| 2 | Coupon | Contractual coupon rate. | Imported annualized coupon score. | Unverified: raw values |
| 3 | Face value | Bond face amount. | Imported face-value score. | Unverified: units / vintage |
| 4 | Book-to-price | (Shareholder equity + preferred stock) / market equity. | Imported accounting / equity score. | Unverified: raw recipe |
| 5 | Debt / EBITDA | Total debt divided by EBITDA. | Provider quarterly debt / (sales − COGS − SG&A). | Unverified: timing / recipe |
| 6 | Duration | Spread sensitivity of the bond price. | Imported ICE-derived spread-duration score; separate OSBAP modified duration for scaling. | Unverified: vendor / scaling |
| 7 | Equity momentum | Equity return over months 6–2. | Imported six-month score excluding recent month. | Unverified: aggregation |
| 8 | Earnings-to-price | Net income / equity market capitalization. | Imported net-income / market-equity score. | Unverified: reporting lag |
| 9 | Equity market cap | Issuer equity market capitalization. | Imported market-equity score. | Unverified: original universe |
| 10 | Equity volatility | Volatility of issuer equity returns. | Provider 180-day window; author WRDS preprocessing maps rvol21d. | Unverified: window alignment |
| 11 | Firm total debt | Long-term plus short-term issuer debt. | Imported total-debt score. | Unverified: accounting vintage |
| 12 | Bond momentum | Bond momentum over months 6–2. | Provider six-month return sum excluding recent month. | Unverified: return definition |
| 13 | Industry momentum | Industry-adjusted bond momentum over months 6–2. | FF17 industry-portfolio momentum. | No: industry portfolio |
| 14 | Momentum × rating | Bond momentum interacted with numerical rating. | Imported momentum × rating score. | Unverified: inputs |
| 15 | Book leverage | (Equity + debt + minority − cash − inventory) / (equity − preferred). | Provider quarterly accounting leverage. | Unverified: recipe / lag |
| 16 | Market leverage | (Market equity + debt + minority + preferred − cash − inventory) / market equity. | Imported market leverage score. | Unverified: recipe / lag |
| 17 | Turnover volatility | Quarterly standard deviation of sales / assets. | Imported turnover-volatility score. | Unverified: history / timing |
| 18 | Spread | Option-adjusted spread (OAS). | Imported ICE-derived OAS score; raw OSBAP credit spread for scaling. | Unverified: vendor / scaling |
| 19 | Operating leverage | (Sales − EBITDA) / EBITDA. | Imported operating-leverage score. | Unverified: recipe / lag |
| 20 | Profitability | Nonfinancial: (sales − COGS) / assets; separate financial-firm definition. | Provider gross profitability (REVTQ − COGSQ) / ATQ. | Unverified: financial branch |
| 21 | Profitability change | Five-year change in profitability. | Imported five-year change score. | Unverified: availability lag |
| 22 | Rating | Numerical credit rating: 1 = AAA, 22 = default. | Imported rating score; raw RATING_NUM spans 1–22. | Unverified: vendor history |
| 23 | Distance to default | Distance-to-default measure; paper cites Shumway (2001). | Provider cites Bharath–Shumway (2008). | Unverified: exact raw recipe |
| 24 | Bond skewness | Skewness of past 60 monthly bond returns. | Provider 60-month window, min 12, expanding early history. | Unverified: history / returns |
| 25 | Spread momentum | Log spread six months ago minus current log spread. | Imported six-month spread-momentum score. | Unverified: endpoints |
| 26 | Spread / default risk | OAS / [1 − Φ(distance to default)]. | Imported spread-to-default-risk score. | Unverified: raw inputs |
| 27 | Bond volatility | Standard deviation over past 24 monthly returns. | Provider 36-month window; min 12, expanding early history. | No: 36 vs 24 months |
| 28 | Value at risk | Second-lowest credit excess return in 36 months; at least 24 observations. | Provider historical 95% VaR of TOTAL returns; min 12, expanding to 36. | No: returns / tail / history |
| 29 | VIX beta | Sum of current and lagged VIX-level coefficients; 60 months; equity, DEF and TERM controls. | Provider documents differenced VIX and lag, min 12 with expanding history. | No: transformation / history |

Sources: [KPP (2023)](https://doi.org/10.1111/jofi.13233), [DNR, October 2024](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf). Exact imported field keys are retained in [feature_comparison.json](feature_comparison.json). See the [report](replication_report.html) for timing, source, rank and metric limitations.
