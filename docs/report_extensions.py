"""Plain-language data explanations and the factor-count sensitivity experiment."""
from pathlib import Path
import json
from report_charts import feature_heatmap,sweep_plot,gamma_histogram,gamma_heatmap


def extend_report(slides,features,table,text,bullet,block,equation):
    directory=Path(__file__).resolve().parent
    sweep=json.loads((directory/'factor_sweep_summary.json').read_text())
    coeff=json.loads((directory/'coefficient_summary.json').read_text())
    def page(title,body,source='',notes='',kind=''):
        return dict(title=title,body=body,source=source,notes=notes,kind=kind)
    def locate(title):return next(i for i,s in enumerate(slides) if s['title']==title)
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
    old.update(title='The data we download and what we do to them',body=table(['Input / step','What it contains or what happens'],[
        ['1. Download the feature dataset','Open Source Bond Asset Pricing (OSBAP), October 2024 release: 1,102,569 rows. Select 29 characteristic scores. Some underlying features use ICE data.'],
        ['2. Download monthly bond returns','The OSBAP TRACE panel provides corporate-bond total returns, matched Treasury returns, modified duration and credit spread.'],
        ['3. Account for provider filling','The provider already fills missing features with that month’s middle value and turns features into ranks. We do not have all original raw values.'],
        ['4. Join and filter','Match the bond identifier and next calendar month. Check dates, duration and spread. Keep returns through December 2020.']
    ])+text('The main result uses these published files. A separate local cleaning branch uses Wharton Research Data Services (WRDS) TRACE exports for diagnostic comparisons.'),notes='The provider is Open Source Bond Asset Pricing. Feature filling and ranking happen before we download the dataset. The monthly-return file supplies raw duration and spread separately from the ranked feature scores.')
    scores=page('How a feature becomes a score',bullet('For each month and each feature, the provider first fills missing entries with that month’s median, meaning the middle value.','It orders bonds from low to high and releases a score between −1 and +1. We divide that score by two.' )+table(['Illustrative bond','A','B','C','D','E'],[
        ['Raw spread (basis points)','80','100','150','300','900'],
        ['Provider score','−1','−0.5','0','0.5','1'],
        ['Our score after dividing by 2','−0.5','−0.25','0','0.25','0.5']
    ])+text('This keeps relative order, but a score of 0.5 no longer means a spread of 900 basis points. <b>Feature-score scaling and return-risk scaling are two separate operations.</b>'),'Provider paper §2.1; illustrative ranking example',notes='The five-bond example has no missing values or ties. The provider ranks its own available universe. We keep those ranks rather than reranking after the return join.')
    scaling=page('Why and how we scale returns',text('A few highly risky bonds can dominate squared errors. Dividing by a risk estimate reduces their influence on the model.')+equation('Model input = (corporate total return − Treasury return) / max(4.25 × duration × spread, 0.25)',r'r_{i,t+1}=\frac{R^{\mathrm{bond}}_{i,t+1}-R^{\mathrm{Treasury}}_{i,t+1}}{\max(4.25\,D_{i,t}s_{i,t},\,0.25)}')+text('Use the previous month’s raw modified duration in years and credit spread as a decimal. The 4.25 follows the public author-code normalization. The 0.25 floor limits the adjustment for low-risk bonds.')+table(['Same credit return','Duration','Spread','Divisor','Model input'],[
        ['1%','4 years','1% = 0.01','0.25 floor','4.00%'],['1%','8 years','5% = 0.05','1.70','0.59%']
    ])+text('These are adjusted model inputs. The investor’s unscaled credit return remains 1% in both examples.'),'Paper Eq. (10); public author normalization; current project formula',notes='The second bond gets a smaller model input because the estimated risk is higher. The floor means low-risk bonds share one divisor. This is distinct from changing the units of the predictor scores.')
    where=locate('Paper data versus our data');slides[where:where]=[scores,scaling]
    compare=slides[locate('Paper data versus our data')]
    compare['body']=compare['body'].replace('with public-code normalization','multiplied by 4.25, with a 0.25 floor').replace('Return scaling','Divide the return by risk').replace('with a floor','with a 0.25 floor')
    overview=page('All 29 features at a glance',feature_heatmap(features)+text('<span class="small"><b>Paper column:</b> light blue = calculate from accounts or history. Gray = contract term or vendor field.<br><b>Match column:</b> red = documented difference. Amber = an exact match cannot be established from the released ranked scores. Green would mean verified identical construction and values; there are no green entries yet.<br>We import all 29 scores. Blue describes the paper’s calculation, rather than a completed rebuild in our code.</span>'),'Paper Appendix A; provider Table A.5; feature-definition audit',notes='The two columns answer different questions. Blue does not mean our code has rebuilt the feature. We import all 29 ranked scores. A vendor field can itself contain vendor-calculated analytics.',kind='heatmap')
    differences=page('Five documented feature differences',table(['Feature','Paper','Our downloaded feature'],[
        ['Bond age','Years since issuance','Years divided by original life'],['Industry momentum','Bond momentum adjusted for industry','Industry-portfolio momentum'],['Bond volatility','Past 24 monthly returns','Up to 36 months, starting with 12'],['Value at Risk (VaR)','Second-lowest credit return; at least 24 of 36 months','95% tail measure of total returns; at least 12 months'],['Volatility Index (VIX) beta','Current / lagged VIX levels; 60 months','Changes in VIX; shorter initial histories']
    ])+text('The detailed 29-row comparison is in the appendix. Amber entries mean we lack enough original measurements to certify equality, rather than evidence that those features are incorrect.'),'Paper Appendix A; provider Table A.5',notes='These five differences are documented. Higher R-squared does not make one definition more faithful. Provider imputation and ranking also differ from the original complete-case design.')
    where=locate('Instrumented Principal Component Analysis');slides[where:where]=[overview,differences]
    model=slides[locate('Instrumented Principal Component Analysis')]
    model['body']=model['body'].replace('rather than five chosen features or the two ICE index returns','rather than five chosen features')
    model['body']=model['body'].replace('Represent each bond return using five hidden common return components.', 'Represent each bond return with K hidden common return components. The main experiment uses five, so K=5.')
    training=slides[locate('Training and test periods')]
    training.update(title='Training grows one month at a time',body=table(['Step','Train Gamma on completed months','Next month used to evaluate fit'],[
        ['1','Sep 2002–Aug 2005 (36 months)','Sep 2005'],['2','Sep 2002–Sep 2005 (37 months)','Oct 2005'],['3','Sep 2002–Oct 2005 (38 months)','Nov 2005'],['Continue','Keep adding each completed month','Through Dec 2020']
    ])+block('Expanding window','The start date stays fixed and the training history grows. A rolling window would drop old months to keep a fixed training length. Our IPCA uses the expanding approach.')+text('For each test month, use the previous month’s characteristics and Gamma fitted on past returns. Test-month factors still use realized test returns, so the reported fit is distinct from an advance return forecast.'),source='Current expanding-window run; Paper Table IV',notes='Initial training means the first 36 completed months. The first test month is simply the next month. After evaluating September, September can enter the training sample for October. The observed-factor benchmark beta regressions use a different, rolling convention.')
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
    where=locate('Training grows one month at a time')+1;slides[where:where]=[coef_definition,hist,betas]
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
    slides[appendix:appendix]=details+[extra,allmetrics]
    slides[1]['body']=bullet('Data selection, filling and return scaling','Feature differences at a glance','Instrumented Principal Component Analysis and coefficients','Expanding training and monthly testing','Paper comparison and the 1–10 factor experiment')
    return slides
