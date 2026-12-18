import numpy as np
from scipy.optimize import minimize

def minimum_variance(covariance):
    cov=np.asarray(covariance,dtype=float)
    if cov.ndim!=2 or cov.shape[0]!=cov.shape[1] or not 1<=cov.shape[0]<=200:
        raise ValueError("invalid covariance shape")
    if not np.isfinite(cov).all() or not np.allclose(cov,cov.T) or np.linalg.eigvalsh(cov).min()<-1e-10:
        raise ValueError("covariance must be finite symmetric PSD")
    n=cov.shape[0]
    result=minimize(lambda w: float(w@cov@w),np.full(n,1/n),jac=lambda w:2*cov@w,
        bounds=[(0,1)]*n,constraints=[{"type":"eq","fun":lambda w:w.sum()-1,"jac":lambda w:np.ones(n)}],
        method="SLSQP",options={"ftol":1e-12,"maxiter":500})
    w=result.x
    if not result.success or not np.isfinite(w).all() or abs(w.sum()-1)>1e-7 or w.min()<-1e-8:
        raise RuntimeError("optimization did not converge to feasible weights")
    return w

def solve_linear(a,b):
    a,b=np.asarray(a,float),np.asarray(b,float)
    if not np.isfinite(a).all() or not np.isfinite(b).all(): raise ValueError("nonfinite input")
    x=np.linalg.solve(a,b)
    if not np.allclose(a@x,b): raise RuntimeError("residual verification failed")
    return x
