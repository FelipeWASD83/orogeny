"""A quick numpy evaluator for the 2D part of the density function graph, used to look at terrain before running the
game. It follows Minecraft's maths for splines, clamps and noise octave weighting, but its Perlin noise is not the game's
(different random numbers), so it shows the same kind of terrain, not the same coordinates.
"""

import hashlib
import numpy as np

GRAD = np.array([[1, 1, 0], [-1, 1, 0], [1, -1, 0], [-1, -1, 0], [1, 0, 1], [-1, 0, 1], [1, 0, -1], [-1, 0, -1],
                 [0, 1, 1], [0, -1, 1], [0, 1, -1], [0, -1, -1], [1, 1, 0], [0, -1, 1], [-1, 1, 0], [0, -1, -1]],
                dtype=np.float64)


class Improved:
    def __init__(self, rng):
        self.xo, self.yo, self.zo = rng.random(3) * 256
        p = rng.permutation(256)
        self.p = np.concatenate([p, p]).astype(np.int64)

    def __call__(self, x, y, z):
        x = x + self.xo
        y = y + self.yo
        z = z + self.zo
        xi, yi, zi = np.floor(x), np.floor(y), np.floor(z)
        xf, yf, zf = x - xi, y - yi, z - zi
        xi = xi.astype(np.int64) & 255
        yi = yi.astype(np.int64) & 255
        zi = zi.astype(np.int64) & 255
        P = self.p

        def g(h, dx, dy, dz):
            gv = GRAD[h & 15]
            return gv[..., 0] * dx + gv[..., 1] * dy + gv[..., 2] * dz

        a = P[xi] + yi
        b = P[xi + 1] + yi
        aa, ab = P[a] + zi, P[a + 1] + zi
        ba, bb = P[b] + zi, P[b + 1] + zi
        u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
        v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)
        w = zf * zf * zf * (zf * (zf * 6 - 15) + 10)
        x1 = g(P[aa], xf, yf, zf) * (1 - u) + g(P[ba], xf - 1, yf, zf) * u
        x2 = g(P[ab], xf, yf - 1, zf) * (1 - u) + g(P[bb], xf - 1, yf - 1, zf) * u
        y1 = x1 * (1 - v) + x2 * v
        x3 = g(P[aa + 1], xf, yf, zf - 1) * (1 - u) + g(P[ba + 1], xf - 1, yf, zf - 1) * u
        x4 = g(P[ab + 1], xf, yf - 1, zf - 1) * (1 - u) + g(P[bb + 1], xf - 1, yf - 1, zf - 1) * u
        y2 = x3 * (1 - v) + x4 * v
        return y1 * (1 - w) + y2 * w


class Perlin:
    def __init__(self, rng, first_octave, amps):
        self.first = first_octave
        self.amps = amps
        self.octaves = [Improved(rng) if a != 0 else None for a in amps]
        n = len(amps)
        self.lowest_value = 2.0 ** (n - 1) / (2.0 ** n - 1)

    def __call__(self, x, y, z):
        total = 0.0
        f = 2.0 ** self.first
        vf = self.lowest_value
        for a, o in zip(self.amps, self.octaves):
            if o is not None:
                total = total + a * o(x * f, y * f, z * f) * vf
            f *= 2
            vf /= 2
        return total


class Normal:
    def __init__(self, name, seed, first_octave, amps):
        h = int.from_bytes(hashlib.md5(f"{seed}:{name}".encode()).digest()[:8], "little")
        rng = np.random.default_rng(h)
        self.a = Perlin(rng, first_octave, amps)
        self.b = Perlin(rng, first_octave, amps)
        nz = [i for i, a in enumerate(amps) if a != 0]
        span = nz[-1] - nz[0]
        self.factor = (1.0 / 6.0) / (0.1 * (1.0 + 1.0 / (span + 1)))

    def __call__(self, x, y, z):
        k = 1.0181268882175227
        return (self.a(x, y, z) + self.b(x * k, y * k, z * k)) * self.factor


class Sim:
    def __init__(self, files, noises, seed=1, config=None, vanilla_noises=None):
        self.files = files
        self.noise_defs = dict(noises)
        if vanilla_noises:
            self.noise_defs.update(vanilla_noises)
        self.seed = seed
        self.config = config or {"mountain_scale": 1.0, "range_frequency": 1.0}
        self.noises = {}
        self.cache = {}

    def noise(self, name):
        name = name.split(":", 1)[1] if name.startswith("orogeny:") else name
        if name not in self.noises:
            fo, amps = self.noise_defs[name]
            self.noises[name] = Normal(name, self.seed, fo, amps)
        return self.noises[name]

    def ref(self, name):
        ns, path = name.split(":", 1)
        return self.files[f"data/{ns}/worldgen/density_function/{path}.json"]

    def eval(self, df, x, z, y=0.0):
        """df: json value; x, z: arrays of the same shape."""
        if isinstance(df, (int, float)):
            return np.full_like(x, float(df), dtype=np.float64)
        if isinstance(df, str):
            # keyed by array identity; the entry keeps the arrays alive so their ids cannot be reused
            key = (df, id(x), id(z), float(y) if np.isscalar(y) else id(y))
            if key not in self.cache:
                self.cache[key] = (self.eval(self.ref(df), x, z, y), x, z)
            return self.cache[key][0]
        t = df["type"].split(":", 1)[1]
        E = lambda a: self.eval(a, x, z, y)
        if t == "add":
            return E(df["argument1"]) + E(df["argument2"])
        if t == "mul":
            return E(df["argument1"]) * E(df["argument2"])
        if t == "min":
            return np.minimum(E(df["argument1"]), E(df["argument2"]))
        if t == "max":
            return np.maximum(E(df["argument1"]), E(df["argument2"]))
        if t in ("flat_cache", "cache_2d", "cache_once", "interpolated", "blend_density", "column_cache", "shared"):
            return E(df["argument"])
        if t == "abs":
            return np.abs(E(df["argument"]))
        if t == "square":
            a = E(df["argument"])
            return a * a
        if t == "cube":
            a = E(df["argument"])
            return a * a * a
        if t == "squeeze":
            a = np.clip(E(df["argument"]), -1, 1)
            return a / 2 - a * a * a / 24
        if t == "clamp":
            return np.clip(E(df["input"]), df["min"], df["max"])
        if t == "noise":
            n = self.noise(df["noise"])
            return n(x * df["xz_scale"], y * df["y_scale"] + np.zeros_like(x), z * df["xz_scale"])
        if t == "shifted_noise":
            n = self.noise(df["noise"])
            return n(x * df["xz_scale"] + E(df["shift_x"]), y * df["y_scale"] + E(df["shift_y"]),
                     z * df["xz_scale"] + E(df["shift_z"]))
        if t == "config_value":
            return np.full_like(x, self.config[df["key"]], dtype=np.float64)
        if t == "config_noise":
            n = self.noise(df["noise"])
            s = df["xz_scale"] * self.config[df["scale_key"]]
            if "shift_x" in df:
                return n(x * s + E(df["shift_x"]), np.zeros_like(x), z * s + E(df["shift_z"]))
            return n(x * s, np.zeros_like(x), z * s)
        if t == "range_choice":
            i = E(df["input"])
            inside = (i >= df["min_inclusive"]) & (i < df["max_exclusive"])
            return np.where(inside, E(df["when_in_range"]), E(df["when_out_of_range"]))
        if t == "y_clamped_gradient":
            fy, ty = df["from_y"], df["to_y"]
            k = np.clip((y - fy) / (ty - fy), 0, 1)
            return np.full_like(x, df["from_value"] + k * (df["to_value"] - df["from_value"]), dtype=np.float64)
        if t == "spline":
            return self.spline(df["spline"], x, z, y)
        if t == "erosion":
            st = float(df.get("gradient_step", 4))
            inp = df["input"]
            gx = (self.eval(inp, x + st, z, y) - self.eval(inp, x - st, z, y)) / (2 * st)
            gz = (self.eval(inp, x, z + st, y) - self.eval(inp, x, z - st, y)) / (2 * st)
            return erosion(x, z, gx, gz, df["cell"], df.get("octaves", 5), df.get("gain", 0.5), df.get("lacunarity", 2.0),
                           df.get("slope_strength", 1.0), df.get("slope_cap", 1.0), df.get("branch_strength", 0.6))
        raise NotImplementedError(t)

    def spline(self, sp, x, z, y):
        if isinstance(sp, (int, float)):
            return np.full_like(x, float(sp), dtype=np.float64)
        c = self.eval(sp["coordinate"], x, z, y).astype(np.float32).astype(np.float64)
        pts = sp["points"]
        locs = np.array([p["location"] for p in pts])
        ders = np.array([p["derivative"] for p in pts])
        vals = [self.spline(p["value"], x, z, y) if isinstance(p["value"], dict) else
                np.full_like(x, float(p["value"]), dtype=np.float64) for p in pts]
        out = np.empty_like(x, dtype=np.float64)
        idx = np.searchsorted(locs, c, side="right") - 1
        below = idx < 0
        above = idx >= len(locs) - 1
        out[below] = (vals[0] + ders[0] * (c - locs[0]))[below]
        out[above] = (vals[-1] + ders[-1] * (c - locs[-1]))[above]
        for i in range(len(locs) - 1):
            m = idx == i
            if not m.any():
                continue
            x0, x1 = locs[i], locs[i + 1]
            tt = (c[m] - x0) / (x1 - x0)
            y0, y1 = vals[i][m], vals[i + 1][m]
            a = ders[i] * (x1 - x0) - (y1 - y0)
            b = -ders[i + 1] * (x1 - x0) + (y1 - y0)
            out[m] = y0 + tt * (y1 - y0) + tt * (1 - tt) * (a + tt * (b - a))
        return out


def _hash(ix, iz):
    m = 0xFFFFFFFF
    h = (ix.astype(np.int64) * 374761393 + iz.astype(np.int64) * 668265263) & m
    h = ((h ^ (h >> 13)) * 1274126177) & m
    h2 = ((h ^ (h >> 16)) * 2246822519) & m
    return (h & 0xFFFF) / 65535.0, (h2 & 0xFFFF) / 65535.0


def erosion(x, z, gx, gz, cell, octaves, gain, lac, slope_k, cap, branch_k):
    """Same maths as dev.orogeny.worldgen.Erosion."""
    g = np.hypot(gx, gz) + 1e-9
    k = np.minimum(g * slope_k, cap) / g
    dirx, dirz = gz * k, -gx * k
    h = np.zeros_like(x, dtype=np.float64); hdx = np.zeros_like(h); hdz = np.zeros_like(h)
    a, f, total = 0.5, 1.0, 0.0
    for _ in range(octaves):
        px, pz = x / cell * f, z / cell * f
        dx, dz = dirx + hdz * branch_k, dirz - hdx * branch_k
        ix, iz = np.floor(px), np.floor(pz)
        fx, fz = px - ix, pz - iz
        va = np.zeros_like(h); vdx = np.zeros_like(h); vdz = np.zeros_like(h); wt = np.zeros_like(h)
        for i in range(-2, 2):
            for j in range(-2, 2):
                hx, hz = _hash(ix - i, iz - j)
                ppx = fx + i - hx * 0.5
                ppz = fz + j - hz * 0.5
                w = np.maximum(np.exp(-(ppx * ppx + ppz * ppz) * 2.0) - np.exp(-4.5), 0.0)
                mag = (ppx * dx + ppz * dz) * 2 * np.pi
                va += np.cos(mag) * w
                vdx -= np.sin(mag) * dx * w
                vdz -= np.sin(mag) * dz * w
                wt += w
        h += va / wt * a
        hdx += vdx / wt * a * f
        hdz += vdz / wt * a * f
        total += a
        a *= gain
        f *= lac
    return h - total
