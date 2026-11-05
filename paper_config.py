from features import CHARACTERISTICS

SAMPLE_START = '1999-01-31'
SAMPLE_END = '2020-12-31'
FACTORS = 5
INITIAL_TRAIN_MONTHS = 36
DTS_FLOOR = 0.25
MIN_SPREAD_DECIMAL = 0.005
MAX_SPREAD_DECIMAL = 0.20
MIN_DURATION_YEARS = 0.25
BENCHMARK_WINDOW_MONTHS = 36
COMPARISON_START = '2004-07-31'
COMPARISON_END = '2019-12-31'
INSTRUMENTS = CHARACTERISTICS + ['constant']


def parameters(profile='paper_text'):
    if profile not in ['paper_text','author_code']:
        raise ValueError(f'Unknown paper profile: {profile}')
    return dict(profile=profile,min_spread_decimal=.002 if profile=='author_code' else MIN_SPREAD_DECIMAL,
        dts_multiplier=4.25 if profile=='author_code' else 1.,
        rank_denominator='maximum_tied_rank' if profile=='author_code' else 'cross_section_count',
        cs_weight='observations' if profile=='author_code' else 'equal',
        rpe_weight='observations' if profile=='author_code' else 'equal',
        metric_min_asset_observations=36 if profile=='author_code' else 0,
        metric_min_cross_section=5 if profile=='author_code' else 0,
        minimum_cross_section=30 if profile=='author_code' else 1,
        calendar='Available in-window months after N>29 screen' if profile=='author_code' else 'Full Table IV calendar required')


def instruments(profile='paper_text'):
    if profile=='author_code':
        return CHARACTERISTICS[:-2]+['vix_beta','value_at_risk','constant']
    return list(INSTRUMENTS)


def specification(profile='paper_text'):
    result=dict(
        reference='Kelly, Palhares and Pruitt (2023), Table IV; Eq. (6)-(10); Appendix A',
        sample_start=SAMPLE_START,sample_end=SAMPLE_END,factors=FACTORS,alpha=False,
        initial_train_months=INITIAL_TRAIN_MONTHS,instruments=instruments(profile),
        missing='Complete-case bond-months, no imputation',
        formation='Previous consecutive calendar month',
        target='credit_excess_return / max(formation_duration * formation_spread, 0.25)',
        duration_unit='years',spread_unit='annual decimal',return_unit='decimal',
        dts_floor=DTS_FLOOR,spread_bounds_decimal=[MIN_SPREAD_DECIMAL,MAX_SPREAD_DECIMAL],
        min_duration_years=MIN_DURATION_YEARS,rank='Monthly average ranks, demean, range [-0.5,0.5]',
        estimation='Expanding, zero-alpha K=5 ALS; no automatic instrument deletion',
        extra_history_screen=False,benchmark_rolling_months=BENCHMARK_WINDOW_MONTHS,
        benchmarks={'MKT':'Own equal-weight excess bond market',
            'BBW':['value_weighted_bond_market','downside_risk','credit_risk','liquidity_risk'],
            'FF':['mktrf','smb','hml','rmw','cma']},
        benchmark_min_observations='Not stated explicitly in inspected article; require author-code convention before benchmark replication claim',
        universe='BofA H0A0/C0A0 membership required for exact-universe claim',
        date_note='Table IV says Jan 1999; Section II.A says Dec 1999. Table IV convention used; authors files needed to resolve text inconsistency.',
        validation_note='Author source package inspected; text/code discrepancies are explicit profiles, not silently reconciled')
    result.update(parameters(profile))
    result['solver']=dict(implementation='Port of num_IPCA_estimate_ALS.m / Table_4.m',
        tolerance=1e-4,criterion='max absolute Gamma/factor parameter change',max_iterations_setting=2000,
        max_updates=2001,initialization='SVD of monthly managed portfolios',identification='Cholesky/SVD each ALS iteration')
    result['author_code_reference']='external/kpp_author_source/JF2_pubdata.m, JF2_scaling_choices.m, Table_4.m, r2_cs.m, r2_ts.m, alphanorm.m'
    if profile=='author_code':
        result['target']='credit_excess_return / max(duration_years * spread_decimal * 4.25, 0.25)'
        result['spread_bounds_decimal']=[.002,MAX_SPREAD_DECIMAL]
        result['rank']='Author tiedrank / (max tiedrank - 1), minus 0.5'
        result['sign_flips']=['book_leverage','market_leverage','turnover_volatility']
        result['benchmark_min_observations']='More than 24 complete observations within trailing 36 calendar positions; intercept estimated, only slope used for fits'
    return result
