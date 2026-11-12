# Characteristic definitions and comparison

The paper defines its characteristics in Appendix A. Our supplied scores come from the October 2024 Open Source Bond Asset Pricing release. We have ranked scores rather than every original measurement. The last column describes a concrete difference or the evidence needed to establish equality.

| Feature | Paper construction | Our supplied feature | Difference or evidence gap |
|---|---|---|---|
| Bond age | Years since the bond was issued. | Years since issuance divided by the bond’s original life. | Different: a 5-year-old 10-year bond becomes 0.5, rather than 5. |
| Coupon | The contractual annual coupon rate. | The provider’s coupon score. | Same type of input. We have its rank, so cannot compare the original coupon values. |
| Face value | The amount outstanding for the bond issue. | The provider’s issue-size score. | Same type of input. Original amounts and historical updates are unavailable for comparison. |
| Book-to-price | Book equity plus preferred stock, divided by equity market value. | The provider’s book-to-price score. | The concept matches. Original accounting inputs and release dates have not been matched. |
| Debt / earnings before interest, taxes, depreciation and amortization (EBITDA) | Total debt divided by EBITDA. | Quarterly debt divided by sales minus cost of goods sold and selling, general and administrative expenses. | Exact accounting inputs and release dates have not been matched. |
| Duration | Price sensitivity to a change in the credit spread. | The provider’s ICE-derived spread-duration score. | The predictor has the same concept. Our separate return-scaling input is modified duration. |
| Equity momentum | Issuer stock return over months 6 to 2 before formation. | Provider six-month momentum excluding the latest month. | The intended period is similar. Exact compounding and source returns have not been checked. |
| Earnings-to-price | Net income divided by equity market value. | The provider’s earnings-to-price score. | Original earnings, equity values and publication dates have not been matched. |
| Equity market capitalization | Market value of the issuer’s equity. | The provider’s equity-size score. | The concept matches. We cannot compare its original values and eligible stock universe. |
| Equity volatility | Volatility of issuer stock returns. | Provider uses a 180-day window. The authors’ alternate public-data code maps a 21-day input. | The article’s definition does not resolve this window difference. Exact alignment is not established. |
| Firm total debt | Issuer long-term debt plus short-term debt. | The provider’s total-debt score. | The concept matches. Accounting vintages and release dates have not been matched. |
| Bond momentum | Bond return over months 6 to 2 before formation. | Provider sums six-month returns excluding the latest month. | Exact return type and aggregation have not been matched. |
| Industry momentum | Bond momentum after adjusting for its industry. | Momentum of the Fama–French 17-industry portfolio. | Different: industry portfolio momentum is not the bond’s industry-adjusted momentum. |
| Momentum × rating | Bond momentum multiplied by numerical credit rating. | The provider’s momentum-by-rating score. | The interaction matches in name. Its underlying momentum and rating histories have not been matched. |
| Book leverage | (Book equity + debt + minority interest − cash − inventory) / (book equity − preferred stock). | The provider’s quarterly accounting leverage score. | Original accounting components and release dates have not been matched. |
| Market leverage | (Equity market value + debt + minority interest + preferred stock − cash − inventory) / equity market value. | The provider’s market leverage score. | Original debt, minority interest, preferred stock, cash and inventory have not been matched. |
| Turnover volatility | Variation over time in quarterly sales divided by assets. | The provider’s turnover-volatility score. | The concept matches. The precise history and minimum-observation rule have not been matched. |
| Credit spread | Option-adjusted spread (OAS): yield compensation after adjusting for embedded options. | Provider ICE-derived spread score. Return scaling separately uses OSBAP credit spread. | Ranked predictor and raw scaling input are different objects. Original OAS values are unavailable. |
| Operating leverage | Sales minus EBITDA, divided by EBITDA. | The provider’s operating-leverage score. | The concept matches. Exact accounting fields and availability dates have not been matched. |
| Profitability | Nonfinancial: gross profit / assets. Financial: (sales − expenses + depreciation) / (equity − preferred stock). | Provider quarterly revenue minus cost of goods sold, divided by assets. | The provider description does not establish whether it applies the paper’s financial-firm formula. |
| Profitability change | Five-year change in profitability. | The provider’s five-year profitability-change score. | The intended horizon matches. Underlying profitability and publication timing remain unmatched. |
| Credit rating | A numerical credit rating from 1 (AAA) to 22 (default). | Provider rating score and a raw numerical field spanning 1–22. | The scale matches. The exact historical vendor ratings have not been compared. |
| Distance to default | A structural measure of how far the firm is from default. The article cites Shumway (2001). | Provider cites Bharath and Shumway (2008). | The citation differs. Without the raw calculation, we cannot establish whether the formulas match. |
| Bond skewness | Asymmetry of the past 60 monthly bond returns. | Provider uses up to 60 months, starting with at least 12 observations. | Early histories can be shorter. The original return history and missing-data rule have not been matched. |
| Spread momentum | Log spread six months ago minus current log spread. | The provider’s six-month spread-momentum score. | The concept matches. Original spread values and endpoints have not been compared. |
| Spread relative to default risk | Spread divided by estimated default probability from distance to default. | The provider’s spread-to-default-risk score. | The concept matches. Its original spread and default-probability calculations have not been compared. |
| Bond volatility | Standard deviation of the past 24 monthly bond returns. | Provider uses up to 36 months, starting with at least 12 observations. | Different: 36 months instead of 24, with a shorter initial-history rule. |
| Value at Risk (VaR) | Second-lowest credit excess return in 36 months, requiring at least 24 observations. | Provider historical 95% VaR of total returns, starting with at least 12 observations. | Different return type, tail calculation and minimum history. |
| Volatility Index (VIX) beta | Sensitivity to current and lagged VIX levels over 60 months, with equity and bond-factor controls. | Provider documents changes in VIX and its lag, starting with at least 12 observations. | Different: changes rather than levels, and shorter initial histories. |

Sources: [paper](https://doi.org/10.1111/jofi.13233), [provider definitions, Table A.5](https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf).
