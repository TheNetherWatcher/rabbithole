"""Tiny CPU replica of the 3DGS tile rasterizer (forward pass only).

Random projected Gaussians -> tile binning -> 64-bit key sort -> per-tile
front-to-back blending with the reference CUDA thresholds. Prints the numbers
the dive talks about: duplication factor, sort size, Gaussians actually blended
per pixel, and how tile size changes the work.
"""
import numpy as np

W = H = 256
ALPHA_MIN, ALPHA_MAX, T_STOP = 1 / 255, 0.99, 1e-4   # forward.cu constants


def make_scene(n, seed=0):
    rng = np.random.default_rng(seed)
    mean = rng.uniform(0, [W, H], size=(n, 2))
    depth = rng.uniform(1.0, 50.0, size=n)
    # anisotropic 2D covariance: random axes, scales 1..12 px, plus 0.3 low-pass
    s = rng.uniform(1.0, 12.0, size=(n, 2)) ** 1.0
    th = rng.uniform(0, np.pi, size=n)
    c, si = np.cos(th), np.sin(th)
    R = np.stack([np.stack([c, -si], -1), np.stack([si, c], -1)], -2)
    S = np.einsum('nij,nj->nij', R, s ** 2)
    cov = np.einsum('nij,nkj->nik', S, R) + 0.3 * np.eye(2)
    opac = rng.uniform(0.2, 0.95, size=n)
    color = rng.uniform(0, 1, size=(n, 3))
    return mean, depth, cov, opac, color


def preprocess(cov):
    a, b, c = cov[:, 0, 0], cov[:, 0, 1], cov[:, 1, 1]
    det = a * c - b * b
    conic = np.stack([c / det, -b / det, a / det], -1)
    mid = 0.5 * (a + c)
    lam = mid + np.sqrt(np.maximum(0.1, mid * mid - det))
    radius = np.ceil(3.0 * np.sqrt(lam))            # 3-sigma of the long axis
    return conic, radius


def bin_and_sort(mean, depth, radius, tile):
    tx, ty = W // tile, H // tile
    keys, vals = [], []
    for i in range(len(mean)):
        x0 = int(np.clip((mean[i, 0] - radius[i]) // tile, 0, tx))
        x1 = int(np.clip((mean[i, 0] + radius[i] + tile - 1) // tile, 0, tx))
        y0 = int(np.clip((mean[i, 1] - radius[i]) // tile, 0, ty))
        y1 = int(np.clip((mean[i, 1] + radius[i] + tile - 1) // tile, 0, ty))
        dbits = np.float32(depth[i]).view(np.uint32)  # positive floats sort as uints
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                keys.append((np.uint64(yy * tx + xx) << np.uint64(32)) | np.uint64(dbits))
                vals.append(i)
    keys = np.array(keys, dtype=np.uint64)
    vals = np.array(vals)
    order = np.argsort(keys, kind='stable')         # stands in for cub radix sort
    keys, vals = keys[order], vals[order]
    tile_id = (keys >> np.uint64(32)).astype(np.int64)
    ranges = np.zeros((tx * ty, 2), dtype=np.int64)
    starts = np.r_[0, np.nonzero(np.diff(tile_id))[0] + 1]
    ends = np.r_[starts[1:], len(tile_id)]
    ranges[tile_id[starts]] = np.stack([starts, ends], -1)
    return vals, ranges, tx, ty


def render(scene, tile):
    mean, depth, cov, opac, color = scene
    conic, radius = preprocess(cov)
    vals, ranges, tx, ty = bin_and_sort(mean, depth, radius, tile)
    img = np.zeros((H, W, 3))
    visited = np.zeros((H, W), dtype=np.int64)
    blended = np.zeros((H, W), dtype=np.int64)
    for t in range(tx * ty):
        lo, hi = ranges[t]
        ys, xs = np.mgrid[(t // tx) * tile:(t // tx + 1) * tile, (t % tx) * tile:(t % tx + 1) * tile]
        T = np.ones(ys.shape)
        C = np.zeros(ys.shape + (3,))
        done = np.zeros(ys.shape, dtype=bool)
        for g in vals[lo:hi]:
            if done.all():                          # __syncthreads_count(done) exit
                break
            dx, dy = mean[g, 0] - (xs + 0.5), mean[g, 1] - (ys + 0.5)
            power = -0.5 * (conic[g, 0] * dx * dx + conic[g, 2] * dy * dy) - conic[g, 1] * dx * dy
            alpha = np.minimum(ALPHA_MAX, opac[g] * np.exp(power))
            live = ~done
            visited[ys, xs] += live
            use = live & (power <= 0) & (alpha >= ALPHA_MIN)
            test_T = T * (1 - alpha)
            stop = use & (test_T < T_STOP)
            done |= stop
            use &= ~stop
            C += np.where(use[..., None], color[g] * (alpha * T)[..., None], 0)
            T = np.where(use, test_T, T)
            blended[ys, xs] += use
        img[ys, xs] = C + T[..., None] * 1.0      # white background
    return img, len(vals), visited, blended


if __name__ == '__main__':
    n = 4000
    scene = make_scene(n)
    for tile in (8, 16, 32):
        img, pairs, visited, blended = render(scene, tile)
        print(f"tile {tile:2d}px: {n} Gaussians -> {pairs:6d} sort pairs "
              f"({pairs / n:.1f}x duplication); per pixel: visited {visited.mean():5.1f}, "
              f"blended {blended.mean():4.1f}")
    img, *_ = render(scene, 16)
    with open('splat_sim.ppm', 'wb') as f:
        f.write(b'P6 %d %d 255\n' % (W, H))
        f.write((np.clip(img, 0, 1) * 255).astype(np.uint8).tobytes())
    print('wrote splat_sim.ppm (16px tiles)')
