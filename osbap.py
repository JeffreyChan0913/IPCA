import json

import numpy as np
import pandas as pd

import config
from etl import materialize,parquet,source
from features import read_frame,ratio,interpolate_treasury,build_characteristics


def build_vendor_features(connection):
    external=config.ROOT/'external'
    monthly=external/'main_panel_2025.parquet'
    daily=external/'stage1_osbap_0k_volume_2025.parquet'
    cached=config.ROOT/'data'/'repair_v2'
    required=['stock_features.parquet','accounting_features.parquet','accounting_quarterly.parquet','macro_features.parquet']
    for name in required:
        if not (cached/name).exists():
            raise FileNotFoundError(f'Run repair_v2 features first: {cached/name}')
    connection.execute(f'''CREATE OR REPLACE TEMP VIEW osbap_monthly AS
        SELECT cusip AS bond_id,date,try_cast(permno AS BIGINT) AS permno,
            ret_vw AS total_return_osbap,tret AS treasury_return_osbap,
            ret_vw-tret AS credit_excess_return_osbap,dt_s,dt_e,
            age AS bond_age,fce_val AS face_value,
            ytm AS ytm_proxy,md_dur AS duration_proxy,cs AS spread_proxy,
            spc_rat AS rating_band_only,ret_type,sig_dt,sig_gap
        FROM {parquet(monthly)} WHERE date BETWEEN DATE '{config.START}' AND DATE '{config.END}' ''')
    connection.execute(f'''CREATE OR REPLACE TEMP TABLE osbap_ccm AS
        SELECT vendor.bond_id,vendor.date,
            CASE WHEN count(DISTINCT links.gvkey)=1 THEN min(links.gvkey) END AS gvkey,
            count(DISTINCT links.gvkey) AS ccm_firm_candidates
        FROM osbap_monthly vendor LEFT JOIN {source('compustat_crsp_link.csv')} links
          ON vendor.permno=try_cast(links.LPERMNO AS BIGINT)
          AND links.LINKTYPE IN ('LC','LU') AND links.LINKPRIM IN ('P','C')
          AND vendor.date BETWEEN try_cast(links.LINKDT AS DATE)
              AND coalesce(try_cast(links.LINKENDDT AS DATE),DATE '2099-12-31')
        GROUP BY vendor.bond_id,vendor.date''')
    connection.execute(f'''CREATE OR REPLACE TEMP TABLE osbap_coupon AS
        SELECT vendor.bond_id,vendor.date,
            CASE WHEN count(DISTINCT try_cast(master.cpn_rt AS DOUBLE))=1
                THEN min(try_cast(master.cpn_rt AS DOUBLE)) END AS coupon
        FROM osbap_monthly vendor LEFT JOIN {source('trace_master_file.csv')} master
          ON vendor.bond_id=master.cusip_id
          AND vendor.date BETWEEN try_cast(master.stdt AS DATE)
              AND coalesce(try_cast(master.enddt AS DATE),DATE '2099-12-31')
        GROUP BY vendor.bond_id,vendor.date''')
    query=f'''SELECT vendor.*,ccm.gvkey,ccm.ccm_firm_candidates,coupon.coupon,
        stock.* EXCLUDE(permno,date),annual.* EXCLUDE(gvkey),quarterly.turnover_volatility,
        macro.* EXCLUDE(date),daily.pr AS clean_price,daily.prfull,daily.acclast,daily.accpmt,daily.accall,
        daily.bond_maturity AS maturity_years
        FROM osbap_monthly vendor LEFT JOIN osbap_ccm ccm USING(bond_id,date)
        LEFT JOIN osbap_coupon coupon USING(bond_id,date)
        LEFT JOIN {parquet(cached/'stock_features.parquet')} stock ON vendor.permno=stock.permno AND vendor.date=stock.date
        ASOF LEFT JOIN {parquet(cached/'accounting_features.parquet')} annual
            ON ccm.gvkey=annual.gvkey AND vendor.date>=annual.available_date
        ASOF LEFT JOIN {parquet(cached/'accounting_quarterly.parquet')} quarterly
            ON ccm.gvkey=quarterly.gvkey AND vendor.date>=quarterly.available_date
        LEFT JOIN {parquet(cached/'macro_features.parquet')} macro ON vendor.date=macro.date
        LEFT JOIN {parquet(daily)} daily ON vendor.bond_id=daily.cusip_id AND vendor.dt_e=daily.trd_exctn_dt'''
    dependencies=[monthly,daily,config.RAW/'compustat_crsp_link.csv',config.RAW/'trace_master_file.csv']+[cached/name for name in required]
    linked=materialize(connection,'osbap_linked_panel',query,dependencies)
    frame=read_frame(linked)
    if frame.duplicated(['bond_id','date']).any():
        raise ValueError('OSBAP merge produced duplicate bond-months')
    frame['book_to_price']=ratio(frame.seq+frame.pstk,frame.equity_market_cap)
    frame['earnings_to_price']=ratio(frame.ib,frame.equity_market_cap)
    stale=(frame.date-frame.datadate).dt.days>550
    columns=['seq','pstk','firm_total_debt','debt_to_ebitda','operating_leverage','profitability','profitability_change','ib','che','invt','book_to_price','earnings_to_price']
    frame.loc[stale,columns]=np.nan
    frame['treasury_yield_proxy']=interpolate_treasury(frame)
    (config.RESULTS/'osbap_source_audit.json').write_text(json.dumps(dict(
        rows=len(frame),source_monthly=str(monthly),source_daily=str(daily),
        target='ret_vw - tret from published OSBAP monthly panel; not ICE credit returns',
        return_type_counts=frame.ret_type.value_counts(dropna=False).to_dict(),
        price_join_fraction=float(frame.clean_price.notna().mean()),
        equity_join_fraction=float(frame.equity_market_cap.notna().mean()),
        accounting_join_fraction=float(frame.firm_total_debt.notna().mean()),
        rating='Public spc_rat is only 1/11 IG/HY; never used as numerical paper rating',
        date_policy='No date interpolation; exact CUSIP and provider dt_e join; t instruments shifted to t+1'),indent=2))
    return build_characteristics(frame)


def compare_returns(connection):
    monthly=config.ROOT/'external'/'main_panel_2025.parquet'
    repaired=config.ROOT/'data'/'repair_v2'/'characteristics_unlagged.parquet'
    query=f'''SELECT local.bond_id,local.date,local.price_return_proxy,
        local.total_return_accrual_proxy,local.credit_excess_return_proxy,
        vendor.ret_vw AS total_return_osbap,vendor.tret AS treasury_return_osbap,
        vendor.ret_vw-vendor.tret AS credit_excess_return_osbap,vendor.ret_type
        FROM {parquet(repaired)} local JOIN {parquet(monthly)} vendor
          ON local.bond_id=vendor.cusip AND local.date=vendor.date
        WHERE isfinite(local.total_return_accrual_proxy) AND isfinite(local.credit_excess_return_proxy)
          AND isfinite(vendor.ret_vw) AND isfinite(vendor.tret)'''
    path=materialize(connection,'paired_return_comparison',query,[monthly,repaired])
    frame=pd.read_parquet(path)
    report=dict(paired_rows=len(frame),comparisons={})
    for name,local,vendor in [('total','total_return_accrual_proxy','total_return_osbap'),
                              ('credit','credit_excess_return_proxy','credit_excess_return_osbap')]:
        difference=frame[local]-frame[vendor]
        report['comparisons'][name]=dict(correlation=float(frame[[local,vendor]].corr().iloc[0,1]),
            mean_absolute_difference=float(difference.abs().mean()),rmse=float(np.sqrt(np.mean(difference**2))),
            difference_above_5pct=int((difference.abs()>.05).sum()),
            local_absolute_return_above_100pct=int((frame[local].abs()>1).sum()),
            vendor_absolute_return_above_100pct=int((frame[vendor].abs()>1).sum()))
    (config.RESULTS/'return_comparison.json').write_text(json.dumps(report,indent=2))
    return report
