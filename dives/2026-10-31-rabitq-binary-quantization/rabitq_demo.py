"""RaBitQ in ~40 lines: sign codes after a random rotation, unbiased inner-product estimate.
Run: python3 rabitq_demo.py   (needs numpy)"""
import numpy as np

rng = np.random.default_rng(0)

def random_rotation(D):
    # QR of a Gaussian matrix, sign-fixed -> Haar-uniform orthogonal matrix
    Q, R = np.linalg.qr(rng.standard_normal((D, D)))
    return Q * np.sign(np.diag(R))

def encode(o, P):
    # o: unit vector. Code = signs of P^T o; x_bar has entries +-1/sqrt(D)
    D = len(o)
    bits = (P.T @ o) > 0
    x_bar = np.where(bits, 1.0, -1.0) / np.sqrt(D)
    o_bar = P @ x_bar
    return bits, o_bar, float(o_bar @ o)          # store bits + <o_bar, o>

def unit(v):
    return v / np.linalg.norm(v)

for D in (128, 256, 960, 1536):
    P = random_rotation(D)
    errs, naive, oo = [], [], []
    for _ in range(2000):
        o, q = unit(rng.standard_normal(D)), unit(rng.standard_normal(D))
        q = unit(q + 1.5 * o)                      # make q correlated with o (true <o,q> ~ 0.83)
        _, o_bar, ob_o = encode(o, P)
        true = o @ q
        est = (o_bar @ q) / ob_o                  # RaBitQ estimator
        errs.append(est - true)
        naive.append((o_bar @ q) - true)          # forgot to divide: biased
        oo.append(ob_o)
    errs, naive = np.array(errs), np.array(naive)
    print(f"D={D:5d}  <o_bar,o> mean={np.mean(oo):.3f}  "
          f"RaBitQ bias={errs.mean():+.4f} std={errs.std():.4f}  "
          f"naive bias={naive.mean():+.4f}  std*sqrt(D)={errs.std()*np.sqrt(D):.2f}")
