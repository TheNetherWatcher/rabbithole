#!/usr/bin/env python3
"""The 3-weight worked example used in the mechanism section (grid step 0.5)."""
import numpy as np
np.set_printoptions(precision=3, suppress=True)
w = np.array([0.30, 0.30, -0.10])
H = np.array([[1.0, 0.9, 0.3], [0.9, 1.0, 0.4], [0.3, 0.4, 1.0]])  # 2XX^T, normalised: inputs 1&2 strongly correlated
q = lambda x: np.round(x / 0.5) * 0.5
loss = lambda d: d @ H @ d          # output error (w - w_hat)^T H (w - w_hat)
r = q(w); print("RTN       ", r, "loss", round(loss(w - r), 4))
Hinv = np.linalg.inv(H); U = np.linalg.cholesky(Hinv).T
print("H^-1\n", Hinv); print("U = chol(H^-1)^T\n", U)
cur = w.copy(); out = np.zeros(3)
for j in range(3):
    out[j] = q(cur[j]); err = (cur[j] - out[j]) / U[j, j]
    print(f"col {j}: w={cur[j]:.3f} -> {out[j]:.1f}, err/U_jj={err:.3f}, update", -err * U[j, j+1:])
    cur[j+1:] -= err * U[j, j+1:]
    print("   remaining weights now", cur)
print("GPTQ      ", out, "loss", round(loss(w - out), 4))
best = min(((a, b, c) for a in np.arange(-1, 1.01, .5) for b in np.arange(-1, 1.01, .5) for c in np.arange(-1, 1.01, .5)), key=lambda t: loss(w - np.array(t)))
print("brute best", best, "loss", round(loss(w - np.array(best)), 4))
