import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from features import CHARACTERISTICS
from paper import (check_calendar,evaluate_paper,input_audit,managed_predictions,
                   paper_metrics,prepare_paper_panel,validate_metadata,run_paper)
import paper_config as settings
import config
from ipca import fit_als,sufficient_statistics
from author_als import author_als_step,fit_author_als
from paper_benchmarks import rolling_factor_predictions


def simple_rows(bonds=('A',),dates=('1998-12-31','1999-01-31')):
    rows=[]
    for date in dates:
        for bond in bonds:
            row=dict.fromkeys(CHARACTERISTICS,1.)
            row.update(bond_id=bond,date=pd.Timestamp(date),credit_excess_return=.04,
                       duration=2.,spread=.02,rating=10.)
            rows.append(row)
    return pd.DataFrame(rows)


def synthetic_paper_input(profile='paper_text'):
    rng=np.random.default_rng(520)
    dates=pd.date_range('1998-12-31','2020-12-31',freq='M')
    frames=[]
    for date in dates:
        frame=pd.DataFrame(rng.normal(size=(60,len(CHARACTERISTICS))),columns=CHARACTERISTICS)
        frame['duration']=rng.uniform(1,10,len(frame))
        frame['spread']=rng.uniform(.005,.2,len(frame))
        frame['rating']=rng.integers(1,23,len(frame))
        frame['date']=date
        frame['bond_id']=[f'B{index:03}' for index in range(len(frame))]
        frame['credit_excess_return']=.01
        frames.append(frame)
    raw=pd.concat(frames,ignore_index=True)
    panel,_=prepare_paper_panel(raw,profile=profile)
    loadings=rng.normal(size=(30,5))*.001
    factors={date:rng.normal(size=5) for date in panel.date.unique()}
    target=np.array([values@loadings@factors[date] for values,date in
        zip(panel[settings.instruments(profile)].to_numpy(),panel.date)])
    lookup=pd.DataFrame(dict(bond_id=panel.bond_id,date=panel.date,value=target*panel.dts_scale))
    raw=raw.merge(lookup,on=['bond_id','date'],how='left',validate='1:1')
    raw['credit_excess_return']=raw.value.fillna(.01)
    return raw.drop(columns='value')


class PaperTests(unittest.TestCase):
    def test_missing_input_reports_selected_profile_without_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(config,'ROOT',root),patch.object(config,'RESULTS',root/'results'):
                report=run_paper(root/'absent.parquet',root/'absent.json',audit_only=True,profile='author_code')
                status=json.loads((root/'results'/'run_status.json').read_text())
            self.assertEqual(report['status'],'blocked')
            self.assertEqual(status['revision'],'author_code')

    def test_benchmark_uses_rolling_36_and_discards_estimated_intercept(self):
        dates=pd.date_range('1999-01-31',periods=40,freq='M')
        factors=pd.DataFrame(dict(date=dates,factor=np.arange(1,41,dtype=float)))
        panel=pd.DataFrame(dict(bond_id='A',date=dates,**{'return':10+2*factors.factor}))
        predictions=rolling_factor_predictions(panel,factors,['factor'])
        self.assertEqual(len(predictions),4)
        self.assertAlmostEqual(predictions.contemporaneous.iloc[0],2*37)
        self.assertAlmostEqual(predictions.forecast.iloc[-1],2*np.mean(np.arange(1,40)))

    def test_author_step_matches_observation_level_least_squares(self):
        rng=np.random.default_rng(34)
        loadings=np.linalg.qr(rng.normal(size=(30,5)))[0]
        moments=[]
        designs=[]
        targets=[]
        original_scores=[]
        features_by_month=[]
        for count in range(40,48):
            features=rng.normal(size=(count,30))
            target=rng.normal(size=count)
            score=np.linalg.lstsq(features@loadings,target,rcond=None)[0]
            moments.append(dict(gram=features.T@features,cross=features.T@target,
                squared=float(target@target),count=count))
            designs.append(np.einsum('nl,k->nlk',features,score).reshape(count,150))
            targets.append(target)
            original_scores.append(score)
            features_by_month.append(features)
        direct=np.linalg.lstsq(np.vstack(designs),np.concatenate(targets),rcond=None)[0].reshape(30,5)
        updated,scores=author_als_step(loadings,moments)
        for position,features in enumerate(features_by_month):
            np.testing.assert_allclose(features@updated@scores[:,position],features@direct@original_scores[position],atol=1e-8)
        np.testing.assert_allclose(updated.T@updated,np.eye(5),atol=1e-10)

    def test_author_profile_dts_and_spread_screen(self):
        raw=simple_rows(bonds=tuple(f'B{index}' for index in range(30)))
        raw.loc[raw.date.eq(pd.Timestamp('1998-12-31')),'spread']=.003
        paper,_=prepare_paper_panel(raw,end='1999-01-31')
        author,_=prepare_paper_panel(raw,end='1999-01-31',profile='author_code')
        self.assertTrue(paper.empty)
        self.assertEqual(len(author),30)
        raw.loc[raw.date.eq(pd.Timestamp('1998-12-31')),'spread']=.2
        author,_=prepare_paper_panel(raw,end='1999-01-31',profile='author_code')
        self.assertAlmostEqual(author.dts_scale.iloc[0],2*.2*4.25)

    def test_author_tied_rank_uses_actual_maximum_rank(self):
        raw=simple_rows(bonds=tuple(f'B{index:02}' for index in range(30)))
        raw.loc[raw.date.eq(pd.Timestamp('1998-12-31')),'coupon']=[1.]*10+[3.]*20
        author,_=prepare_paper_panel(raw,end='1999-01-31',profile='author_code')
        self.assertTrue(author.coupon.iloc[10:].eq(.5).all())
        self.assertEqual(settings.instruments('author_code')[-3:],['vix_beta','value_at_risk','constant'])

    def test_author_metric_minimum_and_weighting(self):
        dates=pd.date_range('2002-01-31',periods=40,freq='M')
        frames=[]
        for asset in range(7):
            count=36 if asset==6 else 40
            frame=pd.DataFrame(dict(bond_id=str(asset),date=dates[:count],
                **{'return':1.},contemporaneous=(-100. if asset==6 else (0. if asset==0 else 1.))))
            frames.append(frame)
        metrics=paper_metrics(pd.concat(frames,ignore_index=True),'author_code')
        self.assertAlmostEqual(metrics['time_series_r2'],5/6)
        self.assertAlmostEqual(metrics['relative_pricing_error'],1/6)

    def test_fixed_configuration(self):
        self.assertEqual(settings.INITIAL_TRAIN_MONTHS,36)
        self.assertEqual(settings.FACTORS,5)
        self.assertEqual(len(settings.INSTRUMENTS),30)
        self.assertEqual(settings.DTS_FLOOR,.25)
        self.assertFalse(settings.specification()['extra_history_screen'])

    def test_factor_identification_matches_paper_normalizations(self):
        panel,_=prepare_paper_panel(synthetic_paper_input())
        model=fit_als(sufficient_statistics(panel[panel.date<=pd.Timestamp('2001-12-31')],settings.INSTRUMENTS))
        loadings=model['loadings']
        factors=model['factors']
        np.testing.assert_allclose(loadings.T@loadings,np.eye(5),atol=1e-10)
        second=factors.T@factors/len(factors)
        np.testing.assert_allclose(second,np.diag(np.diag(second)),atol=1e-10)
        self.assertTrue((np.diff(np.diag(second))<=1e-12).all())
        self.assertTrue((factors.mean(axis=0)>=-1e-12).all())

    def test_scaling_uses_formation_values_and_floor(self):
        raw=simple_rows()
        raw.loc[0,['duration','spread']]=[2.,.20]
        raw.loc[1,['duration','spread']]=[20.,.01]
        panel,_=prepare_paper_panel(raw,end='1999-01-31')
        self.assertAlmostEqual(panel['return'].iloc[0],.1)
        raw.loc[0,['duration','spread']]=[2.,.02]
        panel,_=prepare_paper_panel(raw,end='1999-01-31')
        self.assertAlmostEqual(panel['return'].iloc[0],.16)

    def test_spread_and_duration_boundaries_are_inclusive(self):
        raw=simple_rows(bonds=('A','B','C','D','E','F'))
        previous=raw.date.eq(pd.Timestamp('1998-12-31'))
        raw.loc[previous,'spread']=[.005,.0049,.20,.2001,.02,.02]
        raw.loc[previous,'duration']=[2.,2.,2.,2.,.2499,.25]
        panel,_=prepare_paper_panel(raw,end='1999-01-31')
        self.assertEqual(sorted(panel.bond_id),['A','C','F'])

    def test_missing_formation_characteristic_is_dropped_not_filled(self):
        raw=simple_rows(bonds=('A','B'))
        raw.loc[(raw.bond_id=='A') & raw.date.eq(pd.Timestamp('1998-12-31')),'vix_beta']=np.nan
        panel,audit=prepare_paper_panel(raw,end='1999-01-31')
        self.assertEqual(panel.bond_id.tolist(),['B'])
        self.assertEqual(audit['imputed_values'],0)

    def test_current_characteristic_is_not_used_for_current_return(self):
        raw=simple_rows()
        raw.loc[1,'vix_beta']=np.nan
        panel,_=prepare_paper_panel(raw,end='1999-01-31')
        self.assertEqual(len(panel),1)

    def test_no_calendar_gap_bridge(self):
        raw=simple_rows(dates=('1998-12-31','1999-02-28'))
        panel,_=prepare_paper_panel(raw,end='1999-02-28')
        self.assertTrue(panel.empty)
        with self.assertRaisesRegex(ValueError,'calendar'):
            check_calendar(pd.DataFrame(dict(date=pd.to_datetime(['1999-01-31','1999-03-31']))),end='1999-03-31')

    def test_rank_ties_and_constant(self):
        raw=simple_rows(bonds=('A','B','C'))
        raw.loc[raw.date.eq(pd.Timestamp('1998-12-31')),'coupon']=[1.,1.,3.]
        panel,_=prepare_paper_panel(raw,end='1999-01-31')
        np.testing.assert_allclose(panel.coupon,[-.25,-.25,.5])
        self.assertTrue(panel.constant.eq(1).all())

    def test_metrics_use_paper_weighting_and_realized_factor_errors(self):
        frame=pd.DataFrame(dict(bond_id=['A','A','B'],date=pd.to_datetime(['2002-01-31','2002-02-28','2002-01-31']),
            **{'return':[1.,2.,4.]},contemporaneous=[.5,1.5,2.],forecast=[0.,0.,0.]))
        result=paper_metrics(frame)
        self.assertAlmostEqual(result['total_r2'],1-4.5/21)
        self.assertAlmostEqual(result['time_series_r2'],.85)
        self.assertAlmostEqual(result['cross_section_r2'],(.75+.9375)/2)
        self.assertAlmostEqual(result['relative_pricing_error'],4.25/18.25)
        self.assertEqual(result['supplemental_forecast_r2'],0.)

    def test_proxy_columns_do_not_satisfy_missing_paper_fields(self):
        frame=simple_rows().drop(columns='spread')
        frame['spread_proxy']=.02
        audit=input_audit(frame,{})
        self.assertFalse(audit['ready'])
        self.assertIn('spread',audit['missing_columns'])
        self.assertTrue(validate_metadata({}))

    def test_complete_case_input_reproduces_first_oos_after_36_months(self):
        raw=synthetic_paper_input()
        panel,audit=prepare_paper_panel(raw)
        check_calendar(panel)
        self.assertEqual(audit['retained_months'],264)
        self.assertEqual(len(settings.INSTRUMENTS),30)
        prefix=panel[panel.date<=pd.Timestamp('2002-01-31')]
        with tempfile.TemporaryDirectory() as directory:
            result=evaluate_paper(prefix,Path(directory))
            self.assertEqual(result['first_oos_month'],'2002-01-31 00:00:00')
            self.assertEqual(result['individual_bonds']['months'],1)
            self.assertGreater(result['individual_bonds']['total_r2'],.9999)
            predictions=pd.read_parquet(Path(directory)/'paper_predictions.parquet')
            managed=managed_predictions(prefix,predictions)
            self.assertEqual(managed.bond_id.nunique(),30)
            cached=evaluate_paper(prefix,Path(directory))
            self.assertEqual(cached['individual_bonds']['total_r2'],result['individual_bonds']['total_r2'])


if __name__=='__main__':
    unittest.main()
