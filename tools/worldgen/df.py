"""Small builders for Minecraft density function JSON and a registry of what gets written.

Every builder returns the plain JSON value (dict, str reference or number). `Pack.define` stores a named density
function and returns its reference, so the graph is written as many small files that reference each other, the way
vanilla does it (and the way the in-game cache markers expect).
"""

NS = "orogeny"

Y_RANGE = 4000  # within the y_clamped_gradient codec limits (-4064..4062)


def ref(path):
    return f"{NS}:{path}"


def add(a, b):
    return {"type": "minecraft:add", "argument1": a, "argument2": b}


def mul(a, b):
    return {"type": "minecraft:mul", "argument1": a, "argument2": b}


def sub(a, b):
    return add(a, mul(-1.0, b))


def mn(a, b):
    return {"type": "minecraft:min", "argument1": a, "argument2": b}


def mx(a, b):
    return {"type": "minecraft:max", "argument1": a, "argument2": b}


def unary(kind, a):
    return {"type": f"minecraft:{kind}", "argument": a}


def absf(a):
    return unary("abs", a)


def square(a):
    return unary("square", a)


def cube(a):
    return unary("cube", a)


def squeeze(a):
    return unary("squeeze", a)


def flat_cache(a):
    return unary("flat_cache", a)


def cache_2d(a):
    return unary("cache_2d", a)


def cache_once(a):
    return unary("cache_once", a)


def interpolated(a):
    return unary("interpolated", a)


def blend_density(a):
    return unary("blend_density", a)


def clamp(a, lo, hi):
    return {"type": "minecraft:clamp", "input": a, "min": lo, "max": hi}


def noise(name, xz=1.0, y=0.0):
    return {"type": "minecraft:noise", "noise": name if ":" in name else ref(name), "xz_scale": xz, "y_scale": y}


def shifted(name, sx, sz, xz=1.0, y=0.0, sy=0.0):
    return {"type": "minecraft:shifted_noise", "noise": name if ":" in name else ref(name),
            "xz_scale": xz, "y_scale": y, "shift_x": sx, "shift_y": sy, "shift_z": sz}


def cfg(key):
    return {"type": f"{NS}:config_value", "key": key}


def cfg_noise(name, xz, key, sx=None, sz=None):
    d = {"type": f"{NS}:config_noise", "noise": name if ":" in name else ref(name), "xz_scale": xz, "scale_key": key}
    if sx is not None:
        d["shift_x"] = sx
        d["shift_z"] = sz
    return d


def erosion(inp, cell, octaves=5, gain=0.5, lacunarity=2.0, slope_strength=1.0, slope_cap=1.0, branch_strength=0.6,
            gradient_step=4):
    """Gully erosion filter (Java type orogeny:erosion): 0 on flats and crests, negative in gullies."""
    return {"type": f"{NS}:erosion", "input": inp, "cell": float(cell), "octaves": octaves, "gain": gain,
            "lacunarity": lacunarity, "slope_strength": slope_strength, "slope_cap": slope_cap,
            "branch_strength": branch_strength, "gradient_step": gradient_step}


def y_grad(from_y, to_y, from_v, to_v):
    return {"type": "minecraft:y_clamped_gradient", "from_y": from_y, "to_y": to_y,
            "from_value": from_v, "to_value": to_v}


def y_coord():
    """The block y itself (exact inside the codec's range)."""
    return y_grad(-Y_RANGE, Y_RANGE, float(-Y_RANGE), float(Y_RANGE))


def range_choice(inp, lo, hi, when_in, when_out):
    return {"type": "minecraft:range_choice", "input": inp, "min_inclusive": lo, "max_exclusive": hi,
            "when_in_range": when_in, "when_out_of_range": when_out}


def spline(coord, points):
    """points: [(location, value, derivative)] or [(location, value)]; value may be a nested spline dict
    (the inner {"coordinate", "points"} form, as returned by spline_inner)."""
    return {"type": "minecraft:spline", "spline": spline_inner(coord, points)}


def spline_inner(coord, points):
    pts = []
    for p in points:
        loc, val = p[0], p[1]
        der = p[2] if len(p) > 2 else 0.0
        pts.append({"location": float(loc), "value": val if isinstance(val, dict) else float(val),
                    "derivative": float(der)})
    return {"coordinate": coord, "points": pts}


def lerp(t, a, b):
    """a + t * (b - a)."""
    return add(a, mul(t, sub(b, a)))


def smooth_ramp(coord, x0, x1, v0=0.0, v1=1.0):
    """Smoothstep from v0 at x0 to v1 at x1 (a two point spline with flat ends)."""
    if x0 > x1:
        x0, x1, v0, v1 = x1, x0, v1, v0
    return spline(coord, [(x0, v0, 0.0), (x1, v1, 0.0)])


def linear_ramp(coord, x0, x1, v0=0.0, v1=1.0):
    slope = (v1 - v0) / (x1 - x0)
    return spline(coord, [(x0, v0, 0.0), (x0 + (x1 - x0) * 0.02, v0 + (v1 - v0) * 0.02, slope),
                          (x1 - (x1 - x0) * 0.02, v1 - (v1 - v0) * 0.02, slope), (x1, v1, 0.0)])


class Pack:
    """Collects the files of one data pack: {relative path: json value}."""

    def __init__(self):
        self.files = {}
        self.noises = {}

    def put(self, path, value):
        if path in self.files and self.files[path] != value:
            raise ValueError(f"conflicting definitions for {path}")
        self.files[path] = value

    def define(self, path, df):
        # every named function is wrapped in orogeny:shared, so the game walks it once however often it is referenced
        self.put(f"data/{NS}/worldgen/density_function/{path}.json", {"type": f"{NS}:shared", "argument": df})
        return ref(path)

    def noise(self, name, first_octave, amplitudes):
        self.noises[name] = (first_octave, amplitudes)
        self.put(f"data/{NS}/worldgen/noise/{name}.json",
                 {"firstOctave": first_octave, "amplitudes": [float(a) for a in amplitudes]})
        return ref(name)
