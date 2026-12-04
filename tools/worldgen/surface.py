"""Surface rule builders and Orogeny's rules: snow line, bare rock with strata on steep ground, scree at the foot of
slopes, vegetation soil only where the ground is flat enough. Vanilla's own overworld rule runs after ours as the
fallback, so vanilla biomes keep their vanilla surfaces (badlands bands, deserts, swamps and so on)."""

NS = "orogeny"


def cond(c, r):
    return {"type": "minecraft:condition", "if_true": c, "then_run": r}


def seq(*rules):
    return {"type": "minecraft:sequence", "sequence": list(rules)}


def block(name, **props):
    state = {"Name": name if ":" in name else f"minecraft:{name}"}
    if props:
        state["Properties"] = {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in props.items()}
    return {"type": "minecraft:block", "result_state": state}


def state(name, **props):
    s = {"Name": name if ":" in name else f"minecraft:{name}"}
    if props:
        s["Properties"] = {k: str(v) for k, v in props.items()}
    return s


def biome_is(*ids):
    return {"type": "minecraft:biome", "biome_is": list(ids)}


def stone_depth(offset, floor=True, add_surface=False, secondary=0):
    return {"type": "minecraft:stone_depth", "offset": offset, "add_surface_depth": add_surface,
            "secondary_depth_range": secondary, "surface_type": "floor" if floor else "ceiling"}


ON_FLOOR = stone_depth(0)
UNDER_FLOOR = stone_depth(0, add_surface=True)


def y_above(y, mult=0, add_stone=False):
    return {"type": "minecraft:y_above", "anchor": {"absolute": int(y)}, "surface_depth_multiplier": mult,
            "add_stone_depth": add_stone}


def water(offset=-1, mult=0, add_stone=False):
    return {"type": "minecraft:water", "offset": offset, "surface_depth_multiplier": mult, "add_stone_depth": add_stone}


def noise_in(noise, lo, hi=1e9):
    return {"type": "minecraft:noise_threshold", "noise": noise, "min_threshold": lo, "max_threshold": hi}


def NOT(c):
    return {"type": "minecraft:not", "invert": c}


def slope(mode, radius, rise):
    return {"type": f"{NS}:slope", "mode": mode, "radius": radius, "min_rise": rise}


def strata(name):
    layers, dip = STRATA[name]
    return {"type": f"{NS}:strata", "layers": [{"state": state(b), "thickness": t} for b, t in layers],
            "noise": f"{NS}:strata_warp", "warp": 9.0, "dip_x": dip[0], "dip_z": dip[1]}


# rock layer palettes (block, thickness) and a slight dip so the bands are not perfectly level
STRATA = {
    "alpine": ([("stone", 7), ("andesite", 4), ("stone", 5), ("tuff", 2), ("stone", 3), ("calcite", 1), ("stone", 6),
                ("andesite", 2), ("cobblestone", 1)], (0.04, 0.015)),
    "granite": ([("stone", 6), ("granite", 3), ("stone", 4), ("granite", 1), ("andesite", 3), ("stone", 5)],
                (0.02, -0.03)),
    "dark": ([("stone", 5), ("tuff", 3), ("deepslate", 2), ("stone", 4), ("andesite", 3), ("tuff", 1), ("stone", 3)],
             (-0.03, 0.02)),
    "pale": ([("stone", 4), ("calcite", 2), ("diorite", 2), ("stone", 3), ("calcite", 1), ("andesite", 2),
              ("stone", 4)], (0.03, 0.03)),
    "volcanic": ([("basalt", 3), ("tuff", 2), ("blackstone", 2), ("smooth_basalt", 3), ("tuff", 1), ("basalt", 2)],
                 (0.0, 0.05)),
}

CLIFF = slope("steep", 3, 6)     # about 63 degrees and up: bare rock, deep
STEEP = slope("steep", 3, 4)     # about 53 degrees: rock surface
FOOT = slope("below", 6, 7)      # something 7 blocks higher within 6: scree collects here

PATCH = "minecraft:surface"      # vanilla's surface noise, about -1..1
PATCH2 = f"{NS}:surface_patch"


def mountain_rule(b, elev_ref):
    """Rule for one Orogeny biome spec (see biomes.py)."""
    sea = 63
    rock = strata(b["rock"])
    top = b["top"]
    snow_y = None if b.get("snow") is None else sea + b["snow"] * elev_ref

    floor_rules = []
    # snow above the snow line (ragged by the surface depth noise), except on cliffs
    if snow_y is not None:
        snow = seq(cond(noise_in("minecraft:powder_snow", 0.45, 0.58), block("powder_snow")),
                   block("snow_block"))
        if b.get("ice"):
            snow = seq(cond(noise_in("minecraft:packed_ice", 0.0, 0.2), block("packed_ice")),
                       cond(noise_in("minecraft:ice", 0.0, 0.025), block("blue_ice")), snow)
        floor_rules.append(cond(y_above(snow_y, 8), cond(NOT(STEEP), snow)))
    floor_rules.append(cond(STEEP, rock))
    talus = b.get("talus")
    if talus:
        floor_rules.append(cond(FOOT, seq(cond(noise_in(PATCH2, -0.1, 0.35), block(talus[0])), block(talus[1]))))
    # under water (tarns, rivers): gravel, a little clay
    floor_rules.append(cond(NOT(water(-1, 0)), seq(cond(noise_in(PATCH2, 0.5), block("clay")), block("gravel"))))
    floor_rules.append(top_rule(top))

    under_rules = [cond(STEEP, rock)]
    sub = b.get("subsoil", "dirt")
    under_rules.append(block(sub))

    bid = biome_is(f"{NS}:{b['id']}")
    surface = cond(bid, seq(cond(ON_FLOOR, seq(*floor_rules)), cond(UNDER_FLOOR, seq(*under_rules))))
    # cliff faces belong to the column on top of the cliff, many blocks below its own surface: banded rock deep
    # enough to cover the exposed face, and a shallower banded layer on merely steep ground
    # cheap tests first (depth is per block but trivial, the slope is cached per column), the biome lookup last
    faces = seq(cond(CLIFF, cond(bid, rock)), cond(stone_depth(14), cond(STEEP, cond(bid, rock))))
    return surface, faces


def top_rule(top):
    """top: list of (block, noise_lo, noise_hi) patches checked in order; the last entry is the default."""
    rules = []
    for entry in top[:-1]:
        name, lo, hi = entry
        rules.append(cond(noise_in(PATCH, lo, hi), block(name, snowy=False) if name in SNOWY else block(name)))
    last = top[-1][0]
    rules.append(block(last, snowy=False) if last in SNOWY else block(last))
    return seq(*rules)


SNOWY = {"grass_block", "podzol", "mycelium"}


def bandlands_rule(biome_id):
    """Canyon walls and floors: vanilla's terracotta bands on the walls, red sand on the floor."""
    bid = biome_is(f"{NS}:{biome_id}")
    bands = {"type": "minecraft:bandlands"}
    surface = cond(bid, seq(
        cond(ON_FLOOR, seq(cond(STEEP, bands), cond(NOT(water(-1, 0)), block("red_sand")),
                           cond(noise_in(PATCH, -0.3, 0.2), block("coarse_dirt")), block("red_sand"))),
        cond(UNDER_FLOOR, seq(cond(STEEP, bands), block("red_sandstone")))))
    faces = seq(cond(STEEP, cond(bid, bands)), cond(stone_depth(12), cond(bid, bands)))
    return surface, faces


def build(specs, elev_ref, vanilla_rule):
    """specs: list of biome specs. Returns the full surface rule for one world height."""
    surfaces, faces = [], []
    for b in specs:
        sf, fc = bandlands_rule(b["id"]) if b.get("surface") == "bandlands" else mountain_rule(b, elev_ref)
        surfaces.append(sf)
        faces.append(fc)
    # soil and snow only at and above the preliminary surface, like vanilla's biome rules; the banded cliff faces
    # reach further down, so they are outside that check
    # (kept above y 50 so the deepslate layer and deep caves stay vanilla)
    return seq(cond({"type": "minecraft:above_preliminary_surface"}, seq(*surfaces)),
               cond(y_above(50), cond(stone_depth(40), seq(*faces))), vanilla_rule)
