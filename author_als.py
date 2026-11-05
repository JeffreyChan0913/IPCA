import numpy as np


def author_als_step(loadings,moments):
    instruments,factors=loadings.shape
    scores=np.stack([np.linalg.solve(loadings.T@item['gram']@loadings,
                                    loadings.T@item['cross']) for item in moments],axis=1)
    numerator=np.zeros(instruments*factors)
    denominator=np.zeros((instruments*factors,instruments*factors))
    for item,score in zip(moments,scores.T):
        numerator+=np.kron(item['cross'],score)
        denominator+=np.kron(item['gram'],np.outer(score,score))
    updated=np.linalg.solve(denominator,numerator).reshape((factors,instruments),order='F').T
    upper=np.linalg.cholesky(updated.T@updated).T
    rotation,_,_=np.linalg.svd(upper@scores@scores.T@upper.T)
    updated=np.linalg.solve(upper.T,updated.T).T@rotation
    scores=rotation.T@upper@scores
    signs=np.where(scores.mean(axis=1)<0,-1.,1.)
    return updated*signs,scores*signs[:,None]


def fit_author_als(moments,factors=5,initial=None,previous_scores=None,tolerance=1e-4,max_iterations=2000):
    managed=np.stack([item['cross']/item['count'] for item in moments],axis=1)
    if initial is None:
        left,singular,right=np.linalg.svd(managed,full_matrices=False)
        loadings=left[:,:factors]
        old_scores=singular[:factors,None]*right[:factors]
    else:
        loadings=initial.copy()
        if previous_scores is None or len(previous_scores)+1!=len(moments):
            raise ValueError('Author warm start requires previous expanding-window factors')
        old_scores=np.vstack([previous_scores,previous_scores.mean(axis=0)]).T
    converged=False
    for iteration in range(max_iterations+1):
        updated,scores=author_als_step(loadings,moments)
        change=max(float(np.max(np.abs(updated-loadings))),float(np.max(np.abs(scores-old_scores))))
        loadings=updated
        old_scores=scores
        if change<=tolerance:
            converged=True
            break
    loss=sum(item['squared']-2*score@loadings.T@item['cross']+score@loadings.T@item['gram']@loadings@score
             for item,score in zip(moments,scores.T))
    return dict(loadings=loadings,factors=scores.T,loss=max(float(loss),0.),converged=converged,
        iterations=iteration+1,parameter_change=change)
