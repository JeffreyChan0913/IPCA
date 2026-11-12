import unittest
import numpy as np
from author_als import author_als_step
from factor_sweep import batched_step,batched_fit


class FactorSweepChecks(unittest.TestCase):
    def test_batched_update_matches_reference_for_different_factor_counts(self):
        rng=np.random.default_rng(74)
        z=[rng.normal(size=(65,15)) for _ in range(18)]
        y=[rng.normal(size=65) for _ in z]
        moments=[dict(gram=a.T@a,cross=a.T@b,count=len(a),squared=float(b@b)) for a,b in zip(z,y)]
        gram=np.stack([m['gram'] for m in moments]);cross=np.stack([m['cross'] for m in moments])
        for k in [1,5,10]:
            initial=np.linalg.qr(rng.normal(size=(15,k)))[0]
            ref,rf=author_als_step(initial,moments)
            got,gf=batched_step(initial,gram,cross)
            for j,a in enumerate(z):np.testing.assert_allclose(a@got@gf[j],a@ref@rf[:,j],atol=2e-12)
            np.testing.assert_allclose(got.T@got,np.eye(k),atol=1e-12)

    def test_exact_rank_one_fit(self):
        rng=np.random.default_rng(5);gamma=np.linalg.qr(rng.normal(size=(6,1)))[0]
        z=[rng.normal(size=(80,6)) for _ in range(40)]
        fs=rng.normal(size=40);ys=[a@gamma[:,0]*f for a,f in zip(z,fs)]
        gram=np.stack([a.T@a for a in z]);cross=np.stack([a.T@b for a,b in zip(z,ys)])
        out=batched_fit(gram,cross,np.full(40,80),np.array([b@b for b in ys]),1,tolerance=1e-10)
        self.assertTrue(out['converged'])
        for j,a in enumerate(z):np.testing.assert_allclose(a@out['loadings']@out['factors'][j],ys[j],atol=1e-10)


if __name__=='__main__':unittest.main()
