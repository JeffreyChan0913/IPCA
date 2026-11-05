import json

import numpy as np
import pandas as pd
import duckdb
from scipy.special import ndtr

import config
from etl import materialize, parquet, source
from core import identifier


CHARACTERISTICS = [
    'bond_age', 'coupon', 'face_value', 'book_to_price', 'debt_to_ebitda',
    'duration', 'equity_momentum', 'earnings_to_price', 'equity_market_cap',
    'equity_volatility', 'firm_total_debt', 'bond_momentum', 'industry_momentum',
    'momentum_rating', 'book_leverage', 'market_leverage', 'turnover_volatility',
    'spread', 'operating_leverage', 'profitability', 'profitability_change',
    'rating', 'distance_to_default', 'bond_skewness', 'spread_momentum',
    'spread_to_d2d', 'bond_volatility', 'value_at_risk', 'vix_beta',
]


def read_frame(path):
    frame=pd.read_parquet(path)
    for column in frame.columns:
        if column.endswith('date') or column in ['datadate','start','finish']:
            frame[column]=pd.to_datetime(frame[column],errors='coerce')
    return frame


def ratio(numerator, denominator):
    return numerator / denominator.replace(0, np.nan)


def calendar_momentum(frame, key, value, first_lag=1, last_lag=5):
    result = pd.Series(0., index=frame.index)
    valid = pd.Series(True, index=frame.index)
    groups = frame.groupby(key)
    month = frame.date.dt.year * 12 + frame.date.dt.month
    for offset in range(first_lag, last_lag + 1):
        lagged = groups[value].shift(offset)
        lagged_month = month.groupby(frame[key]).shift(offset)
        valid &= (month - lagged_month).eq(offset) & lagged.notna()
        result += np.log1p(lagged.where(lagged > -1))
    return np.expm1(result).where(valid)


def stock_features(connection):
    filename = 'monthly_crsp_a_stock.csv'
    query = f'''SELECT try_cast(PERMNO AS BIGINT) AS permno,
        last_day(try_cast(MthCalDt AS DATE)) AS date,
        try_cast(MthRet AS DOUBLE) AS equity_return,
        abs(try_cast(MthPrc AS DOUBLE)) AS equity_price,
        try_cast(ShrOut AS DOUBLE)/1000 AS shares_millions,
        try_cast(MthCap AS DOUBLE)/1000 AS equity_market_cap,
        try_cast(SICCD AS INTEGER) AS sic
        FROM {source(filename)} WHERE SecurityType='EQTY' AND SecuritySubType='COM'
          AND try_cast(MthCalDt AS DATE) BETWEEN DATE '{config.START}' AND DATE '{config.END}'
        GROUP BY ALL'''
    path = materialize(connection, 'stock_months', query, [config.RAW / filename])
    frame = read_frame(path).sort_values(['permno', 'date'])
    if frame.duplicated(['permno', 'date']).any():
        raise ValueError('Conflicting CRSP monthly records after distribution deduplication')
    frame['equity_momentum'] = calendar_momentum(frame, 'permno', 'equity_return')
    daily_file = 'daily_crsp_a_stock.csv'
    daily_query = f'''WITH daily AS (
        SELECT DISTINCT try_cast(PERMNO AS BIGINT) AS permno,
           try_cast(DlyCalDt AS DATE) AS date, try_cast(DlyRet AS DOUBLE) AS ret
        FROM {source(daily_file)}
        ), rolling AS (
        SELECT *, stddev_samp(ret) OVER trailing_window * sqrt(252) AS equity_volatility,
                  count(ret) OVER trailing_window AS observations
        FROM daily WINDOW trailing_window AS (PARTITION BY permno ORDER BY date
            RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND CURRENT ROW)
        ) SELECT permno,last_day(date) AS date,equity_volatility FROM rolling
        QUALIFY row_number() OVER (PARTITION BY permno,last_day(date) ORDER BY date DESC)=1
        AND observations>=120'''
    volatility = materialize(connection, 'equity_volatility', daily_query, [config.RAW / daily_file])
    frame = frame.merge(read_frame(volatility), on=['permno', 'date'], how='left', validate='1:1')
    output = config.PROCESSED / 'stock_features.parquet'
    frame.to_parquet(output, index=False)
    return output


def accounting_features(connection):
    annual_file = 'compustat_fundamentals_annual_2002_2020.csv'
    numbers = ['seq','pstk','ceq','dltt','dlc','ebitda','ib','sale','cogs','at','che','invt','xopr','dp']
    expressions = ','.join(f'try_cast({identifier(name)} AS DOUBLE) AS {identifier(name)}' for name in numbers)
    query = f'''SELECT DISTINCT GVKEY AS gvkey, try_cast(datadate AS DATE) AS datadate,
        last_day(try_cast(datadate AS DATE) + INTERVAL 6 MONTH) AS available_date,
        try_cast(sic AS INTEGER) AS accounting_sic, {expressions}
        FROM {source(annual_file)} WHERE indfmt='INDL' AND datafmt='STD' AND consol='C'
        AND curcd='USD' '''
    annual_path = materialize(connection, 'accounting_annual', query, [config.RAW / annual_file])
    annual = read_frame(annual_path).sort_values(['gvkey','datadate'])
    if annual.duplicated(['gvkey','datadate']).any():
        raise ValueError('Conflicting annual accounting records')
    annual['firm_total_debt'] = annual.dltt + annual.dlc
    annual['debt_to_ebitda'] = ratio(annual.firm_total_debt, annual.ebitda)
    annual['operating_leverage'] = ratio(annual.sale - annual.ebitda, annual.ebitda)
    financial = annual.accounting_sic.between(6000,6999)
    annual['profitability'] = ratio(annual.sale - annual.cogs, annual['at'])
    annual.loc[financial,'profitability'] = ratio(annual.sale-annual.xopr+annual.dp, annual.seq-annual.pstk)
    old = annual[['gvkey','datadate','profitability']].copy()
    old['datadate'] += pd.DateOffset(years=5)
    old = old.rename(columns={'profitability':'profitability_5y_ago'})
    annual = annual.merge(old, on=['gvkey','datadate'],how='left',validate='1:1')
    annual['profitability_change'] = annual.profitability-annual.profitability_5y_ago
    annual.to_parquet(config.PROCESSED / 'accounting_features.parquet',index=False)
    quarterly_file = 'compustat_fundamentals_quarterly_2002_2020.csv'
    quarterly_query = f'''WITH quarterly AS (
        SELECT DISTINCT GVKEY AS gvkey, try_cast(datadate AS DATE) AS datadate,
            greatest(try_cast(rdq AS DATE), try_cast(datadate AS DATE)+INTERVAL 120 DAY) AS available_date,
            try_cast(saleq AS DOUBLE)/nullif(try_cast(atq AS DOUBLE),0) AS turnover
        FROM {source(quarterly_file)} WHERE indfmt='INDL' AND datafmt='STD' AND consol='C'
          AND curcdq='USD'
        ) SELECT *, stddev_samp(turnover) OVER (PARTITION BY gvkey ORDER BY datadate
             RANGE BETWEEN INTERVAL 1 YEAR PRECEDING AND CURRENT ROW) AS turnover_volatility
        FROM quarterly'''
    quarterly_path = materialize(connection, 'accounting_quarterly', quarterly_query, [config.RAW / quarterly_file])
    return config.PROCESSED / 'accounting_features.parquet', quarterly_path


def macro_features(connection):
    rates_file = 'treasury_credit_rates_daily_2002_2020.csv'
    columns = ['dgs1mo','dgs3mo','dgs6mo','dgs1','dgs2','dgs3','dgs5','dgs7','dgs10','dgs20','dgs30','daaa','dbaa']
    rates = ','.join(f'arg_max(try_cast({column} AS DOUBLE),try_cast(date AS DATE))/100 AS {column}' for column in columns)
    query = f'''SELECT last_day(try_cast(date AS DATE)) AS date, {rates}
        FROM {source(rates_file)} GROUP BY 1'''
    rate_path = materialize(connection,'treasury_months',query,[config.RAW / rates_file])
    vix = pd.read_csv(config.RAW / 'vix_daily_2002_2020.csv',parse_dates=['date'])
    vix['date'] = vix.date + pd.offsets.MonthEnd(0)
    vix = vix.groupby('date',as_index=False).last()
    ff = pd.read_csv(config.RAW / 'fama_french_3factor_momentum_monthly.csv',parse_dates=['dateff']).rename(columns={'dateff':'date'})
    ff['date'] = ff.date + pd.offsets.MonthEnd(0)
    frame = ff.merge(vix,on='date',how='left',validate='1:1').merge(read_frame(rate_path),on='date',how='left',validate='1:1')
    frame['vix_lag'] = frame.vix.shift()
    frame['term_yield_proxy'] = frame.dgs10-frame.dgs1mo
    frame['def_yield_proxy'] = frame.dbaa-frame.daaa
    output = config.PROCESSED / 'macro_features.parquet'
    frame.to_parquet(output,index=False)
    return output


def cashflow_price(yield_rate, maturity, coupon):
    periods = np.maximum(1.,np.ceil(maturity*2))
    rate = yield_rate/2
    discount = np.exp(-periods*np.log1p(rate))
    annuity = np.divide(1-discount,rate,out=periods.copy(),where=np.abs(rate)>1e-10)
    return coupon/2*annuity+100*discount


def fixed_coupon_proxies(price, maturity, coupon):
    lower = np.full(len(price),-.5)
    upper = np.full(len(price),5.)
    valid = np.isfinite(price)&np.isfinite(maturity)&np.isfinite(coupon)&(maturity>0)&(price>0)
    for iteration in range(55):
        middle=(lower+upper)/2
        computed=cashflow_price(middle,maturity,coupon)
        lower=np.where(computed>price,middle,lower)
        upper=np.where(computed>price,upper,middle)
    yield_rate=(lower+upper)/2
    delta=.0001
    central=cashflow_price(yield_rate,maturity,coupon)
    duration=(cashflow_price(yield_rate-delta,maturity,coupon)-cashflow_price(yield_rate+delta,maturity,coupon))/(2*delta*central)
    yield_rate=np.where(valid & (np.abs(central-price)<.01),yield_rate,np.nan)
    return yield_rate,np.where(np.isfinite(yield_rate),duration,np.nan)


def interpolate_treasury(frame):
    tenors=np.array([1/12,.25,.5,1,2,3,5,7,10,20,30])
    columns=['dgs1mo','dgs3mo','dgs6mo','dgs1','dgs2','dgs3','dgs5','dgs7','dgs10','dgs20','dgs30']
    output=np.full(len(frame),np.nan)
    for _,indices in frame.groupby('date').groups.items():
        positions=frame.index.get_indexer(indices)
        rates=frame.loc[indices[0],columns].to_numpy(float)
        valid=np.isfinite(rates)
        if valid.sum()>=2:
            maturity=frame.loc[indices,'maturity_years'].to_numpy(float)
            output[positions]=np.interp(maturity,tenors[valid],rates[valid],left=np.nan,right=np.nan)
    return output


def build_linked_panel(connection, prices, stock, annual, quarterly, macro):
    master_file='trace_master_file.csv'
    master_query=f'''SELECT DISTINCT cusip_id AS bond_id,try_cast(stdt AS DATE) AS start,
       coalesce(try_cast(enddt AS DATE),DATE '2099-12-31') AS finish,
       try_cast(cpn_rt AS DOUBLE) AS coupon, cpn_type_cd,
       try_cast(mtrty_dt AS DATE) AS maturity_date, sub_prdct_type,cnvrb_fl,grade
       FROM {source(master_file)} WHERE cusip_id IS NOT NULL'''
    master=materialize(connection,'bond_master',master_query,[config.RAW/master_file])
    bond_links_file='bond_crsp_link.csv'
    bond_links=source(bond_links_file)
    ccm=source('compustat_crsp_link.csv')
    query=f'''WITH linked AS (
       SELECT prices.*,master.coupon,master.cpn_type_cd,master.maturity_date,
          master.sub_prdct_type,master.cnvrb_fl,master.grade,
          try_cast(links.PERMNO AS BIGINT) AS permno,
          count(*) OVER (PARTITION BY prices.bond_id,prices.date) AS link_matches
       FROM {parquet(prices)} prices LEFT JOIN {parquet(master)} master
         ON prices.bond_id=master.bond_id AND prices.date BETWEEN master.start AND master.finish
       LEFT JOIN {bond_links} links ON prices.bond_id=links.CUSIP
         AND prices.date BETWEEN try_cast(links.link_startdt AS DATE)
            AND coalesce(try_cast(links.link_enddt AS DATE),DATE '2099-12-31')
       ), firm AS (
       SELECT linked.*,ccm.gvkey,
          count(*) OVER (PARTITION BY linked.bond_id,linked.date) AS ccm_matches
       FROM linked LEFT JOIN {ccm} ccm ON linked.permno=try_cast(ccm.LPERMNO AS BIGINT)
         AND ccm.LINKTYPE IN ('LC','LU') AND ccm.LINKPRIM IN ('P','C')
         AND linked.date BETWEEN try_cast(ccm.LINKDT AS DATE)
            AND coalesce(try_cast(ccm.LINKENDDT AS DATE),DATE '2099-12-31')
       WHERE link_matches=1
       ) SELECT firm.* EXCLUDE(link_matches,ccm_matches),stock.* EXCLUDE(permno,date),
          annual.* EXCLUDE(gvkey),quarterly.turnover_volatility,
          macro.* EXCLUDE(date),
          count(*) OVER (PARTITION BY firm.bond_id,firm.date) AS final_matches
       FROM firm LEFT JOIN {parquet(stock)} stock ON firm.permno=stock.permno AND firm.date=stock.date
       ASOF LEFT JOIN {parquet(annual)} annual ON firm.gvkey=annual.gvkey AND firm.date>=annual.available_date
       ASOF LEFT JOIN {parquet(quarterly)} quarterly ON firm.gvkey=quarterly.gvkey AND firm.date>=quarterly.available_date
       LEFT JOIN {parquet(macro)} macro ON firm.date=macro.date
       WHERE firm.ccm_matches=1'''
    dependencies=[prices,stock,annual,quarterly,macro,master,config.RAW/bond_links_file,config.RAW/'compustat_crsp_link.csv']
    path=materialize(connection,'linked_panel',query,dependencies)
    frame=read_frame(path)
    if (frame.final_matches!=1).any():
        raise ValueError('Ambiguous final joins')
    (config.RESULTS/'linkage_coverage.json').write_text(json.dumps(dict(
        input_bond_months=int(connection.execute(f'SELECT count(*) FROM {parquet(prices)}').fetchone()[0]),
        unambiguous_bond_months=len(frame),
        permno_fraction=float(frame.permno.notna().mean()),
        gvkey_fraction=float(frame.gvkey.notna().mean()),
        equity_feature_fraction=float(frame.equity_market_cap.notna().mean()),
        accounting_feature_fraction=float(frame.firm_total_debt.notna().mean())),indent=2))
    stale=(frame.date-frame.datadate).dt.days>550
    accounting_columns=['seq','pstk','firm_total_debt','debt_to_ebitda','operating_leverage','profitability','profitability_change','ib','che','invt']
    frame.loc[stale,accounting_columns]=np.nan
    frame['book_to_price']=ratio(frame.seq+frame.pstk,frame.equity_market_cap)
    frame['earnings_to_price']=ratio(frame.ib,frame.equity_market_cap)
    frame['maturity_years']=(frame.maturity_date-frame.date).dt.days/365.25
    fixed=frame.cpn_type_cd.eq('FXPV') & frame.cnvrb_fl.eq('N') & frame.sub_prdct_type.eq('CORP')
    frame=frame[fixed].copy().reset_index(drop=True)
    frame['ytm_proxy'],frame['duration_proxy']=fixed_coupon_proxies(frame.clean_price.to_numpy(),frame.maturity_years.to_numpy(),frame.coupon.to_numpy())
    frame['treasury_yield_proxy']=interpolate_treasury(frame)
    frame['spread_proxy']=frame.ytm_proxy-frame.treasury_yield_proxy
    return frame


def build_characteristics(frame):
    frame=frame.sort_values(['bond_id','date']).reset_index(drop=True)
    groups=frame.groupby('bond_id')
    month=frame.date.dt.year*12+frame.date.dt.month
    consecutive=month.groupby(frame.bond_id).diff().eq(1)
    previous=groups.clean_price.shift()
    frame['price_return_proxy']=(frame.clean_price/previous-1).where(consecutive)
    frame['total_return_accrual_proxy']=((frame.clean_price+groups.coupon.shift()/12)/previous-1).where(consecutive)
    frame['treasury_return_proxy']=(groups.treasury_yield_proxy.shift()/12-groups.duration_proxy.shift()*(frame.treasury_yield_proxy-groups.treasury_yield_proxy.shift())).where(consecutive)
    frame['credit_excess_return_proxy']=frame.total_return_accrual_proxy-frame.treasury_return_proxy
    frame['bond_total_return']=frame['total_return_osbap'] if 'total_return_osbap' in frame else frame.total_return_accrual_proxy
    frame['bond_credit_return']=frame['credit_excess_return_osbap'] if 'credit_excess_return_osbap' in frame else frame.credit_excess_return_proxy
    frame['bond_momentum']=calendar_momentum(frame,'bond_id','bond_total_return')
    frame['industry']=np.floor(frame.sic/100)
    industry=frame.groupby(['date','industry']).bond_momentum.transform('mean')
    frame['industry_momentum']=frame.bond_momentum-industry
    logspread=np.log(frame.spread_proxy.where(frame.spread_proxy>0))
    sixmonths=month-month.groupby(frame.bond_id).shift(6)
    frame['spread_momentum']=(logspread.groupby(frame.bond_id).shift(6)-logspread).where(sixmonths.eq(6))
    for column in ['bond_age','face_value','rating','momentum_rating','book_leverage','market_leverage','distance_to_default','spread_to_d2d','vix_beta','value_at_risk','duration','spread']:
        if column not in frame:
            frame[column]=np.nan
    with duckdb.connect() as connection:
        connection.execute('SET threads = ?', [config.THREADS])
        connection.execute('SET memory_limit = ?', [config.MEMORY])
        connection.register('characteristics',frame)
        frame=connection.execute('''SELECT *,
            CASE WHEN count(bond_total_return) OVER volatility_window>=12
                THEN stddev_samp(bond_total_return) OVER volatility_window END AS bond_volatility,
            CASE WHEN count(bond_total_return) OVER skewness_window>=24
                THEN skewness(bond_total_return) OVER skewness_window END AS bond_skewness,
            CASE WHEN count(bond_credit_return) OVER var_window>=24
                THEN list_sort(list(bond_credit_return) FILTER
                    (WHERE bond_credit_return IS NOT NULL) OVER var_window)[2] END AS value_at_risk_proxy
            FROM characteristics
            WINDOW volatility_window AS (PARTITION BY bond_id ORDER BY date RANGE BETWEEN INTERVAL 23 MONTH PRECEDING AND CURRENT ROW),
                   skewness_window AS (PARTITION BY bond_id ORDER BY date RANGE BETWEEN INTERVAL 59 MONTH PRECEDING AND CURRENT ROW),
                   var_window AS (PARTITION BY bond_id ORDER BY date RANGE BETWEEN INTERVAL 35 MONTH PRECEDING AND CURRENT ROW)
            ORDER BY bond_id,date''').fetchdf()
    frame['naive_distance_to_default_proxy']=(np.log(ratio(frame.equity_market_cap+frame.firm_total_debt,frame.firm_total_debt)) + (.06-.5*frame.equity_volatility**2))/frame.equity_volatility
    frame['spread_to_d2d_proxy']=frame.spread_proxy/np.maximum(ndtr(-frame.naive_distance_to_default_proxy),1e-6)
    frame['book_leverage_no_minority_proxy']=ratio(frame.seq+frame.firm_total_debt-frame.che-frame.invt,frame.seq-frame.pstk)
    frame['market_leverage_no_minority_proxy']=ratio(frame.equity_market_cap+frame.firm_total_debt+frame.pstk-frame.che-frame.invt,frame.equity_market_cap)
    frame['return']=frame.bond_credit_return
    finite=frame['return'][np.isfinite(frame['return'])]
    (config.RESULTS/'return_quality.json').write_text(json.dumps(dict(
        label=getattr(config,'RETURN_LABEL','Approximate, unscaled local credit excess returns, not ICE returns'),
        bond_months=len(frame),bonds=int(frame.bond_id.nunique()),
        first_month=str(frame.date.min()),last_month=str(frame.date.max()),
        finite_returns=len(finite),absolute_return_above_100pct=int((finite.abs()>1).sum()),
        quantiles={str(level):float(value) for level,value in finite.quantile([0,.001,.01,.5,.99,.999,1]).items()}),indent=2))
    coverage=[]
    blocked={'bond_age':'Issue date absent; master stdt is a record validity date',
             'face_value':'Issue face value / outstanding amount absent',
             'rating':'Only grade H/I present, not numerical rating 1-22',
             'momentum_rating':'Numerical rating absent',
             'duration':'ICE proprietary spread duration absent; duration_proxy available',
             'spread':'ICE OAS absent; spread_proxy is YTM minus interpolated Treasury',
             'book_leverage':'Minority interest absent; no-minority proxy available',
             'market_leverage':'Minority interest absent; no-minority proxy available',
             'distance_to_default':'Exact Shumway implementation not verified; naive proxy separate',
             'spread_to_d2d':'Exact OAS and D2D unavailable; naive proxy separate',
             'vix_beta':'DEF and TERM return factors absent; yield spreads are not return factors',
             'value_at_risk':'Exact credit excess returns absent; value_at_risk_proxy available'}
    if 'total_return_osbap' in frame:
        blocked.pop('bond_age',None)
        blocked.pop('face_value',None)
        blocked['value_at_risk']='OSBAP duration-adjusted return VaR available separately; not ICE return VaR'
    for index,column in enumerate(CHARACTERISTICS,1):
        coverage.append(dict(paper_number=index,characteristic=column,observed_fraction=float(frame[column].notna().mean()),
                             status='unavailable' if column in blocked else ('approximation' if column in ['bond_momentum','industry_momentum','bond_skewness','spread_momentum','bond_volatility','turnover_volatility','profitability','profitability_change'] else 'constructed'),
                             limitation=blocked.get(column,'Restatement and availability caveats apply; see README')))
    pd.DataFrame(coverage).to_csv(config.RESULTS/'characteristic_coverage.csv',index=False)
    frame.to_parquet(config.PROCESSED/'characteristics_unlagged.parquet',index=False)
    return frame
