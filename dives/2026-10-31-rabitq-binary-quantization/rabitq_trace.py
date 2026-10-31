"""D=8 RaBitQ trace used in the mechanism section (seed 7). Run: python3 rabitq_trace.py"""
import numpy as np
rng = np.random.default_rng(7)
D = 8
Q, R = np.linalg.qr(rng.standard_normal((D, D))); P = Q * np.sign(np.diag(R))
c = np.round(rng.standard_normal(D) * 0.5, 2)
o_r = np.round(c + rng.standard_normal(D), 2)
q_r = np.round(o_r + 0.7 * rng.standard_normal(D), 2)
no, nq = np.linalg.norm(o_r - c), np.linalg.norm(q_r - c)
o, q = (o_r - c) / no, (q_r - c) / nq
bits = (P.T @ o > 0).astype(int)
x_bar = (2 * bits - 1) / np.sqrt(D); oo = (P @ x_bar) @ o           # stored: bits, no, oo
qp = P.T @ q; vl, vr = qp.min(), qp.max(); delta = (vr - vl) / 15
qbar = np.floor((qp - vl) / delta + rng.random(D)).astype(int)       # 4-bit randomized rounding
s = sum((1 << j) * int((((qbar >> j) & 1) & bits).sum()) for j in range(4))  # AND + popcount per bit-plane
ip = (2 / np.sqrt(D)) * (delta * s + vl * bits.sum()) - (1 / np.sqrt(D)) * (delta * qbar.sum() + D * vl)
est = ip / oo
print("bits", bits, "<o_bar,o>", round(oo, 3), "qbar", qbar, "sum", s)
print("est <o,q>", round(est, 3), "true", round(o @ q, 3))
print("dist2 est", round(no**2 + nq**2 - 2 * no * nq * est, 3), "true", round(((o_r - q_r)**2).sum(), 3))
print("half-width", round(1.9 * np.sqrt(1 - oo**2) / oo / np.sqrt(D - 1), 3))
