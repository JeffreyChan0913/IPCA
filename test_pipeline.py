import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import config
from core import connect
from etl import clean_trace
from features import calendar_momentum,cashflow_price,fixed_coupon_proxies
from ipca import sufficient_statistics,fit_als
from test_core import synthetic


class PipelineTests(unittest.TestCase):
    def test_moment_als_recovery(self):
        frame,columns=synthetic()
        result=fit_als(sufficient_statistics(frame,columns),tolerance=1e-8)
        self.assertLess(result['loss'],1e-8)

    def test_bond_price_inversion(self):
        maturity=np.array([1.,5.,10.])
        coupon=np.array([2.,4.,6.])
        expected=np.array([.03,.05,.07])
        price=cashflow_price(expected,maturity,coupon)
        actual,duration=fixed_coupon_proxies(price,maturity,coupon)
        np.testing.assert_allclose(actual,expected,atol=1e-8)
        self.assertTrue((duration>0).all())

    def test_momentum_calendar_gap(self):
        frame=pd.DataFrame(dict(bond_id=['A']*7,date=pd.to_datetime(['2020-01-31','2020-02-29','2020-03-31','2020-05-31','2020-06-30','2020-07-31','2020-08-31']),ret=[.01]*7))
        self.assertTrue(pd.isna(calendar_momentum(frame,'bond_id','ret').iloc[-1]))

    def test_correction_chain_cancel_reversal_and_ambiguity(self):
        base=dict(feed='test',bond_id='A',execution_date=pd.Timestamp('2020-01-02'),
                  report_date=pd.Timestamp('2020-01-02'),execution_time='10:00:00',
                  sequence='1',status='M',asof_cd=None,price=100.,volume_text='1000',
                  uncapped_volume=1000.,yield_rate=.05,original_sequence=None,
                  original_report_date=None,original_execution_date=None,
                  original_execution_time=None,original_price=None,original_volume_text=None,
                  spcl_trd_fl=None,sale_cndtn_cd=None,sale_cndtn2_cd=None,side='B',
                  orig_side=None,sub_prd_type='CORP',bond_sym_id='A')
        records=[]
        for changes in [dict(),dict(sequence='2',status='O',price=101.,original_sequence='1'),
                        dict(sequence='3',status='O',price=102.,original_sequence='2'),
                        dict(bond_id='B'),dict(bond_id='B',sequence='4',status='N',original_sequence='1'),
                        dict(bond_id='C'),dict(bond_id='C',sequence='5',asof_cd='R'),
                        dict(bond_id='D'),dict(bond_id='D',sequence='6',status='N',original_sequence='unknown'),
                        dict(bond_id='E'),dict(bond_id='E',sequence='7',status='O',original_sequence='1',asof_cd='A')]:
            record=base.copy()
            record.update(changes)
            records.append(record)
        frame=pd.DataFrame(records).rename(columns={'yield_rate':'yield'})
        duplicate=frame.copy()
        duplicate['feed']='overlapping_extract'
        frame=pd.concat([frame,duplicate],ignore_index=True)
        for column in ['original_report_date','original_execution_date']:
            frame[column]=pd.to_datetime(frame[column])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            path=root/'events.parquet'
            frame.to_parquet(path,index=False)
            with patch.object(config,'RESULTS',root),patch.object(config,'PROCESSED',root):
                with connect(':memory:') as connection:
                    output=clean_trace(connection,[path])
            cleaned=pd.read_parquet(output)
            self.assertEqual(cleaned.bond_id.tolist(),['A'])
            self.assertEqual(cleaned.price.iloc[0],102.)


if __name__=='__main__':
    unittest.main()
