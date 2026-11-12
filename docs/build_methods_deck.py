"""Create a standalone, editable HTML methods deck. All chart values are didactic."""
from pathlib import Path
from html import escape

DEST = Path(__file__).resolve().parent
PAPER = 'https://doi.org/10.1111/jofi.13233'
AUTHOR = 'https://sethpruitt.net/'
FF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html'
slides = []


def table(headers, rows, cls=''):
    return '<table class="'+cls+'"><thead><tr>'+''.join('<th>'+v+'</th>' for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+v+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'


def add(title, body, source='KPP (2023), Sections I–II', notes='', kind=''):
    slides.append(dict(title=title, body=body, source=source, notes=notes, kind=kind))


def chart_frame(inner, label, height=400):
    return f'<svg viewBox="0 0 1100 {height}" role="img" aria-label="{escape(label)}">{inner}</svg>'


def rank_chart():
    spreads=[80,100,150,300,900]
    points=[]
    out='<line x1="120" y1="325" x2="1030" y2="325" class="axis"/><line x1="120" y1="50" x2="120" y2="325" class="axis"/>'
    for j,value in enumerate(spreads):
        x=120+(value-80)/820*890; y=310-j*60
        points.append(f'{x},{y}')
        out+=f'<circle cx="{x}" cy="{y}" r="8" class="dot"/><text x="{x}" y="{y-18}" text-anchor="middle">{value}</text>'
    out='<polyline points="'+' '.join(points)+'" class="line"/>'+out
    for value,y in [('-0.50',310),('0',190),('+0.50',70)]:
        out+=f'<text x="95" y="{y+7}" text-anchor="end">{value}</text>'
    out+='<text x="575" y="380" text-anchor="middle">Raw spread (basis points)</text><text x="120" y="28">Monthly score</text>'
    return chart_frame(out,'Illustrative five-bond spread ranking, not observed market data')


def dts_chart():
    out='<line x1="120" y1="320" x2="1000" y2="320" class="axis"/><line x1="120" y1="45" x2="120" y2="320" class="axis"/>'
    out+='<polyline points="120,250 340,250 1000,60" class="line"/><line x1="340" y1="250" x2="340" y2="320" class="guide"/>'
    out+='<text x="120" y="30">Scaling denominator</text><text x="95" y="258" text-anchor="end">0.25</text><text x="340" y="350" text-anchor="middle">0.25</text><text x="1000" y="350" text-anchor="end">DtS</text><text x="650" y="185">max(DtS, 0.25)</text>'
    return chart_frame(out,'Schematic denominator of duration-times-spread scaling')


def beta_chart():
    a=[.7,.8,.9,.75,1.05,1.2,1.0,1.3,1.1]
    b=[1.25,1.15,1.05,1.2,.95,1.0,.8,.9,.75]
    out='<line x1="110" y1="335" x2="1020" y2="335" class="axis"/><line x1="110" y1="45" x2="110" y2="335" class="axis"/>'
    for values,cls in [(a,'line'),(b,'line orange')]:
        pts=' '.join(f'{140+i*100},{330-(v-.5)*270}' for i,v in enumerate(values))
        out+=f'<polyline points="{pts}" class="{cls}"/>'
    for x in range(3):
        out+=f'<text x="{140+x*400}" y="375" text-anchor="middle">t{f" + {x*4}" if x else ""}</text>'
    out+='<text x="110" y="28">Exposure to one factor</text><text x="945" y="140" class="teal">Bond A</text><text x="945" y="285" class="warm">Bond B</text>'
    return chart_frame(out,'Synthetic example: characteristics change monthly exposures with one shared Gamma')


def timing_chart():
    out=''
    for y,width,label in [(60,620,'Estimate through month 36'),(145,680,'Re-estimate through month 37'),(230,740,'Re-estimate through month 38')]:
        out+=f'<rect x="110" y="{y}" width="{width}" height="42" fill="#167d8d"/><rect x="{110+width+10}" y="{y}" width="50" height="42" fill="#cf713f"/><text x="130" y="{y+29}" fill="white">{label}</text>'
    out+='<text x="110" y="335">Training history expands</text><text x="820" y="335" class="warm">Next test month</text>'
    return chart_frame(out,'Expanding estimation timeline with a 36-month initial window',370)


def errors_chart():
    actual=[-1.2,.1,.8,1.7,-.4,.5,-.2,1.0]
    fitted=[-.6,-.2,.5,1.1,.1,.6,.1,.7]
    out='<line x1="110" y1="320" x2="1010" y2="320" class="axis"/><line x1="110" y1="45" x2="110" y2="320" class="axis"/>'
    out+='<line x1="110" y1="210" x2="1010" y2="210" class="guide"/>'
    for i,(a,b) in enumerate(zip(actual,fitted)):
        x=155+i*110; ya=210-a*75; yb=210-b*75
        out+=f'<line x1="{x}" y1="{ya}" x2="{x}" y2="{yb}" stroke="#cf713f" stroke-width="4"/><circle cx="{x}" cy="{ya}" r="8" fill="#162e4b"/><rect x="{x-7}" y="{yb-7}" width="14" height="14" fill="#167d8d"/>'
    out+='<text x="110" y="28">Return, arbitrary units</text><text x="560" y="375" text-anchor="middle">Observation (bond-month)</text>'
    return chart_frame(out,'Synthetic returns and fitted returns with vertical residual segments')


add('Modeling Corporate Bond Returns', '''<p class="authors">Bryan Kelly · Diogo Palhares · Seth Pruitt<br>The Journal of Finance, 2023</p><p class="hero-sub">Data, characteristics, IPCA and model evaluation</p><p class="presenter">Jeffrey Chan<br>AMS 520 · Methods presentation · November 2026</p>''',
    'Methods only. Empirical findings are intentionally deferred.',
    'Introduce the original paper and the scope of this methods-only deck. Results are in the separate replication report.', 'cover')

add('Research questions', '''<div class="numbered"><p><span>01</span>How can a small set of common risks describe thousands of corporate bonds?</p><p><span>02</span>Can bond and issuer characteristics update risk exposures each month?</p><p><span>03</span>How should we assess return fit, pricing errors and investment performance?</p><p><span>04</span>How do systematic bond risks relate to equity risks?</p></div>''',
    'KPP, Introduction and Sections I, IV', 'Characteristics update time-varying betas while the model jointly estimates latent factors. The objective goes beyond predicting the sign of returns.')

add('Data sources and the observation unit', table(['Input','Paper design','Role'],[
    ['Corporate bonds','ICE BofA H0A0 high yield and C0A0 investment grade constituents','Returns, spread duration, OAS and bond attributes'],
    ['Issuer equity and accounts','Stock-market and financial-statement information','Issuer valuation, leverage, profitability and equity risk'],
    ['Market series','Equity factors, bond factors, VIX and interest-rate information','Benchmarks and return-based characteristics'],
    ['One observation','One bond in one calendar month','Lagged characteristics paired with the next return']
    ])+'<p class="callout">TRACE / OSBAP provides an alternative-data replication route. Its sample and analytics differ from the original ICE panel.</p><p class="caption">Table IV calendar: January 1999–December 2020. Our local issuer inputs come from CRSP and Compustat via WRDS.</p>',
    'KPP, Section II and Appendix A. Authors’ JF2_pubdata.m',
    'H0A0 and C0A0 are bond constituent universes, not two index-return series used as PCA inputs. Distinguish the original ICE sample from the public-data route.')

add('Monthly return construction', '''<div class="equation">Credit excess return = bond total return − Treasury hedge return</div><div class="columns"><div><h3>Total return</h3><p>Price change plus cash distributions, with consistent dirty prices and coupon timing.</p><h3>Interest-rate hedge</h3><p>ICE uses a Treasury portfolio designed to offset the bond’s response to the risk-free curve.</p></div><div><h3>What needs care</h3><p>Coupon accrual, call features and curve exposure affect the measured return.</p><p>A Treasury yield change is an input to an approximation. It is not an observed holding-period return.</p></div></div>''',
    'KPP, Section II.A', 'Distinguish total return, excess over the Treasury bill, and credit excess over a Treasury hedge. They are different outcomes.')

add('Duration-times-spread scaling', '''<div class="equation">r<sub>i,t+1</sub> = r̃<sub>i,t+1</sub> / max(DtS<sub>i,t</sub>, 0.25)</div><div class="columns chart-columns"><div>'''+dts_chart()+'''<p class="caption">Schematic transformation, not a market-data plot</p></div><div><h3>Purpose</h3><p>Reduce the influence of bonds with very high ex ante risk in a squared-error objective.</p><h3>Timing</h3><p>Use duration and spread available at formation month t.</p><p class="small">The article and public MATLAB code use different documented DtS conventions. The appendix distinguishes them.</p></div></div>''',
    'KPP, Eq. (10). Authors’ JF2_pubdata.m and JF2_scaling_choices.m', 'Compute duration-times-spread from raw formation-date analytics before ranking. The public MATLAB preprocessing includes an additional normalization.')

add('Bond characteristics', table(['Characteristic','Economic measurement'],[
    ['Bond age','Years since issuance'],['Coupon','Contractual coupon rate'],['Face value','Outstanding issue amount'],
    ['Duration','Spread sensitivity from the vendor’s pricing model'],['Spread','Option-adjusted spread (OAS)'],
    ['Rating','Numerical credit quality, 1–22'],['Spread-to-D2D','OAS / [1 − Φ(distance-to-default)]']
    ])+'<p class="callout">Seven of the 29 characteristics. All enter as formation-date information.</p>',
    'KPP, Appendix A and Table AI', 'Spread duration and modified duration differ. Broad investment-grade and high-yield categories do not substitute for the numerical 1–22 rating scale.')

add('Issuer characteristics', table(['Characteristic','Definition or input'],[
    ['Book-to-price','Shareholders’ equity plus preferred stock / equity market cap'],
    ['Debt-to-EBITDA','Total debt / EBITDA'],['Earnings-to-price','Issuer earnings relative to market equity'],
    ['Equity market cap / firm total debt','Issuer size and debt outstanding'],
    ['Book leverage','Equity + debt + minority interest − cash − inventories, over equity − preferred'],
    ['Market leverage','Market equity + debt + minority interest + preferred − cash − inventories, over market equity'],
    ['Operating leverage','(Sales − EBITDA) / EBITDA'],
    ['Profitability / profitability change','Gross profitability with a separate financial-firm definition / five-year change'],
    ['Distance-to-default','Default-distance measure referenced to Shumway (2001)']
    ],'compact')+'<p class="caption">Eleven characteristics, counting each item separated by “/” individually. See Appendix A for accounting conventions.</p>',
    'KPP, Appendix A. Authors’ JF2_pubdata.m characteristic map',
    'The characteristic groups contain 7, 11 and 11 variables, totaling 29. Use financial-statement availability dates rather than fiscal year ends.')

add('Momentum and risk characteristics', table(['Characteristic','Window or construction'],[
    ['Equity momentum / bond momentum','6–2 return momentum'],
    ['Industry momentum','Industry-adjusted bond momentum'],['Momentum × rating','Bond momentum interacted with numerical rating'],
    ['Spread momentum','Log spread six months ago minus current log spread'],
    ['Equity volatility','Issuer equity-return volatility'],['Turnover volatility','Quarterly standard deviation of sales / assets'],
    ['Bond skewness','Trailing 60 months of bond returns'],['Bond volatility','Trailing 24 months of bond returns'],
    ['Value-at-risk','Second-lowest credit excess return in 36 months, minimum 24 observations'],
    ['VIX beta','Current + lagged VIX slopes in a 60-month factor regression']
    ],'compact')+'<p class="caption">Eleven characteristics. VIX regression controls include Mkt−RF, SMB, HML, DEF and TERM.</p>',
    'KPP, Appendix A and Table AI',
    'Momentum skips the most recent month. VIX beta is a regression exposure, not the VIX observation itself. Check return windows and provider definitions.')

add('Monthly characteristic scores', '''<div class="columns chart-columns"><div>'''+rank_chart()+'''<p class="caption">Illustrative values for five bonds, with no ties</p></div><div><h3>Common scale</h3><p>Rank each characteristic across bonds within the same month.</p><p>Map ranks to roughly −0.5 through +0.5. Keep a separate constant equal to one.</p><h3>Why rank?</h3><p>Compare unlike units and limit the effect of extreme raw measurements.</p><p class="small">Tie handling follows the chosen article or author-code profile.</p></div></div>''',
    'KPP, Section II.B. Authors’ JF2_pubdata.m', 'Rank each characteristic within a month. The plot is synthetic. Compute raw duration-times-spread before transforming characteristics.')

add('PCA, IPCA and observable-factor models', table(['Model','Factors','Bond exposures','Information used'],[
    ['Basic PCA','Latent','One free loading vector per bond','Return covariance'],
    ['IPCA','Latent','β<sub>i,t</sub> = Γ′z<sub>i,t</sub>','Returns and current characteristics'],
    ['Observable-factor regression','Specified market or portfolio returns','Rolling time-series estimates','Returns and chosen factor series']
    ])+'<p class="callout">IPCA shares one characteristic-to-beta mapping across bonds. Monthly characteristics make exposures change over time.</p>',
    'KPP, Section I.A–B', 'PCA is a conceptual comparison here, not a completed empirical benchmark. Latent factors need not have predefined economic names.')

add('The IPCA equation and dimensions', '''<div class="equation large">r<sub>i,t+1</sub> = z′<sub>i,t</sub> Γ f<sub>t+1</sub> + ε<sub>i,t+1</sub></div>'''+table(['Object','Dimension','Meaning'],[
    ['z<sub>i,t</sub>','30 × 1','29 ranked characteristics and a constant'],
    ['Γ','30 × 5','Shared map from characteristics to five risk exposures'],
    ['β<sub>i,t</sub> = Γ′z<sub>i,t</sub>','5 × 1','Current factor exposures for bond i'],
    ['f<sub>t+1</sub>','5 × 1','Common latent factor returns in the next month'],
    ['r<sub>i,t+1</sub>','Scalar','Scaled credit excess return']
    ])+'<p class="caption">Baseline restriction: conditional alpha equals zero.</p>',
    'KPP, Eq. (1)', 'A constant instrument permits common factor exposure. It does not automatically add an unrestricted pricing-error intercept.')

add('How characteristics change beta', '''<div class="columns chart-columns"><div>'''+beta_chart()+'''<p class="caption">Synthetic exposure paths for explanation only</p></div><div><div class="equation small-eq">β<sub>i,t</sub> = Γ′z<sub>i,t</sub></div><p>One shared Γ converts each bond’s characteristics into its exposures.</p><p>As a bond ages, its spread changes or issuer leverage moves, its beta can change.</p><p>Two bonds share the same factor realization but receive different fitted returns.</p></div></div>''',
    'KPP, Section I.A', 'Gamma is shared across bonds. Monthly characteristics transform that shared mapping into different bond betas. The plot is synthetic.')

add('Alternating least squares', '''<div class="equation">min<sub>Γ,{f}</sub> ∑<sub>i,t</sub> (r<sub>i,t+1</sub> − z′<sub>i,t</sub>Γf<sub>t+1</sub>)²</div><div class="steps"><div><b>1</b><h3>Initialize</h3><p>Start from a low-rank representation of characteristic-managed returns.</p></div><div><b>2</b><h3>Update factors</h3><p>Hold Γ fixed. Regress each month’s returns on current betas.</p></div><div><b>3</b><h3>Update Γ</h3><p>Hold factors fixed. Pool observations to estimate the shared mapping.</p></div><div><b>4</b><h3>Normalize and repeat</h3><p>Fix factor rotation and signs. Continue until parameters converge.</p></div></div><p class="caption">Sufficient statistics Z′Z and Z′r avoid repeatedly loading all trade-level observations.</p>''',
    'KPP, Eqs. (2)–(4). Authors’ num_IPCA_estimate_ALS.m', 'ALS alternates least-squares updates. Normalize Gamma to be orthonormal and rotate factors to a diagonal second moment with positive means.')

add('Out-of-sample estimation', '<div style="height:340px">'+timing_chart().replace('<svg ', '<svg style="height:330px" ')+'''</div><div class="columns"><div><h3>Initial window</h3><p>Use 36 sample months before the first test month.</p></div><div><h3>Monthly update</h3><p>Estimate Γ from past data, form current betas and evaluate the next month.</p></div></div><p class="caption">The first full-calendar Table IV test month is January 2002 under its January 1999 start convention.</p>''',
    'KPP, Table IV. Authors’ Table_4.m', 'The timeline is illustrative. Use the months available in the chosen sample; do not interpolate earlier corporate-bond observations.')

add('Four statistical performance measures', table(['Metric','Definition','Question'],[
    ['Total R²','1 − ∑<sub>i,t</sub> e²<sub>i,t</sub> / ∑<sub>i,t</sub> r²<sub>i,t</sub>','How much panel return variation does the model explain?'],
    ['Time-series R²','Observation-weighted average of asset-level R²<sub>i</sub>','How well does it fit each asset across time?'],
    ['Cross-section R²','Article: equal average of monthly R²<sub>t</sub>','How well does it fit bonds within a month?'],
    ['Relative pricing error','∑<sub>i</sub> α²<sub>i</sub> / ∑<sub>i</sub> r̄²<sub>i</sub>','How large are average residuals relative to average returns?']
    ])+'<p class="callout">e = r − fitted return. α is the time-average residual. Higher R² and lower pricing error indicate a better fit.</p><p class="caption">R² uses squared raw returns as its denominator, without demeaning. Author-code weights differ for CS R² and pricing error.</p>',
    'KPP, Eqs. (6)–(9). Authors’ r2_ts.m, r2_cs.m and alphanorm.m', 'Explain all four aggregation metrics. Relative pricing error may exceed 100%, and R-squared can be negative. These are not default demeaned regression metrics.')

add('Return variation and average pricing errors', '''<div class="columns chart-columns"><div>'''+errors_chart()+'''<p class="caption">Navy circles: returns. Teal squares: fits. Orange lines: residuals.</p></div><div><h3>R² uses squared residuals</h3><p>Large errors in either direction reduce explained variation.</p><h3>Pricing error averages first</h3><p>Positive and negative residuals can cancel over time for a bond.</p><p>A small average error can coexist with noisy month-to-month fits.</p><p class="small">All plotted values are synthetic teaching examples.</p></div></div>''',
    'KPP, Eqs. (6)–(9)', 'The residual plot is illustrative. Pricing errors average residuals within each asset, which differs from pooled return fit.')

add('Realized factor fit and a return forecast', table(['','Realized factor fit','Ex ante expected return'],[
    ['Expression','β̂′<sub>i,t</sub> f̂<sub>t+1</sub>','β̂′<sub>i,t</sub> λ̂<sub>t</sub>'],
    ['What is known at t?','Characteristics and estimated Γ','Characteristics, estimated Γ and past factor history'],
    ['Factor component','Use test-month realized returns to recover f̂','Use historical factor means λ̂'],
    ['Purpose','Measure common risk and return comovement','Form a tradable forecast or sorting signal']
    ])+'<p class="callout">The paper’s main Total R² measures realized factor fit. A forecast R² answers a different question.</p>',
    'KPP, Section I.C, footnotes 10 and 12', 'Out-of-sample Gamma and betas use past estimation data. Test-month factors fitted to realized returns do not constitute a return forecast.')

add('Observable-factor comparison models', table(['Model','Factor series','Estimation'],[
    ['MKT','Own-sample equal-weight scaled bond return','Rolling bond-level regression'],
    ['BBW','Value-weight bond market, downside risk, credit risk, liquidity risk','Four observed bond factors'],
    ['FF5','Mkt−RF, SMB, HML, RMW, CMA','Five observed equity factors'],
    ['IPCA','Five latent factors estimated jointly with Γ','Characteristics generate monthly betas']
    ])+'<p class="callout">All comparisons need consistent targets, test observations and evaluation dates.</p><p class="caption">FF3 + momentum is an additional exploratory benchmark. It does not replace the paper’s FF5 comparison.</p>',
    'KPP, Section I.B. Authors’ JF2_obs_factor.m. Kenneth French Data Library', 'Original-vintage BBW factors and corrected OSBAP factors are distinct inputs. Treat the latter as a separately labeled robustness exercise.')

add('Rolling benchmark estimation', '''<div class="equation">r<sub>i,s</sub> = a<sub>i</sub> + b′<sub>i</sub>g<sub>s</sub> + u<sub>i,s</sub></div>'''+table(['Stage','Public author-code convention'],[
    ['Training window','Trailing 36 retained sample positions'],['Minimum history','More than 24 complete observations per asset'],
    ['Intercept','Estimate it in training, then use only factor slopes for model fits'],
    ['Realized fit','b̂′<sub>i,t</sub>g<sub>t+1</sub>'],['Forecast','b̂′<sub>i,t</sub> times the expanding historical factor mean'],
    ['Comparison window','Common factor dates and common test assets. Table V uses July 2004–December 2019.']
    ]), 'KPP, Section I.B and Table V. Authors’ Table_4.m and Table_5.m',
    'Use common dates and assets for model comparisons. Public author code requires more than 24 complete rolling observations.')

add('Test assets for model comparison', table(['Test assets','Construction','What the aggregation changes'],[
    ['Individual bonds','One return per eligible bond-month','Preserves individual-bond noise and heterogeneity'],
    ['30 managed portfolios','x<sub>t+1</sub> = Z′<sub>t</sub>r<sub>t+1</sub> / N<sub>t+1</sub>','Uses characteristic weights and the constant'],
    ['25 size/maturity portfolios','Independent size and maturity quintiles, face-value weights','Tests conventional bond sorts'],
    ['Industry portfolios','FF30 classification with coverage screens. Article retains 28 industries.','Tests sector-level returns']
    ])+'<p class="caption">Aggregate IPCA bond fits with the same portfolio weights. Observable-factor models also require portfolio-level comparisons.</p>',
    'KPP, Sections I.A and II.A. Authors’ Table_5.m and JF2_comparative_create_portfolio.m',
    'Thirty characteristic-managed portfolios are not thirty latent factors. The size–maturity grid has 5 × 5 portfolios. Industry coverage rules differ between article and code.')

add('Investment performance measures', table(['Strategy or metric','Construction','Evaluation'],[
    ['Quintile spread','Long highest predicted-return quintile, short lowest quintile','Monthly realized long-short excess returns'],
    ['Factor tangency portfolio','Factor weights proportional to Σ̂<sup>−1</sup>μ̂ from past history','Realize next-month factor portfolio return'],
    ['Annualized Sharpe ratio','√12 × mean(monthly excess return) / standard deviation','Gross and after transaction costs'],
    ['Turnover and trading cost','Changes in implementable bond weights and cost assumptions','Net returns and net Sharpe ratios']
    ])+'<p class="callout">Statistical fit and investment value measure different aspects of a model.</p>',
    'KPP, Section I.C and Tables VII–VIII. Authors’ tanptfnext.m and JF2_turnover_calcs.m',
    'Sharpe-ratio evaluation requires ex ante portfolio weights. Trading costs require turnover and hedge accounting, not an arbitrary monthly deduction.')

add('Additional tests and comparisons', table(['Exercise','Methodological question'],[
    ['K = 1 through 5','How many factors are needed?'],['In-sample and expanding out-of-sample estimates','Does model fit generalize?'],
    ['Re-estimated cross-section R²','How does refitting risk prices change the observable-factor comparison?'],
    ['Conditional alpha and wild bootstrap','Do characteristics price returns beyond their role in factor betas?'],
    ['Unscaled and volatility-scaled returns','How sensitive is the model to risk scaling?'],
    ['Characteristic-factor and equity-factor alternatives','Can observable portfolios approximate the latent factor space?'],
    ['Bond–equity integration regressions','How do systematic and residual components relate across markets?']
    ]), 'KPP, Tables III–XI, Appendices B–C and Internet Appendix',
    'The article includes additional exercises that are not all implemented here. A working K=5 solver does not reproduce the whole paper.')

add('Article and public-code conventions', table(['Rule','Article profile','Public MATLAB profile'],[
    ['Spread screen','50–2,000 basis points','20–2,000 basis points'],
    ['DtS convention','Duration × spread, literal Eq. (10)','Duration × decimal spread × 4.25'],
    ['CS R² / pricing-error weights','Equal months / unweighted assets','Observation weights with minN / minT screens'],
    ['Characteristic signs','Economic definitions','Negated leverage and turnover variables'],
    ['Sample start','Table IV: Jan 1999. Section II.A says Dec 1999.','Preprocessor starts Jan 1999'],
    ['Core model','Five latent factors, zero alpha','Same core model']
    ])+'<p class="caption">The repository keeps these profiles explicit. Neither a metadata flag nor a renamed proxy establishes an exact ICE replication.</p>',
    'KPP, Eqs. (8)–(10) and Table IV. Authors’ JF2_pubdata.m, r2_cs.m and alphanorm.m',
    'The public author package supports alternate data. Separate methodology replication from matching the original ICE values.')

add('Replication plan', table(['Workstream','Current implementation scope','Remaining work'],[
    ['Data and features','TRACE ETL, OSBAP returns and local issuer links','Complete and verify all 29 inputs for a declared data route'],
    ['IPCA and metrics','K=5 ALS and four metrics, individual / managed assets','Run verified real inputs and audit every sample screen'],
    ['MKT / BBW / FF5','Individual-bond comparison code','Supply verified factors and run common-sample comparisons'],
    ['Full paper exhibits','Method specifications documented','Other test portfolios, K sweep, bootstrap, net investment and integration exercises']
    ])+'<p class="callout">Empirical findings will follow after the data definitions and comparison sample are verified.</p>',
    'Repository audit, November 5, 2026. See replication_audit.md for evidence and limitations.',
    'Passing software tests does not establish empirical replication. Feature definitions, vendor inputs and coverage remain material limitations.')

add('References and reading map', '''<ol class="references"><li><a href="'''+PAPER+'''">Kelly, Palhares and Pruitt (2023), Modeling Corporate Bond Returns</a><br>Sections I–II: model, data and metrics. Appendix A: characteristics. Tables IV–VIII: evaluation design.</li><li><a href="'''+AUTHOR+'''">Authors’ research page and replication package</a><br>JF2_pubdata.m, num_IPCA_estimate_ALS.m, Table_4.m, Table_5.m and metric helpers.</li><li><a href="'''+FF+'''">Kenneth French Data Library: five equity factors</a><br>Factor definitions and official data provenance.</li><li><a href="https://openbondassetpricing.com/">Open Source Bond Asset Pricing</a><br>Alternative TRACE panels and feature resources. Verify the exact downloaded release.</li></ol><p class="small">Charts in this deck illustrate mechanisms with synthetic values. No chart reports empirical findings.</p>''',
    'DOI: 10.1111/jofi.13233. Repository: github.com/JeffreyChan0913/IPCA',
    'Press N to show English speaker notes. The standalone HTML opens offline without installation.')

CSS = '''
:root{--navy:#162e4b;--teal:#167d8d;--warm:#cf713f;--paper:#faf9f5;--muted:#526474;--line:#d9e0e2}
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#e6e8e9;color:var(--navy);font-family:Arial,Helvetica,sans-serif}body{overflow:hidden}
#stage{position:absolute;width:1600px;height:900px;transform-origin:top left}.slide{display:none;position:relative;width:1600px;height:900px;padding:66px 88px 72px;background:var(--paper);overflow:hidden}.slide.active{display:block}
h1{font-family:Georgia,'Times New Roman',serif;font-weight:400;font-size:58px;line-height:1.13;letter-spacing:-1.4px;margin:0 0 34px;max-width:1400px}h3{font-size:29px;line-height:1.2;margin:20px 0 12px}p{font-size:28px;line-height:1.44;margin:0 0 20px}a{color:var(--teal)}
.cover{background:var(--navy);color:var(--paper);padding-top:100px}.cover h1{font-size:89px;max-width:1150px;margin-bottom:38px}.authors{font-size:29px;line-height:1.5;color:#c8d9de}.hero-sub{font-size:36px;margin-top:55px;max-width:1000px;color:#b4dde2}.presenter{font-size:24px;margin-top:74px;line-height:1.6;color:#c8d9de}
.columns{display:grid;grid-template-columns:1fr 1fr;gap:60px}.chart-columns{grid-template-columns:1.45fr 1fr;gap:38px;align-items:center}.chart-columns p{font-size:27px}.chart-columns h3{margin-top:10px}.equation{font-family:Georgia,'Times New Roman',serif;font-size:39px;line-height:1.5;text-align:center;padding:20px 10px;margin:8px 0 26px;color:var(--teal)}.equation.large{font-size:51px}.small-eq{font-size:34px}.equation sub,.equation sup{font-size:.6em}
table{width:100%;border-collapse:collapse;font-size:25px;line-height:1.3;margin:12px 0 24px;text-align:left}th{font-size:23px;font-weight:700;color:var(--teal);padding:14px 18px;border-bottom:2px solid var(--navy)}td{padding:15px 18px;vertical-align:top;border-bottom:1px solid var(--line)}td:first-child{font-weight:600;color:var(--navy)}th:first-child,td:first-child{padding-left:0}th:last-child,td:last-child{padding-right:0}table.compact{font-size:23px;line-height:1.25}table.compact td{padding-top:12px;padding-bottom:12px}table.compact th{padding-top:8px;padding-bottom:10px}
.callout{border-left:5px solid var(--teal);padding:9px 0 9px 22px;font-size:28px;margin-top:24px;line-height:1.4}.small,.caption{font-size:20px!important;line-height:1.45!important;color:var(--muted);margin:14px 0}.numbered p{font-size:33px;display:flex;align-items:flex-start;gap:28px;margin:40px 0}.numbered span{color:var(--teal);font-size:34px;font-family:Georgia,serif;min-width:54px}.steps{display:grid;grid-template-columns:1fr 1fr;gap:25px 70px}.steps>div{position:relative;padding-left:57px}.steps b{position:absolute;left:0;top:18px;color:var(--teal);font-size:37px}.steps p{font-size:27px}.steps h3{font-size:28px}.references{padding-left:29px;font-size:27px;line-height:1.4}.references li{padding-left:6px;margin-bottom:26px}
svg{width:100%;overflow:visible;font-family:Arial,Helvetica,sans-serif;font-size:25px}svg .axis{stroke:var(--navy);stroke-width:2}svg .guide{stroke:#aebbc1;stroke-width:1.5;stroke-dasharray:6 6}svg .line{stroke:var(--teal);stroke-width:4;fill:none}svg .orange{stroke:var(--warm)}svg .dot{fill:var(--teal)}svg text{fill:var(--navy)}svg text[fill="white"]{fill:white}svg .teal{fill:var(--teal)}svg .warm{fill:var(--warm)}
footer{position:absolute;bottom:27px;left:88px;right:88px;display:flex;justify-content:space-between;align-items:end;gap:32px;font-size:17px;line-height:1.35;color:var(--muted);border-top:1px solid var(--line);padding-top:10px}footer span:first-child{max-width:1230px}.cover footer{color:#c8d9de;border-color:#476076}
nav{position:fixed;bottom:10px;right:15px;z-index:5;display:flex;gap:7px;opacity:.15;transition:opacity .2s}nav:hover,nav:focus-within{opacity:1}button{background:white;border:1px solid #c6cfd4;padding:9px 14px;color:var(--navy);font-size:14px;cursor:pointer}#notes{position:fixed;bottom:55px;left:3%;right:3%;background:#162e4bf5;color:white;z-index:8;padding:25px 35px;font-size:23px;line-height:1.6;display:none;box-shadow:0 3px 30px #0003}#notes.visible{display:block}
body.overview{overflow:auto}body.overview #stage{position:relative;transform:none!important;width:auto;height:auto;margin:25px;display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:24px}body.overview .slide{display:block;width:1600px;height:900px;zoom:.29;cursor:pointer}body.overview nav{opacity:1}
@media print{@page{size:1600px 900px;margin:0}html,body{height:auto;background:white;overflow:visible}#stage{position:static;transform:none!important;width:1600px;height:auto}section.slide{display:block!important;break-after:page;page-break-after:always}section.slide:last-child{break-after:auto}nav,#notes{display:none!important}a{color:inherit;text-decoration:none}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
'''

sections=[]
for i,s in enumerate(slides,1):
    sections.append(f'<section class="slide {s["kind"]} {"active" if i==1 else ""}" data-notes="{escape(s["notes"],quote=True)}" aria-label="Slide {i}: {escape(s["title"])}"><h1>{s["title"]}</h1><div class="content">{s["body"]}</div><footer><span>{s["source"]}</span><span>{i:02d} / {len(slides):02d}</span></footer></section>')

JS='''
const slides=[...document.querySelectorAll('.slide')];let current=0;
function scale(){if(document.body.classList.contains('overview'))return;const s=Math.min(innerWidth/1600,innerHeight/900);const e=document.querySelector('#stage');e.style.transform=`translate(${(innerWidth-1600*s)/2}px,${(innerHeight-900*s)/2}px) scale(${s})`}
function show(n){current=Math.max(0,Math.min(slides.length-1,n));slides.forEach((s,i)=>s.classList.toggle('active',i===current));document.querySelector('#notes').textContent=slides[current].dataset.notes;history.replaceState(null,'','#'+(current+1));document.title=`${current+1}/${slides.length} · Corporate Bond IPCA`;scale()}
function overview(){document.body.classList.toggle('overview');scale()}
document.querySelector('#next').onclick=()=>show(current+1);document.querySelector('#prev').onclick=()=>show(current-1);document.querySelector('#overview').onclick=overview;document.querySelector('#print').onclick=()=>window.print();document.querySelector('#noteBtn').onclick=()=>document.querySelector('#notes').classList.toggle('visible');
slides.forEach((s,i)=>s.onclick=()=>{if(document.body.classList.contains('overview')){overview();show(i)}});
document.addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key)){e.preventDefault();show(current+1)}if(['ArrowLeft','PageUp'].includes(e.key)){e.preventDefault();show(current-1)}if(e.key==='Home')show(0);if(e.key==='End')show(slides.length-1);if(e.key.toLowerCase()==='o')overview();if(e.key.toLowerCase()==='n')document.querySelector('#notes').classList.toggle('visible');if(e.key.toLowerCase()==='f'&&!document.fullscreenElement)document.documentElement.requestFullscreen?.()});window.addEventListener('resize',scale);show((Number(location.hash.slice(1))||1)-1);
'''
html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="Methods-only presentation on Kelly–Palhares–Pruitt corporate bond IPCA, with tables, schematic plots and English speaker notes."><title>Corporate Bond IPCA · Methods</title><style>'+CSS+'</style></head><body><main id="stage">'+''.join(sections)+'</main><nav aria-label="Presentation controls"><button id="prev" aria-label="Previous slide">←</button><button id="next" aria-label="Next slide">→</button><button id="overview">Overview (O)</button><button id="noteBtn">Notes (N)</button><button id="print">Print / PDF</button></nav><aside id="notes" aria-live="polite"></aside><script>'+JS+'</script></body></html>'
DEST.mkdir(exist_ok=True,parents=True)
(DEST/'methods_deck.html').write_text(html)
print(f'{len(slides)} slides saved to {DEST / "methods_deck.html"}')
