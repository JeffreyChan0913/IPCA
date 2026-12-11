"""Plain-language data explanations and the factor-count sensitivity experiment."""
from pathlib import Path
import json
from report_charts import feature_list,sweep_plot,gamma_histogram,gamma_heatmap


def extend_report(slides,features,table,text,bullet,block,equation):
    directory=Path(__file__).resolve().parent
    sweep=json.loads((directory/'factor_sweep_summary.json').read_text())
    coeff=json.loads((directory/'coefficient_summary.json').read_text())
    def page(title,body,source='',notes='',kind=''):
        return dict(title=title,body=body,source=source,notes=notes,kind=kind)
    def locate(title):return next(i for i,s in enumerate(slides) if s['title']==title)
    slides[locate('Overview: result and main limitation')]['body']=block('What this project does','We fit Instrumented Principal Component Analysis (IPCA). The 29 prepared feature columns come from the Open Source Bond Asset Pricing (OSBAP) research-data website.')+text('<b>Our code rebuilds none of the 29 features from raw inputs.</b> It reads the supplied scores, calculates the adjusted return, matches the dates and estimates the model.')+text('Individual-bond Total R² is <b>47.84%</b>, compared with <b>50.7%</b> in Kelly, Palhares and Pruitt (2023). R² describes return fit.')+block('Why this is not an identical-data replication','The paper uses Intercontinental Exchange (ICE) Bank of America (BofA) bond data. We combine supplier features with Trade Reporting and Compliance Engine (TRACE) returns. Five feature definitions are known to differ, and other source details remain unchecked.')
    # Keep full row-by-row definitions as reference material, after a visual summary.
    details=[s for s in slides if s['kind']=='features']
    slides[:]=[s for s in slides if s['kind']!='features']
    for s in details:s['title']='Appendix: '+s['title'].lower();s['kind']='appendix features'
    slides[locate('The paper’s data')].update(title='How the paper selects bonds and builds the data',body=table(['Step','What the researchers do'],[
        ['1. Start with two bond lists','C0A0 is the ICE BofA investment-grade corporate-bond list. H0A0 is its high-yield list. Combine bonds belonging to these lists over the sample period.'],
        ['2. Filter the bond-month rows','Keep spread between 50 and 2,000 basis points, duration of at least 0.25 years, and months with all 29 characteristics available.'],
        ['3. Obtain bond measurements','ICE provides total returns, Treasury-hedge returns, option-adjusted spreads and spread durations. Returns measure bond performance; spread and duration measure bond risk.'],
        ['4. Calculate the remaining features','Use issuer stock prices and accounts for ratios. Use past bond / stock returns for momentum, volatility and other historical measures.']
    ])+text('Final sample: <b>14,600 bonds / 555,894 bond-month rows</b>. Table IV uses January 1999–December 2020. Section II.A instead states a December 1999 start.'),notes='The starting universe is the union of the two index constituent lists over time, not all corporate bonds and not a frozen list of today’s constituents. The screens remove some bond-months. One basis point is 0.01 percentage points.')
    old=slides[locate('Our data and processing')]
    old.update(title='The data we download and what we do to them',body=table(['Input','What it contains or what happens'],[
        ['1. Read the OSBAP feature file','Use OSBAP_ML_Panel_Oct_2024.pkl from the Open Source Bond Asset Pricing website. Its 29 selected feature columns are already calculated and ranked.'],
        ['2. Read returns and risk inputs','A separate OSBAP monthly file contains corporate total returns, matched Treasury returns, duration and credit spread. We use these to calculate the model’s return input.'],
        ['3. Use the scores already in that file','OSBAP has already filled missing entries and ranked each feature. We convert the released scores to the paper’s numerical range. The next slides show why and how.'],
        ['4. Align the bond and month','For the same bond, pair August 2005 features with September 2005 return, for example. Repeat this next-month pairing for every bond. Apply the date and risk checks.']
    ])+text('The main result uses these published files. A separate local cleaning branch uses Wharton Research Data Services (WRDS) TRACE exports for diagnostic comparisons.'),notes='The provider is Open Source Bond Asset Pricing. Feature filling and ranking happen before we download the dataset. The monthly-return file supplies raw duration and spread separately from the ranked feature scores.')
    scores=page('Feature scores: why divide by two?',text('A feature score gives a bond’s relative position for that feature within the month.')+text('Kelly ranks each characteristic into <b>[−0.5, +0.5]</b>. OSBAP releases its ranked scores in <b>[−1, +1]</b>. We divide the OSBAP scores by two to use the paper’s numerical range.')+table(['Illustrative bond','A','B','C','D','E'],[
        ['Score already in the OSBAP file','−1','−0.5','0','+0.5','+1'],
        ['Score used in our model','−0.5','−0.25','0','+0.25','+0.5']
    ])+block('Example','An OSBAP feature score of 0.8 becomes 0.4. The bond keeps the same relative position.')+text('We halve the <b>ranked feature score</b>, not the bond price, coupon or return. Kelly does not require raw measurements to be divided by two.')+text('This matches the score range. OSBAP’s ranking population and missing-value filling still differ from the original paper.'),'Kelly §II.B; OSBAP methods §2.1; ml_osbap.py',notes='The score is a relative position, not the raw measurement. Kelly constructs scores in the target interval. Dividing by two is our conversion because OSBAP starts with an interval twice as wide. It does not reconstruct the original features.')
    scaling=page('Returns: why divide by a risk measure?',text('<b>The paper scales returns, and our project follows that idea.</b> This reduces the influence of highly volatile bonds on the least-squares fit.')+equation('Paper: r = ICE credit excess return / max(duration × spread, 0.25)',r'r^{\mathrm{paper}}_{i,t+1}=\frac{\widetilde r^{\mathrm{ICE}}_{i,t+1}}{\max(D^{\mathrm{ICE}}_{i,t}s^{\mathrm{ICE}}_{i,t},\,0.25)}')+equation('Our project: r = OSBAP credit excess return / max(4.25 × duration × spread, 0.25)',r'r^{\mathrm{ours}}_{i,t+1}=\frac{\widetilde r^{\mathrm{OSBAP}}_{i,t+1}}{\max(4.25\,D^{\mathrm{OSBAP}}_{i,t}s^{\mathrm{OSBAP}}_{i,t},\,0.25)}')+text('D denotes duration and s denotes spread, both measured in the previous month. The numerator is credit excess return: bond total return minus a Treasury hedge return.')+text('ICE supplies spread duration and option-adjusted spread. We use OSBAP modified duration and credit spread. The 4.25 multiplier comes from the authors’ public code. Our duration is in years and spread is decimal: 1% = 0.01.')+text('<b>Return divided by risk is separate from feature score divided by two.</b>'),'Kelly Eq. (10); original author preprocessing; actual project formula',notes='The 0.25 floor prevents a tiny risk estimate from producing an extreme adjusted return. We follow the risk-scaling approach but substitute different analytics and hedge-return sources. A 1% credit return divided by 1.70 gives a 0.59% model input, while its unscaled return remains 1%.')
    where=locate('Paper data versus our data');slides[where:where]=[scores,scaling]
    compare=slides[locate('Paper data versus our data')]
    compare.update(title='Paper setup versus our implementation',body=table(['Part of the analysis','Kelly paper','Our implementation'],[
        ['Feature inputs','Obtain/build 29 characteristics; rank into [−0.5, +0.5].','Use 29 precomputed OSBAP scores; divide all by two.'],
        ['Missing feature values','Keep months with all 29 characteristics available.','OSBAP already filled missing values before ranking.'],
        ['Credit excess return','ICE total return minus its Treasury hedge return.','OSBAP TRACE total return minus matched Treasury return.'],
        ['Return-risk inputs','ICE spread duration and option-adjusted spread.','OSBAP modified duration and credit spread; public-code 4.25 multiplier.'],
        ['Spread screen','50–2,000 basis points.','20–2,000 basis points, following public author code.'],
        ['Analysis panel','Jan 1999–Dec 2020; 555,894 rows.','Sep 2002–Dec 2020; 690,341 rows.']
    ])+text('<b>Shared main setup:</b> five latent factors, 36 initial training months, and expanding training.'),source='Kelly §II / Table IV; actual ml_osbap implementation',notes='This page compares the paper’s design with the actual public-data adaptation. The feature inputs, missing-value treatment, return sources, analytics and sample differ. We follow the main five-factor model and expanding estimation convention. Table IV supplies the January 1999 calendar convention; the article’s separate date wording is noted earlier.')
    overview=page('OSBAP features used in our implementation',text('We use OSBAP-provided characteristics, adjust their score range, prepare risk-adjusted returns following the paper’s approach, and estimate IPCA.')+text('<b>All 29 feature scores are divided by two:</b> [−1, +1] becomes [−0.5, +0.5].')+feature_list(features),'OSBAP October 2024 feature file; FEATURE_MAP in ml_osbap.py',notes='All 29 listed inputs are precomputed OSBAP scores. We rescale the supplied scores rather than reconstruct their underlying raw formulas. The return adjustment is separate from the feature-score conversion. The next slide documents selected definition differences.',kind='heatmap')
    differences=page('Evidence for the five flagged features',table(['Feature','Kelly: Appendix A','OSBAP: Table A.5'],[
        ['Bond age','Years since issuance.','Years divided by tenor: a 5-year-old, 10-year bond gives 5 / 10 = 0.5.'],
        ['Industry momentum','Industry-adjusted 6–2 bond momentum.','Momentum of a Fama–French 17-industry bond portfolio.'],
        ['Bond volatility','Past 24 monthly bond returns.','Up to 36 monthly total returns; minimum 12 observations.'],
        ['Value at Risk (VaR)','Second-lowest credit excess return in 36 months; minimum 24.','Historical 95% VaR of total returns in 36 months; minimum 12.'],
        ['Volatility Index (VIX) beta','Current and lagged VIX in a 60-month regression.','Text explicitly mentions the first difference of VIX; minimum 12, expanding to 60 months.']
    ])+text('<b>This compares written definitions, not measured effect sizes.</b> The exact VIX transformation still needs source-code confirmation.')+text('<span class="small">Evidence: <a href="https://doi.org/10.1111/jofi.13233">Kelly Appendix A, PDF pp. 36–37</a>; <a href="https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf">Dickerson, Nozawa and Robotti, Table A.5, PDF pp. 83–84</a>.</span>'),'Original article and the October 2024 OSBAP methods paper',notes='The OSBAP release page identifies the October 2024 dataset with Factor Investing with Delays by Dickerson, Nozawa and Robotti. We compare that paper’s Table A.5 with Kelly Appendix A, not infer definitions from differences in R-squared. The VIX wording is ambiguous about the lag transformation, and Kelly does not explicitly state a first difference here. These descriptions are evidence for flagging a possible method mismatch, not a complete raw-code audit. No single effect size has been established for all five changes on the main sample.')
    volatility=page('Bond volatility: two years versus up to three',text('<b>Bond return volatility</b> means how much a bond’s monthly returns vary.')+table(['Source','How the feature is described'],[
        ['Kelly paper','Look back over 24 months: two years of bond returns.'],
        ['OSBAP methods','Look back over up to 36 months: three years. The calculation can start with 12 available monthly returns.'],
        ['What our code uses','The main run retains the OSBAP score. A separate local test recomputes 24- and 36-month volatility from TRACE returns.']
    ])+block('What this means','We follow the IPCA model, but use the OSBAP feature calculation. This is one reason we cannot call the experiment an exact reproduction of the paper.')+text('These months describe the history for one feature. They are separate from the model’s training window.'),'Kelly Appendix A, PDF p. 37; OSBAP methods Table A.5, PDF p. 84',notes='This single example explains the input limitation without requiring the audience to understand five separate financial indicators. The difference is documented in the two methods descriptions. A separate matched-sample TRACE test found less than 0.07 percentage points difference in individual-bond Total R-squared between 24 and 36 months; this is not an original ICE reconstruction. The complete five-feature comparison, its source references and the VIX wording caveat remain in the appendix.')
    differences['title']='Appendix: evidence for five feature flags'
    differences['kind']='appendix'
    where=locate('Instrumented Principal Component Analysis');slides[where:where]=[overview,volatility]

    model=slides[locate('Instrumented Principal Component Analysis')]
    model['body']=model['body'].replace('rather than five chosen features or the two ICE index returns','rather than five chosen features')
    model['body']=model['body'].replace('Represent each bond return using five hidden common return components.', 'Represent each bond return with K hidden common return components. The main experiment uses five, so K=5.')
    training=slides[locate('Training and test periods')]
    training.update(title='Train/test design: the expanding window',body=text('<b>We follow the paper’s expanding-window procedure:</b> train on the first 36 months, evaluate the next month, then add that completed month and estimate again.')+table(['Step','Training months in our data','Next month evaluated'],[
        ['1','Sep 2002–Aug 2005 (36 months)','Sep 2005'],
        ['2','Sep 2002–Sep 2005 (37 months)','Oct 2005'],
        ['3','Sep 2002–Oct 2005 (38 months)','Nov 2005'],
        ['Final test','Sep 2002–Nov 2020 (219 months)','Dec 2020']
    ])+block('What expands?','The training start stays at September 2002. Each completed month is added; older months remain in the training sample.')+text('We evaluate one new month at a time and stop after December 2020. This follows the paper’s procedure on our available calendar.'),source='Kelly Table IV and expanding estimation; actual project chronology',notes='The procedure matches the paper’s expanding-window design and 36-month initial training convention. The dates differ because our usable panel starts in September 2002. A fixed-length rolling window would drop older months; our IPCA does not. The later model-evaluation slides explain why realized test-month factors do not constitute advance return forecasts.')
    coef_definition=page('What do the model’s coefficients mean?',table(['Quantity','Meaning','Is it an investment allocation?'],[
        ['Gamma coefficient','One characteristic’s contribution to exposure to one latent factor. There are 30 × 5 = 150 entries at five factors.','No. Entries need not sum to one.'],
        ['Bond beta','A weighted sum of characteristic scores using Gamma. It weights each factor return when fitting that bond’s return.','It is a factor exposure, not an amount of money invested.'],
        ['Managed-portfolio weight','The characteristic score divided by the number of bonds. It mechanically combines bond returns.','It is a separate weighting rule.']
    ])+text('A coefficient’s sign depends on the chosen factor direction. A large absolute Gamma entry is not automatically causal importance or a direct expected-return effect.'),'IPCA equations; final training-window coefficient snapshot',notes='Distinguish the shared coefficients from bond-specific exposures and from the portfolio weights used only for evaluation. The factor normalization fixes a presentation convention, not an economic factor name.')
    duration_coefficient=coeff['gamma'][coeff['instrument_order'].index('duration')][2]
    hist=page('Distribution of the 150 Gamma coefficients',gamma_histogram(coeff)+text('Five-factor model estimated using returns through <b>November 2020</b>. Each histogram entry is a characteristic-to-factor coefficient, including the constant.')+text(f'For example, duration’s coefficient for factor 3 is {duration_coefficient:.2f}. Raising its ranked score by 0.1 changes that exposure by {duration_coefficient*.1:.3f}, holding other scores fixed. The full coefficient matrix is in the appendix.'),'New factor-count experiment; K=5 final training window',notes='This is one shared training window, not a mixture of coefficients from changing factor rotations across time. We retain every coefficient in the public aggregate summary.')
    betas=page('Distribution of bond exposures in December 2020',table(['Factor','5% point','Middle value (median)','95% point'],[
        [str(j+1),*[f'{v:.3f}' for v in (q[0],q[2],q[4])]] for j,q in enumerate(coeff['beta_quantiles'])
    ])+text(f'These are the exposures of <b>{coeff["test_bonds"]:,} bonds</b> in one month. For each factor, 90% of bond exposures lie between the 5% and 95% points.')+text('The coefficients come from training through November 2020; the bond characteristics come from that formation month. Negative exposure means an opposite response to that factor. These values are not portfolio percentages.'),'K=5 final-window Gamma applied to December test observations',notes='Using one month avoids pooling labels from rotating factor models. The table summarizes beta, which differs across bonds even though they share Gamma.')
    where=locate('Train/test design: the expanding window')+1;slides[where:where]=[hist,betas]
    # Keep the four metric explanations before the experiment table.
    rows=[]
    for run in sweep['runs']:
        m=run['metrics']['paper_text'];i=m['individual_bonds'];g=m['managed_portfolios']
        rows.append([str(run['k']),f'{100*i["total_r2"]:.2f}%',f'{100*g["total_r2"]:.2f}%',f'{100*i["supplemental_forecast_r2"]:.3f}%'])
    experiment=page('Experiment: one through ten latent factors',table(['Number of factors','Individual-bond Total R²','Managed-portfolio Total R²','Individual-bond forecast R²'],rows)+text('<b>Everything else is fixed:</b> 29 features plus a constant, 36 initial training months, 609,202 test rows and 184 test months. All ten runs converged.'),'New fixed-sample factor-count experiment; article metric aggregation',kind='numeric',notes='These are latent IPCA factors, not ordinary principal components. The forecast uses historical factor means. The test sample is already used for sensitivity analysis, so it cannot independently select the best factor count.')
    plot=page('How much does adding factors improve fit?',sweep_plot(sweep)+text('Individual-bond Total R² rises from <b>40.98%</b> at one factor to <b>47.84%</b> at five and <b>50.07%</b> at ten. The gain from five to ten is 2.23 percentage points.')+text('Forecast R² stays near zero: −0.073% at five factors and +0.145% at ten. Choosing K needs an untouched validation period. The paper comparison remains at five factors.'),'New factor-count sensitivity; identical test rows and dates',notes='More latent factors increase flexibility in reconstructing returns. The small forecast values remain a different result. Do not present ten factors as reproducing the original five-factor paper configuration.')
    where=locate('Other models used for comparison');slides[where:where]=[experiment,plot]
    appendix=locate('Appendix: sources')
    extra=page('Appendix: all 150 Gamma coefficients',gamma_heatmap(coeff)+text('<span class="small">Training through November 2020. Blue = positive, red = negative; darker = larger absolute coefficient. Factor labels follow the model normalization. These are exposure-map coefficients, not portfolio allocations or causal importance.</span>'),'New K=5 snapshot; coefficient_summary.json',kind='appendix gamma-map')
    full_rows=[]
    for r in sweep['runs']:
        i=r['metrics']['paper_text']['individual_bonds']
        full_rows.append([str(r['k']),*[f'{100*i[n]:.2f}%' for n in ['total_r2','time_series_r2','cross_section_r2','relative_pricing_error']]])
    allmetrics=page('Appendix: factor-count comparison metrics',table(['Factors','Total R²','Time-series R²','Cross-sectional R²','Relative pricing error'],full_rows)+text('All statistics refer to the same individual-bond test panel and article-formula aggregation. Lower relative pricing error is better; higher R² is better.'),'New 1–10 factor sensitivity; factor_sweep_summary.json',kind='appendix numeric')
    slides[appendix:appendix]=[differences]+details+[extra,allmetrics]
    training=slides.pop(locate('Train/test design: the expanding window'))
    limitations=page('Potential limitations',table(['Issue','Difference from the paper'],[
        ['Bond sample','We do not have the paper’s exact bond-by-month list, so we cannot select the identical sample.'],
        ['Spread cutoff','Paper: 50–2,000 basis points. Authors’ public-data code: 20–2,000. Our run uses 20–2,000.'],
        ['Early history','Paper Table IV: 1999–2020. Ours: September 2002–December 2020, so testing starts later.'],
        ['Volatility lookback','Paper: 24 months. OSBAP: up to 36 months. Matched-sample tests: individual-bond Total R² changed by less than 0.07 percentage points.'],
        ['Underlying measurements','Paper: ICE bond returns, spreads and durations. Ours: TRACE returns and OSBAP scores. Inputs for company earnings, profitability and leverage are not matched.']
    ])+text('<b>Similar performance does not establish an identical-data replication.</b> Only the volatility-window difference has been tested separately here.'),'Kelly §II, Appendix A and Table IV; author public-data code; local data and volatility experiment',notes='ICE means Intercontinental Exchange; TRACE means Trade Reporting and Compliance Engine; OSBAP means Open Source Bond Asset Pricing. EBITDA means earnings before interest, taxes, depreciation and amortization. EBITDA and other issuer accounts should not all be attributed to ICE: they are accounting inputs used in constructing characteristics. OSBAP is a research-data source that also uses ICE-derived inputs, not a wholly independent raw vendor. We have supplied scores rather than all original raw inputs. The authors’ public-data preprocessor uses a 20-basis-point floor; this does not establish the floor used in their original ICE experiment. The local 24-minus-36 Total R² differences were −0.0058 percentage points with minimum 24 valid returns and −0.0602 with minimum 12, each on a fixed common sample. Source and ranking choices also differ from the supplied score. These runs do not quantify the effect of the other mismatches.')
    before_model=locate('Instrumented Principal Component Analysis')
    slides[before_model:before_model]=[training,limitations]
    slides[1]['body']=bullet('Data selection and return preparation','Feature inputs and comparison with the paper','Expanding training and monthly testing','Potential limitations','Instrumented Principal Component Analysis and coefficients','Performance and the one-to-ten factor experiment')
    for slide in slides:
        for field in ['body','notes','source']:
            slide[field]=slide[field].replace('supplier-prepared','OSBAP-prepared').replace('supplier’s','OSBAP’s').replace('Supplier’s','OSBAP’s').replace('The supplier','OSBAP').replace('the supplier','OSBAP').replace('supplier','OSBAP').replace('Provider','OSBAP').replace('provider','OSBAP').replace('The OSBAP’s','OSBAP’s').replace('the OSBAP’s','OSBAP’s')
    # Keep the training design before the volatility example.
    i=locate('Bond volatility: two years versus up to three')
    j=locate('Train/test design: the expanding window')
    assert (i,j)==(9,10)
    slides[i],slides[j]=slides[j],slides[i]
    # Omit the comparison page from the main presentation.
    slides.pop(locate('Other models used for comparison'))
    return slides
