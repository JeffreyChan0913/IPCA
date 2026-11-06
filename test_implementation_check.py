import unittest

import numpy as np
import pandas as pd

from author_als import author_als_step
from check_replication import matrix_metrics,observation_step,rerank
from ipca import sufficient_statistics
from paper import paper_metrics


class ImplementationChecks(unittest.TestCase):
    def test_float32_returns_use_float64_metric_accumulation(self):
        rng=np.random.default_rng(19)
        frame=pd.DataFrame(dict(bond_id=np.repeat(np.arange(60),50),
            date=np.tile(pd.date_range('2001-01-31',periods=50,freq='M'),60),
            **{'return':rng.normal(.01,.05,3000).astype('float32')},
            contemporaneous=rng.normal(.01,.02,3000)))
        expected=matrix_metrics(frame)
        actual=paper_metrics(frame,'author_code')
        for name,value in expected.items():self.assertAlmostEqual(value,actual[name],places=13)

    def test_independent_matrix_metrics_on_unbalanced_panel(self):
        rng=np.random.default_rng(1)
        rows=[]
        for i in range(20):
            for date in pd.date_range('2001-01-31',periods=50 if i>2 else 30,freq='M'):
                value=rng.normal(.01,.02)
                rows.append(dict(bond_id=str(i),date=date,**{'return':value},contemporaneous=.8*value+.001))
        frame=pd.DataFrame(rows)
        direct=matrix_metrics(frame);production=paper_metrics(frame,'author_code')
        for name,value in direct.items():self.assertAlmostEqual(value,production[name],places=13)

    def test_independent_pooled_observation_update(self):
        rng=np.random.default_rng(12)
        frames=[]
        for date in pd.date_range('2001-01-31',periods=8,freq='M'):
            z=rng.normal(size=(45,10))
            f=pd.DataFrame(z,columns=[f'z{i}' for i in range(10)])
            f['date']=date;f['return']=rng.normal(size=len(f));frames.append(f)
        frame=pd.concat(frames)
        columns=[f'z{i}' for i in range(10)]
        blocks=[(g[columns].to_numpy(),g['return'].to_numpy()) for _,g in frame.groupby('date')]
        initial=np.linalg.qr(rng.normal(size=(10,5)))[0]
        a,fa=author_als_step(initial,sufficient_statistics(frame,columns))
        b,fb=observation_step(initial,blocks)
        for j,(z,y) in enumerate(blocks):np.testing.assert_allclose(z@a@fa[:,j],z@b@fb[j],atol=1e-10)

    def test_controlled_ranks_have_same_scale_and_preserve_ties(self):
        frame=pd.DataFrame(dict(bond_id=list('ABCD'),date=pd.Timestamp('2001-01-31'),x=[5.,5.,10.,20.]))
        result=rerank(frame,['x'])
        np.testing.assert_allclose(result.x,[-1/3,-1/3,1/6,.5])
        self.assertTrue(result.constant.eq(1).all())


if __name__=='__main__':unittest.main()
