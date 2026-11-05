import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import config
from core import connect
from repair_trace import clean_trace_event_scope
from ipca import formation_coverage


def event_records(changes):
    base=dict(feed='first',bond_id='A',execution_date=pd.Timestamp('2020-01-02'),
        execution_time='10:00:00',report_date=None,sequence='1',status='T',asof_cd=None,
        price=100.,volume_text='1000',uncapped_volume=1000.,original_sequence=None,
        original_report_date=None,original_execution_date=None,original_execution_time=None,
        original_price=None,original_volume_text=None,side='B',orig_side=None,
        spcl_trd_fl=None,sale_cndtn_cd=None,sale_cndtn2_cd=None,sub_prd_type='CORP',
        bond_sym_id='A',yield_rate=.05)
    records=[]
    for change in changes:
        record=base.copy()
        record.update(change)
        records.append(record)
    frame=pd.DataFrame(records).rename(columns={'yield_rate':'yield'})
    for column in ['report_date','original_report_date','original_execution_date','execution_date']:
        frame[column]=pd.to_datetime(frame[column])
    return frame


def clean_fixture(frame):
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        source=root/'events.parquet'
        frame.to_parquet(source,index=False)
        with patch.object(config,'PROCESSED',root),patch.object(config,'RESULTS',root):
            with connect(':memory:') as connection:
                output=clean_trace_event_scope(connection,[source])
        return pd.read_parquet(output)


class RepairTests(unittest.TestCase):
    def test_fork_quarantine_propagates_to_descendant_on_changed_date(self):
        frame=event_records([dict(),dict(sequence='2',status='W',original_sequence='1',price=101.),
            dict(sequence='3',status='W',original_sequence='1',price=102.),
            dict(sequence='4',status='W',original_sequence='2',price=103.,
                 execution_date=pd.Timestamp('2020-01-03'),original_execution_date=pd.Timestamp('2020-01-02')),
            dict(execution_date=pd.Timestamp('2020-01-04'),sequence='5')])
        result=clean_fixture(frame)
        self.assertEqual(result.sequence.tolist(),['5'])

    def test_forked_corrections_do_not_both_survive(self):
        frame=event_records([dict(),dict(sequence='2',status='W',original_sequence='1',price=101.),
            dict(sequence='3',status='W',original_sequence='1',price=102.),
            dict(execution_date=pd.Timestamp('2020-01-03'),sequence='4')])
        result=clean_fixture(frame)
        self.assertEqual(result.sequence.tolist(),['4'])

    def test_contradictory_known_report_dates_are_quarantined(self):
        frame=event_records([dict(report_date=pd.Timestamp('2020-01-02')),
            dict(feed='second',report_date=pd.Timestamp('2020-01-03'))])
        self.assertTrue(clean_fixture(frame).empty)

    def test_reversal_does_not_remove_another_trade_at_different_time(self):
        frame=event_records([dict(),dict(sequence='2',execution_time='11:00:00'),
            dict(sequence='3',asof_cd='R')])
        result=clean_fixture(frame)
        self.assertEqual(result.sequence.tolist(),['2'])

    def test_overlap_with_missing_report_date_is_not_double_counted(self):
        frame=event_records([dict(),dict(feed='second',report_date=pd.Timestamp('2020-01-02'))])
        self.assertEqual(len(clean_fixture(frame)),1)

    def test_history_screen_does_not_borrow_future_observations(self):
        observed=pd.DataFrame(dict(short_history=[False]*60+[True]*60,other=[True]*120))
        dates=pd.Series(['2002-01-31']*60+['2002-02-28']*60,name='date')
        result=formation_coverage(observed,dates,['short_history','other'])
        self.assertFalse(result.loc['2002-01-31','eligible'])
        self.assertTrue(result.loc['2002-02-28','eligible'])
        prefix=formation_coverage(observed.iloc[:60],dates.iloc[:60],['short_history','other'])
        self.assertEqual(result.loc['2002-01-31','eligible'],prefix.loc['2002-01-31','eligible'])

    def test_unknown_event_does_not_delete_other_days(self):
        frame=event_records([dict(),dict(sequence='2',status='C',original_sequence='missing'),
            dict(execution_date=pd.Timestamp('2020-01-03'),sequence='3')])
        result=clean_fixture(frame)
        self.assertEqual(result.execution_date.astype(str).tolist(),['2020-01-03'])

    def test_sequence_reuse_is_resolved_by_date_not_nearest_guess(self):
        frame=event_records([dict(),dict(execution_date=pd.Timestamp('2020-01-03')),
            dict(sequence='2',status='W',original_sequence='1',price=101.,asof_cd='A')])
        result=clean_fixture(frame).sort_values('execution_date')
        self.assertEqual(result.price.tolist(),[101.,100.])

    def test_chain_and_late_cancel_with_known_report_date(self):
        frame=event_records([dict(report_date=pd.Timestamp('2020-01-02')),
            dict(sequence='2',status='W',original_sequence='1',price=101.,report_date=pd.Timestamp('2020-01-02')),
            dict(sequence='3',status='W',original_sequence='2',price=102.,report_date=pd.Timestamp('2020-01-02')),
            dict(sequence='4',status='C',original_sequence='3',price=102.,report_date=pd.Timestamp('2020-01-06'),original_report_date=pd.Timestamp('2020-01-02'))])
        self.assertTrue(clean_fixture(frame).empty)

    def test_cancel_payload_mismatch_quarantines_day(self):
        frame=event_records([dict(),dict(sequence='2',status='C',original_sequence='1',price=99.)])
        self.assertTrue(clean_fixture(frame).empty)


if __name__=='__main__':
    unittest.main()
