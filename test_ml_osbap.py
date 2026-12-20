import io
import pickle
import unittest

import numpy as np
import pandas as pd

from features import CHARACTERISTICS
from ml_osbap import DataFrameUnpickler, FEATURE_MAP, prepare_ml_panel, validate_scores
from paper_benchmarks import compare_observable_models


def sample_inputs():
    bonds=[f'B{i:03}' for i in range(31)]
    frames=[]
    for date in pd.date_range('2002-08-31',periods=3,freq='M'):
        frame=pd.DataFrame({name:np.linspace(-1,1,31) for name in CHARACTERISTICS})
        frame['bond_id']=bonds
        frame['formation_date']=date
        frame['formation_rating']=10
        frames.append(frame)
    scores=pd.concat(frames,ignore_index=True)
    monthly=pd.DataFrame([dict(cusip=bond,date=date,md_dur=5.,cs=.02,
        sig_dt=date-pd.Timedelta(days=1),dt_s=date-pd.offsets.MonthEnd(1),
        dt_e=date,ret_vw=.03,tret=.01)
        for date in pd.date_range('2002-08-31',periods=4,freq='M') for bond in bonds])
    return scores,monthly


class MLTests(unittest.TestCase):
    def test_explicit_partial_benchmarks_do_not_silently_replace_bbw(self):
        dates=pd.date_range('2001-07-31',periods=40,freq='M')
        rng=np.random.default_rng(14)
        factors=pd.DataFrame(rng.normal(size=(40,5))*.01,columns=['mktrf','smb','hml','rmw','cma'])
        factors['date']=dates
        panel=pd.DataFrame({'bond_id':'A','date':dates,'return':rng.normal(size=40)*.01})
        predictions=panel.copy();predictions['forecast']=0.;predictions['contemporaneous']=0.
        with self.assertRaises(ValueError): compare_observable_models(panel,predictions,factors)
        compared=compare_observable_models(panel,predictions,factors,models=['MKT','FF'])
        self.assertEqual(set(compared),{'MKT','FF','IPCA'})
        for frame in compared.values():
            self.assertEqual(len(frame),4)
            self.assertEqual(frame.date.min(),pd.Timestamp('2004-07-31'))

    def test_exact_mapping_excludes_forecasts(self):
        self.assertEqual(list(FEATURE_MAP),CHARACTERISTICS)
        self.assertEqual(len(set(FEATURE_MAP.values())),29)
        self.assertEqual(FEATURE_MAP['equity_momentum'],'ret_6_1')
        self.assertFalse(any('lasso' in name or 'nn_' in name for name in FEATURE_MAP.values()))

    def test_scores_are_rescaled_without_reranking_and_raw_dts_is_used(self):
        scores,monthly=sample_inputs()
        panel,audit=prepare_ml_panel(scores,monthly,end='2002-11-30')
        self.assertEqual(len(panel),93)
        row=panel[(panel.bond_id=='B000') & (panel.date==pd.Timestamp('2002-09-30'))].iloc[0]
        self.assertEqual(row.bond_age,-.5)
        self.assertEqual(row.formation_date,pd.Timestamp('2002-08-31'))
        self.assertAlmostEqual(row.dts_scale,5*.02*4.25)
        self.assertAlmostEqual(row['return'],.02/(5*.02*4.25))
        self.assertEqual(audit['imputed_values'],0)

    def test_current_and_future_scores_do_not_leak_into_current_return(self):
        scores,monthly=sample_inputs()
        first,_=prepare_ml_panel(scores,monthly)
        scores.loc[scores.formation_date>=pd.Timestamp('2002-09-30'),CHARACTERISTICS]=.321
        second,_=prepare_ml_panel(scores,monthly)
        columns=CHARACTERISTICS+['return']
        pd.testing.assert_frame_equal(first[first.date=='2002-09-30'][columns],second[second.date=='2002-09-30'][columns])

    def test_b000_cannot_earn_a_return_starting_before_the_signal(self):
        for end in ['2002-09-30','2002-08-20']:
            with self.subTest(end=end):
                scores,monthly=sample_inputs()
                row=(monthly.cusip=='B000') & (monthly.date=='2002-09-30')
                monthly.loc[row,'dt_s']=pd.Timestamp('2002-08-19')
                monthly.loc[row,'dt_e']=pd.Timestamp(end)
                panel,audit=prepare_ml_panel(scores,monthly)
                self.assertFalse(((panel.bond_id=='B000') & (panel.date=='2002-09-30')).any())
                self.assertEqual(audit['timing']['start_before_signal'],1)
                self.assertEqual(audit['timing']['rejected_by_date_guard'],1)
                self.assertEqual(audit['timing']['end_before_signal'],int(end=='2002-08-20'))

    def test_friday_start_before_saturday_month_end_is_valid_after_thursday_signal(self):
        scores,monthly=sample_inputs()
        bond=monthly.cusip=='B000'
        monthly.loc[bond & (monthly.date=='2002-08-31'),'sig_dt']=pd.Timestamp('2002-08-29')
        monthly.loc[bond & (monthly.date=='2002-09-30'),'dt_s']=pd.Timestamp('2002-08-30')
        panel,audit=prepare_ml_panel(scores,monthly)
        self.assertEqual(len(panel),93)
        self.assertEqual(audit['timing']['friday_before_weekend_month_end_retained_before_size_screen'],1)

    def test_same_day_without_reliable_times_is_excluded(self):
        scores,monthly=sample_inputs()
        row=(monthly.cusip=='B000') & (monthly.date=='2002-09-30')
        monthly.loc[row,'dt_s']=pd.Timestamp('2002-08-30')
        panel,audit=prepare_ml_panel(scores,monthly)
        self.assertEqual(len(panel),92)
        self.assertEqual(audit['timing']['start_same_day'],1)

    def test_return_must_finish_in_the_target_month_even_after_signal(self):
        scores,monthly=sample_inputs()
        bond=monthly.cusip=='B000'
        monthly.loc[bond & (monthly.date=='2002-08-31'),'sig_dt']=pd.Timestamp('2002-08-15')
        row=bond & (monthly.date=='2002-09-30')
        monthly.loc[row,'dt_s']=pd.Timestamp('2002-08-19')
        monthly.loc[row,'dt_e']=pd.Timestamp('2002-08-20')
        panel,audit=prepare_ml_panel(scores,monthly)
        self.assertEqual(len(panel),92)
        self.assertEqual(audit['timing']['end_on_or_before_formation_month_end'],1)

    def test_missing_exit_remains_in_formation_count(self):
        scores,monthly=sample_inputs()
        row=(monthly.cusip=='B000') & (monthly.date=='2002-09-30')
        monthly.loc[row,'dt_e']=pd.NaT
        panel,audit=prepare_ml_panel(scores,monthly)
        self.assertEqual(audit['timing']['formation_candidates'],93)
        self.assertEqual(audit['timing']['missing_end'],1)
        self.assertEqual(len(panel),92)

    def test_verify_rejects_a_cached_pre_signal_return(self):
        from reproduce import verify_return_dates
        panel,_=prepare_ml_panel(*sample_inputs())
        verify_return_dates(panel)
        panel.loc[0,'dt_s']=pd.Timestamp('2002-08-19')
        with self.assertRaisesRegex(ValueError,'Invalid return dates'):
            verify_return_dates(panel)

    def test_missing_month_is_not_bridged(self):
        scores,monthly=sample_inputs()
        monthly=monthly[monthly.date!=pd.Timestamp('2002-09-30')]
        panel,_=prepare_ml_panel(scores,monthly)
        self.assertEqual(set(panel.date),{pd.Timestamp('2002-11-30')})

    def test_missing_scores_are_dropped_and_future_raw_signal_rejected(self):
        scores,monthly=sample_inputs()
        scores.loc[(scores.bond_id=='B000') & (scores.formation_date=='2002-08-31'),'rating']=np.nan
        monthly.loc[(monthly.cusip=='B000') & (monthly.date=='2002-09-30'),'sig_dt']=pd.Timestamp('2002-10-01')
        panel,audit=prepare_ml_panel(scores,monthly)
        self.assertEqual(len(panel[panel.date=='2002-09-30']),30)
        self.assertEqual(len(panel[panel.date=='2002-10-31']),30)
        self.assertFalse(panel[CHARACTERISTICS].isna().any().any())

    def test_raw_spread_screen_uses_formation_month(self):
        scores,monthly=sample_inputs()
        monthly.loc[monthly.date=='2002-08-31','cs']=.001
        panel,_=prepare_ml_panel(scores,monthly)
        self.assertFalse(panel.date.eq(pd.Timestamp('2002-09-30')).any())
        self.assertTrue(panel.date.eq(pd.Timestamp('2002-10-31')).any())

    def test_bad_dates_scores_ratings_and_duplicates_are_rejected(self):
        scores,_=sample_inputs()
        for column,value in [('formation_date',pd.Timestamp('2002-08-30')),('duration',5.),('formation_rating',99)]:
            bad=scores.copy();bad.loc[0,column]=value
            with self.assertRaises(ValueError): validate_scores(bad)
        with self.assertRaises(ValueError): validate_scores(pd.concat([scores,scores.iloc[:1]]))

    def test_pickle_reader_rejects_arbitrary_globals(self):
        class Unwanted:
            def __reduce__(self): return eval,('2+2',)
        with self.assertRaises(pickle.UnpicklingError):
            DataFrameUnpickler(io.BytesIO(pickle.dumps(Unwanted()))).load()
        expected=pd.DataFrame({'a':[1.,2.]})
        actual=DataFrameUnpickler(io.BytesIO(pickle.dumps(expected))).load()
        pd.testing.assert_frame_equal(expected,actual)


if __name__=='__main__':
    unittest.main()
