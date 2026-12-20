"""Regenerate the GitHub report, standalone HTML and figures from monthly scores."""
import base64
import json
import markdown
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from selection_forecasts import ROOT, OUT

DOC = ROOT/'docs/selection'
DOC.mkdir(exist_ok=True)
names = {'bootstrap':'Bootstrap', 'boost':'Quantile trees', 'chronos':'Chronos'}
inks = ['#08796e','#c05128','#5055ae']
plt.rcParams.update({'font.size':11, 'axes.spines.top':False, 'axes.spines.right':False,
    'axes.spines.left':False, 'axes.spines.bottom':False, 'axes.labelcolor':'#243550',
    'text.color':'#172b43','xtick.color':'#465871','ytick.color':'#465871',
    'xtick.major.size':0,'ytick.major.size':0, 'axes.axisbelow':True})


def save(fig, name):
    fig.tight_layout(pad=1.3)
    fig.savefig(DOC/(name+'.png'), dpi=150, facecolor='white')
    plt.close(fig)


def paired_interval(diff, energy):
    rng = np.random.default_rng(520)
    starts = rng.integers(0,len(diff),(5000, int(np.ceil(len(diff)/12))))
    idx = ((starts[:,:,None]+np.arange(12))%len(diff)).reshape(5000,-1)[:,:len(diff)]
    gaps = 100*diff[idx].sum(axis=1)/energy[idx].sum(axis=1)
    return np.quantile(gaps,[.025,.975])


def table(headers, rows):
    line = lambda items: '| '+' | '.join(items)+' |'
    return '\n'.join([line(headers),line(['---']+['---:']*(len(headers)-1))]+list(map(line, rows)))


def load():
    f = pd.read_csv(OUT/'monthly.csv',parse_dates=['date'])
    d = pd.read_csv(OUT/'slots.csv')
    controls = pd.read_csv(OUT/'controls.csv')
    stats = json.loads((OUT/'metrics.json').read_text())
    groups = dict(list(f.groupby('strategy')))
    if any(len(g)!=184 for g in groups.values()) or len(d)!=5520:
        raise ValueError('Incomplete monthly results')
    return groups, d, controls, stats


def plots(groups, stats, shares, gain):
    fig, ax = plt.subplots(figsize=(9, 3.5))
    y = np.arange(3)
    for shift, label, color, key in zip([-.22,0,.22],['All ten','Select five','Adaptive count'],
                                         ['#94a4bc',inks[0],inks[2]],['all','fixed','adaptive']):
        values = [100*stats[m+'_'+key]['forecast'] for m in names]
        bars = ax.barh(y+shift, values, height=.19, color=color,label=label)
        ax.bar_label(bars,fmt='%+.2f',padding=4,fontsize=9)
    ax.axvline(0,color='#172b43',lw=.8)
    ax.set(yticks=y,yticklabels=names.values(),xlim=(-1.85,2),xlabel='Forecast R² (%)    •    Higher is better')
    ax.invert_yaxis()
    ax.legend(ncol=3,frameon=False,loc='lower center',bbox_to_anchor=(.5,1))
    save(fig,'forecasts')
    fig, axes = plt.subplots(2,1,figsize=(10,4.5))
    for ax, data, title, cmap, lo, hi in zip(axes,[shares,gain],
            ['Months selected out of 184','Forecast R² lost when removed (percentage points)'],
            ['GnBu','RdBu'],[0,-.4],[184,.4]):
        ax.imshow(data, cmap=cmap, aspect='auto', vmin=lo, vmax=hi)
        ax.set(yticks=range(3),yticklabels=names.values(),xticks=range(10),
               xticklabels=['F'+str(i) for i in range(1,11)])
        ax.set_title(title,loc='left',fontsize=12,pad=8)
        for i,row in enumerate(data):
            for j,v in enumerate(row):
                label = str(int(v)) if hi==184 else ('–' if not shares[i,j] else f'{v:+.3f}')
                white = v>120 if hi==184 else abs(v)>.23
                ax.text(j,i,label,ha='center',va='center',fontsize=9,color='white' if white else '#10233c')
    save(fig,'factors')
    fig, axes=plt.subplots(2,1,figsize=(10,5.4),sharex=True)
    for m,color in zip(names,inks):
        g=groups[m+'_adaptive']
        axes[0].step(g.date,g['count'],where='mid',lw=1.25,color=color,label=names[m])
    axes[0].set(yticks=[1,3,5,7,10],ylabel='Factors retained')
    axes[0].legend(ncol=3,frameon=False,loc='lower center',bbox_to_anchor=(.5,1))
    for key,label,color in [('original5','Original five','#8695a7'),('chronos_all','All ten',inks[1]),
                            ('chronos_fixed','Select five',inks[0]),('chronos_adaptive','Adaptive',inks[2])]:
        g=groups[key]
        axes[1].plot(g.date,(1+g.net).cumprod(),color=color,label=label)
    axes[1].set_ylabel('Net wealth per $1')
    axes[1].legend(ncol=4,frameon=False,loc='lower center',bbox_to_anchor=(.5,1))
    for ax in axes:
        ax.grid(axis='y',alpha=.22)
        ax.margins(x=0)
    save(fig,'paths')


def build():
    groups,d,c,stats=load()
    energy=groups['original5'].energy.sum()
    by_slot=d.groupby(['method','slot'])
    shares=by_slot.fixed.sum().unstack().loc[list(names)].values
    gain=100*by_slot.fixed_delta.sum().unstack().loc[list(names)].values/energy
    plots(groups,stats,shares,gain)
    scores, checks, comparisons, portfolios=[],[],[],[]
    labels={'original5':'Original five'}
    for m,label in names.items():
        a,f,b=[stats[m+'_'+key] for key in ('all','fixed','adaptive')]
        ref=c[c.method==m]
        scores.append([label,f"{a['forecast']:.3%}",f"{f['forecast']:.3%}",f"{b['forecast']:.3%}",f"{b['count']:.2f}"])
        checks.append([label,f'{1-ref.fixed_random.sum()/energy:.3%}',f'{1-ref.fixed_vol.sum()/energy:.3%}',
                       f"{f['forecast']:.3%}",f"{b['random']:.3%}",f"{b['low_vol']:.3%}",f"{b['forecast']:.3%}"])
        selected=groups[m+'_fixed']
        for key,control in [('all','All ten'),('adaptive','Adaptive count'),('vol','Low volatility')]:
            other=ref.fixed_vol if key=='vol' else groups[m+'_'+key].sse
            diff=other.to_numpy()-selected.sse.to_numpy()
            low,high=paired_interval(diff,selected.energy.to_numpy())
            comparisons.append([label,control,f'{100*diff.sum()/energy:+.3f}',f'{low:+.3f} to {high:+.3f}'])
        for key,desc in [('all','all'),('fixed','five'),('adaptive','adaptive')]:
            labels[m+'_'+key]=label+' · '+desc
    for key,label in labels.items():
        a=stats[key]
        portfolios.append([label,f"{a['gross_growth']:.2%}", f"{a['growth']:.2%}",f"{a['volatility']:.2%}",
                           f"{a['sharpe']:.2f}", f"{a['sortino']:.2f}",f"{a['drawdown']:.2%}",f"{a['turnover']:.0%}"])
    def later(key):
        g=groups[key]
        tail=g[g.date.dt.year>=2010]
        return 1-tail.sse.sum()/tail.energy.sum()

    (DOC/'metrics.json').write_text(json.dumps(stats, indent=2, allow_nan=False)+'\n')
    report=f"""# Which corporate bond factors improve forecasts?

**September 2005 – December 2020 · 184 test months · 609,202 bond-months**

Chronos achieved the strongest forecast in this comparison by choosing **five of ten factors each month**. Forecast R² reached **{stats['chronos_fixed']['forecast']:.3%}**. Letting the number change each month reduced it to **{stats['chronos_adaptive']['forecast']:.3%}**. All three methods did better with five selected factors than with all ten.

The original five-factor Instrumented Principal Component Analysis (IPCA) model scored **{stats['original5']['forecast']:.3%}**. That model fits five factors from scratch. Here we fit ten together and decide which five forecasts to keep. The five identities can change every month.

## 1. How much did selection help?

![Forecast accuracy by forecasting method and selection rule](forecasts.png)

{table(['Forecast method','All ten','Select five','Adaptive','Mean adaptive count'],scores)}

Each month we multiply the bond’s exposures by the selected factor forecasts and sum them. The other forecasts are set to zero. Forecast R² measures the reduction in total squared error relative to predicting zero for every bond. A negative value means the zero forecast was better. The earlier **47.84%** measures fit using realized returns from the same month, so it answers a different question.

## 2. Which factors helped?

![Selection counts and forecast contribution by factor position](factors.png)

The upper panel counts months in which each factor was among the five selected. In the lower panel we remove one selected factor at a time without refitting or replacing it. Positive values mean removing it hurt the forecast. A dash means it was never selected. Effects can interact and should not be added.

- **F6 and F7** helped across all three methods. Chronos selected them in {shares[2,5]} and {shares[2,6]} months. Removing them individually cost {gain[2,5]:.3f} and {gain[2,6]:.3f} percentage points.
- **F4** had the largest Chronos contribution ({gain[2,3]:+.3f} points) in only {shares[2,3]} months. Its effect is concentrated.
- **F9** was selected in every Chronos month, yet dropping it improved the score by {-gain[2,8]:.3f} points. Low estimated uncertainty alone cannot establish usefulness.

F1–F10 identify positions in each month’s re-estimated factor matrix. Their signs, order and underlying exposures can change. These comparisons describe positions across windows. Identifying persistent economic drivers such as credit or liquidity requires separate loading analysis.

## 3. Does uncertainty add more than a simple volatility filter?

{table(['Method','Random five','Quietest five','Ranked five','Random adaptive','Quietest adaptive','Ranked adaptive'],checks)}

The random control averages squared error over all equally likely subsets of the same size. The quietest control ranks historical factor standard deviations. Both keep each method’s own point forecasts. Chronos beat the quietest five by about half a percentage point. Bootstrap and quantile trees both trailed that simple rule.

### Difference in forecast R², in percentage points

{table(['Select five using','Compared with','Difference','95% interval'],comparisons)}

Each interval resamples paired monthly errors and target sums of squares in 5,000 circular 12-month block draws. These descriptive intervals condition on the saved forecasts. They do not adjust for trying multiple strategies. An interval spanning zero leaves the direction uncertain.

Starting the score in January 2010 gives **{later("chronos_fixed"):.3%}** for Chronos selecting five and **{later("chronos_adaptive"):.3%}** for adaptive Chronos. This excludes crisis months from scoring only. Training still includes earlier history.

## 4. Would better forecasts have improved a portfolio?

![Adaptive factor counts and simulated net wealth](paths.png)

The top chart shows the three adaptive rules. The bottom chart compares the original model with the three Chronos rules. Each simulation starts with one dollar. We charge 0.10% of the traded amount, including initial purchases.

{table(['Portfolio','Gross growth','Net growth','Volatility','Sharpe','Sortino','Worst drawdown','Turnover'],portfolios)}

Growth is compounded annually. Volatility and the two ratios use annualized monthly net excess returns with a zero hurdle. Sharpe divides the mean by volatility. Sortino uses downside deviation. Drawdown is the worst decline from a prior peak. Turnover is the monthly average sum of absolute changes in weights after return drift.

**Execution limits.** These are retrospective simulations on matched rows. Of 732,082 formation candidates, 41,741 had no next-month match. They are excluded from scoring and portfolio construction. Actual exits, defaults, quotes and release times for all 29 inputs remain unresolved. No retained start preceded or matched the recorded signal day. Chronos was released after the test period and its pretraining history may overlap the evaluation dates. Neither the model nor these returns are established as historically tradable.

## 5. How the experiment works

We adapt [Engel, Chen, Polak and Boier (2025), equations 7–8 and pages 5–6](https://arxiv.org/abs/2511.17462v1) to the existing [bond replication](https://github.com/JeffreyChan0913/IPCA). Their conditional autoencoder extracts 50 equity factors. We use ten monthly bond factors from IPCA, starting with 36 training months and expanding by one month. Each forecast uses the historical factors in that month’s training checkpoint. Later estimates never replace earlier forecasts.

1. **Forecast.** Bootstrap uses the historical mean and 4,096 resampled monthly vectors for the 5th and 95th percentiles. Quantile trees use 37 lagged and rolling inputs, three peers ranked by absolute expanding correlation, 50 rounds, depth 3 and learning rate 0.05. We use CPU XGBoost with one exponential observation-weight draw per factor fit as an approximation to Bayesian weighting. Chronos-Bolt Base predicts nine deciles without fine-tuning.
2. **Rank.** For each factor, average the absolute gaps between its forecast quantiles and its central forecast. Use the median for both trees and Chronos. Trees include the median in the three-term average. Smaller values rank first. Factor scale can affect the ranking.
3. **Choose the count.** For the adaptive rule, start with five for 12 months. Track gross returns for every count from one to ten. Use only the last 12 completed months to score each count by its Sortino ratio. Smooth the scores with the paper’s log-sum-exp objective and penalize changes in log count (λ = 1, η = 2, denominator offset 10⁻⁸). Round the resulting count.
4. **Simulate.** Solve for tangency weights using the selected history’s sample covariance and forecast vector. Normalize factor weights to sum to one. Map them through the full IPCA exposure pseudoinverse and reverse each bond’s return scaling. Retain the 300 largest absolute bond weights, normalize gross exposure to one and apply unscaled Treasury-hedged credit returns. No explicit market-neutrality constraint is imposed. The cost assumption follows the equity paper and has not been calibrated to bond trades.

This extension tests factor selection. It does not retrain the stock autoencoder, impose its six-month stock reporting lag or reproduce the paper’s equity ensembles.
"""
    (DOC/'README.md').write_text(report)
    html=markdown.markdown(report, extensions=['tables'])
    for image in DOC.glob('*.png'):
        html=html.replace('src="'+image.name+'"','src="data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode()+'"')
    style="""body{max-width:1000px;margin:4% auto;padding:0 4%;font:17px/1.6 system-ui;color:#172b43}
h1{font-size:clamp(32px,5vw,51px);line-height:1.1;letter-spacing:-.04em}
h2{margin-top:2em;border-top:2px solid #0b8278;padding-top:14px;line-height:1.25}
a,strong{color:#086860}img{width:100%}table{font:14px/1.5 system-ui;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{background:#172b43;color:white}td,th{padding:9px 7px}tr:nth-child(even){background:#eff6f7}
li{margin:.5em 0}@media(max-width:800px){table{display:block;overflow:auto}}@media print{body{font-size:11pt}table{font-size:9pt}img,table{break-inside:avoid}h2{break-after:avoid}}"""
    (DOC/'report.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Corporate bond factor selection</title><style>'+style+'</style><body>'+html+'</body></html>')


if __name__=='__main__':
    build()
