#!/usr/bin/env python3
"""Toy GPTQ vs round-to-nearest on one linear layer (numpy only).

Builds a layer W (rows x cols) and correlated calibration inputs X, quantizes W
to `bits` with per-row asymmetric min-max grids, and reports the layer output
error ||WX - QX||^2 / ||WX||^2 for RTN and for GPTQ (Algorithm 1 of
Frantar et al. 2022: damped Hessian, Cholesky of the inverse, lazy blocks).

    python3 gptq_toy.py               # 4-bit and 3-bit, default sizes
    python3 gptq_toy.py --bits 2 --corr 0.0
"""
import argparse
import numpy as np


def grid(w_row, bits):
    """Per-row asymmetric min-max grid: returns (scale, zero)."""
    lo, hi = min(w_row.min(), 0.0), max(w_row.max(), 0.0)
    scale = (hi - lo) / (2 ** bits - 1) or 1.0
    zero = np.round(-lo / scale)
    return scale, zero


def quant(x, scale, zero, bits):
    q = np.clip(np.round(x / scale) + zero, 0, 2 ** bits - 1)
    return scale * (q - zero)


def rtn(W, bits):
    Q = np.empty_like(W)
    for r in range(W.shape[0]):
        s, z = grid(W[r], bits)
        Q[r] = quant(W[r], s, z, bits)
    return Q


def gptq(W, X, bits, block=128, damp=0.01):
    W = W.copy()
    rows, cols = W.shape
    H = 2 * X @ X.T
    H += damp * np.mean(np.diag(H)) * np.eye(cols)        # 1% of mean diagonal
    Hinv = np.linalg.cholesky(np.linalg.inv(H)).T          # upper Cholesky factor of H^-1
    scales = [grid(W[r], bits) for r in range(rows)]       # grid fixed from the original weights
    S = np.array([s for s, _ in scales])[:, None]
    Z = np.array([z for _, z in scales])[:, None]
    Q = np.zeros_like(W)
    for i in range(0, cols, block):
        j2 = min(i + block, cols)
        W1 = W[:, i:j2].copy()
        E = np.zeros_like(W1)
        Hb = Hinv[i:j2, i:j2]
        for j in range(j2 - i):
            w = W1[:, j:j + 1]
            q = quant(w, S, Z, bits)
            Q[:, i + j] = q[:, 0]
            err = (w - q) / Hb[j, j]
            W1[:, j:] -= err @ Hb[j:j + 1, j:]               # fold error into the rest of the block
            E[:, j] = err[:, 0]
        W[:, j2:] -= E @ Hinv[i:j2, j2:]                       # one lazy update for all later columns
    return Q


def rel_err(W, Q, X):
    return np.sum(((W - Q) @ X) ** 2) / np.sum((W @ X) ** 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=256)
    ap.add_argument("--cols", type=int, default=512)
    ap.add_argument("--tokens", type=int, default=4096)
    ap.add_argument("--bits", type=int, nargs="*", default=[4, 3])
    ap.add_argument("--corr", type=float, default=0.9, help="AR(1) correlation between input features")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    W = rng.standard_normal((a.rows, a.cols)) / np.sqrt(a.cols)
    # correlated features plus a few outlier channels, like real LLM activations
    Z = rng.standard_normal((a.cols, a.tokens))
    X = np.empty_like(Z)
    X[0] = Z[0]
    for k in range(1, a.cols):
        X[k] = a.corr * X[k - 1] + np.sqrt(1 - a.corr ** 2) * Z[k]
    X[rng.choice(a.cols, 4, replace=False)] *= 20
    for b in a.bits:
        e_rtn, e_gptq = rel_err(W, rtn(W, b), X), rel_err(W, gptq(W, X, b), X)
        print(f"{b}-bit  RTN rel. output error {e_rtn:.4f}   GPTQ {e_gptq:.4f}   ratio {e_rtn / e_gptq:.1f}x")


if __name__ == "__main__":
    main()
