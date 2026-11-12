"""Editable data charts for HTML and native Beamer output."""
from html import escape


def latex_text(value):
    replacements={'&':r'\&','%':r'\%','_':r'\_','−':'-','–':'--','’':"'",'×':r'$\times$','²':r'$^2$'}
    return ''.join(replacements.get(c,c) for c in str(value))


def native(svg, latex):
    return '<div class="datachart evidence" data-latex="'+escape(latex,quote=True)+'">'+svg+'</div>'


def feature_heatmap(features):
    direct={r['number'] for r in features if r['paper_source_type']=='contract_or_vendor_field'}
    different={r['number'] for r in features if r['comparison_status']=='documented_difference'}
    labels=['Bond age','Coupon','Face value','Book-to-price','Debt / earnings','Duration','Equity momentum','Earnings-to-price','Equity market value','Equity volatility','Total debt','Bond momentum','Industry momentum','Momentum x rating','Book leverage','Market leverage','Turnover volatility','Credit spread','Operating leverage','Profitability','Profitability change','Credit rating','Distance to default','Bond skewness','Spread momentum','Spread / default risk','Bond volatility','Value at risk','Market-volatility beta']
    svg='<svg viewBox="0 0 1500 530" role="img" aria-label="All 29 features: calculation type and paper matching status">'
    tex=r'\begin{tikzpicture}[x=0.0093cm,y=-0.0093cm]'
    for g in range(2):
        x=g*750
        svg+=f'<text x="{x}" y="25" font-size="22" font-weight="bold">Feature</text>'
        tex+=f'\\node[anchor=west,font=\\scriptsize\\bfseries] at ({x},25) {{Feature}};'
        for dx,label in [(544,'Paper'),(665,'Match')]:
            svg+=f'<text x="{x+dx}" y="25" font-size="22" text-anchor="middle" font-weight="bold">{label}</text>'
            tex+=f'\\node[font=\\scriptsize\\bfseries] at ({x+dx},25) {{{label}}};'
        for j in range(15):
            n=g*15+j+1
            if n>29:break
            y=58+j*30;calc=n not in direct;name=f'{n}. {labels[n-1]}'
            color='#b9dcf2' if calc else '#e2e5e8';tc='blue!22' if calc else 'gray!20'
            status='Different' if n in different else 'Not proven';mc='#f3b7af' if n in different else '#ffe3a0';mt='red!25' if n in different else 'orange!25'
            svg+=f'<text x="{x}" y="{y+7}" font-size="22">{escape(name)}</text><rect x="{x+530}" y="{y-12}" width="28" height="24" fill="{color}" stroke="#666"/><rect x="{x+610}" y="{y-12}" width="110" height="25" fill="{mc}"/><text x="{x+665}" y="{y+6}" font-size="18" text-anchor="middle">{status}</text>'
            tex+=f'\\node[anchor=west,font=\\scriptsize] at ({x},{y}) {{{latex_text(name)}}};\\filldraw[fill={tc},draw=gray] ({x+530},{y-12}) rectangle ({x+558},{y+12});\\fill[{mt}] ({x+610},{y-12}) rectangle ({x+720},{y+13});\\node[font=\\tiny] at ({x+665},{y}) {{{status}}};'
    return native(svg+'</svg>',tex+r'\end{tikzpicture}')


def sweep_plot(summary):
    points=[(r['k'],r['metrics']['paper_text']['individual_bonds']['total_r2']*100) for r in summary['runs']]
    svg='<svg viewBox="0 0 1200 430" role="img" aria-label="Individual-bond total R squared for one through ten latent factors"><line x1="90" y1="350" x2="1120" y2="350" stroke="#444"/>'
    tex=r'\begin{tikzpicture}[x=1.22cm,y=0.23cm]\draw[gray] (0.7,38)--(10.3,38);'
    for v in [40,45,50,55]:
        y=350-(v-38)/17*280
        svg+=f'<line x1="90" y1="{y}" x2="1120" y2="{y}" stroke="#ddd"/><text x="75" y="{y+8}" text-anchor="end" font-size="23">{v}%</text>'
        tex+=f'\\draw[gray!25] (0.7,{v})--(10.3,{v});\\node[anchor=east,font=\\scriptsize] at (0.65,{v}) {{{v}\\%}};'
    coords=[]
    for k,v in points:
        x=100+(k-1)*111;y=350-(v-38)/17*280;coords.append(f'{x},{y}')
        svg+=f'<circle cx="{x}" cy="{y}" r="6" fill="#1f4e79"/><text x="{x}" y="{y-15}" text-anchor="middle" font-size="21">{v:.2f}</text><text x="{x}" y="385" text-anchor="middle" font-size="23">{k}</text>'
        tex+=f'\\fill[DeepBlue] ({k},{v:.5f}) circle (1.6pt);\\node[above,font=\\tiny] at ({k},{v:.5f}) {{{v:.2f}}};\\node[below,font=\\scriptsize] at ({k},38) {{{k}}};'
    svg+='<polyline points="'+' '.join(coords)+'" fill="none" stroke="#1f4e79" stroke-width="3"/><text x="600" y="425" text-anchor="middle" font-size="24">Number of latent factors</text></svg>'
    tex+=r'\draw[DeepBlue,thick] '+'--'.join(f'({k},{v:.5f})' for k,v in points)+';'+r'\node[below,font=\small] at (5.5,34.5) {Number of latent factors};\end{tikzpicture}'
    return native(svg,tex)


def gamma_histogram(coeff):
    counts=coeff['gamma_histogram']['counts'];edges=coeff['gamma_histogram']['edges'];top=max(counts)
    svg='<svg viewBox="0 0 1200 370" role="img" aria-label="Distribution of the 150 Gamma coefficients">'
    tex=r'\begin{tikzpicture}[x=0.9cm,y=0.065cm]'
    for j,count in enumerate(counts):
        x=90+j*83;y=295-count/top*230;negative=(edges[j]+edges[j+1])/2<0;fill='#bd5551' if negative else '#1f4e79';tc='red!60' if negative else 'DeepBlue'
        svg+=f'<rect x="{x}" y="{y}" width="76" height="{295-y}" fill="{fill}"/><text x="{x+38}" y="{y-8}" text-anchor="middle" font-size="23">{count}</text>'
        tex+=f'\\fill[{tc}] ({j},0) rectangle ({j+.9},{count});\\node[above,font=\\scriptsize] at ({j+.45},{count}) {{{count}}};'
        if j%2==0:
            svg+=f'<text x="{x}" y="325" font-size="21">{edges[j]:.2f}</text>'
            tex+=f'\\node[below,font=\\scriptsize] at ({j},-2) {{{edges[j]:.2f}}};'
    svg+='<text x="600" y="365" text-anchor="middle" font-size="24">Gamma coefficient (negative to positive)</text></svg>'
    tex+=r'\node[below,font=\small] at (6,-10) {Gamma coefficient (negative to positive)};\end{tikzpicture}'
    return native(svg,tex)


def gamma_heatmap(coeff):
    gamma=coeff['gamma'];names=coeff['instrument_order'];limit=max(abs(v) for row in gamma for v in row)
    labels=dict(zip(['bond_age','coupon','face_value','book_to_price','debt_to_ebitda','duration','equity_momentum','earnings_to_price','equity_market_cap','equity_volatility','firm_total_debt','bond_momentum','industry_momentum','momentum_rating','book_leverage','market_leverage','turnover_volatility','spread','operating_leverage','profitability','profitability_change','rating','distance_to_default','bond_skewness','spread_momentum','spread_to_d2d','bond_volatility','value_at_risk','vix_beta','constant'],['Bond age','Coupon','Face value','Book-to-price','Debt / earnings','Duration','Equity momentum','Earnings-to-price','Equity market value','Equity volatility','Total debt','Bond momentum','Industry momentum','Momentum x rating','Book leverage','Market leverage','Turnover volatility','Credit spread','Operating leverage','Profitability','Profitability change','Credit rating','Distance to default','Bond skewness','Spread momentum','Spread / default risk','Bond volatility','Value at risk','Market-volatility beta','Constant']))
    svg='<svg viewBox="0 0 1500 580" role="img" aria-label="All 150 characteristic-to-factor Gamma coefficients">'
    tex=r'\begin{tikzpicture}[x=0.0093cm,y=-0.0093cm]'
    for g in range(2):
        x=g*750
        svg+=f'<text x="{x+513}" y="14" font-size="17" text-anchor="middle">Factor number</text>'
        tex+=f'\\node[font=\\scriptsize] at ({x+513},12) {{Factor number}};'
        for j in range(5):
            cx=x+330+j*75;label=str(j+1)
            svg+=f'<text x="{cx+33}" y="35" text-anchor="middle" font-size="20">{label}</text>'
            tex+=f'\\node[font=\\tiny] at ({cx+33},33) {{{label}}};'
        for pos in range(15):
            row=g*15+pos;y=48+pos*34
            svg+=f'<text x="{x}" y="{y+20}" font-size="21">{labels[names[row]]}</text>'
            tex+=f'\\node[anchor=west,font=\\scriptsize] at ({x},{y+10}) {{{labels[names[row]]}}};'
            for j,v in enumerate(gamma[row]):
                alpha=abs(v)/limit;rgb=(31,78,121) if v>=0 else (180,52,45);color='#'+''.join(f'{round(255+(c-255)*alpha):02x}' for c in rgb);cx=x+330+j*75;tc=('blue' if v>=0 else 'red')+f'!{round(alpha*65)}';fg='white' if alpha>.6 else '#222'
                svg+=f'<rect x="{cx}" y="{y}" width="70" height="30" fill="{color}"/><text x="{cx+35}" y="{y+21}" text-anchor="middle" font-size="18" fill="{fg}">{v:.2f}</text>'
                tex+=f'\\fill[{tc}] ({cx},{y}) rectangle ({cx+70},{y+30});\\node[font=\\tiny] at ({cx+35},{y+15}) {{{v:.2f}}};'
    return native(svg+'</svg>',tex+r'\end{tikzpicture}')
