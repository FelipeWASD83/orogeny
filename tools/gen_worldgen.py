"""Writes every generated data file of the mod from the Python description in tools/worldgen.

  python tools/gen_worldgen.py

Outputs (all generated, overwritten on every run):
  src/main/resources/data/orogeny/worldgen/...        density functions, noises, noise settings, biomes, features
  src/main/resources/data/orogeny/dimension_type/...  one overworld dimension type per world height
  src/main/resources/data/{minecraft,c}/tags/worldgen/biome/...  biome tags (structures, mod compatibility)
  src/main/resources/assets/orogeny/lang/...          biome names
  src/main/resources/resourcepacks/{preset,replace}_<height>/...  the world presets, one pack per height
"""

import colorsys
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from worldgen import df as D, terrain, biomes as B, surface as S  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "src/main/resources"
REF = Path(__file__).parent / "vanilla_ref"
PACK_FORMAT = 48


def load(name):
    return json.loads((REF / name).read_text())


def sky_color(temperature):
    t = max(-1.0, min(1.0, temperature / 3.0))
    r, g, b = colorsys.hsv_to_rgb((0.62222224 - t * 0.05) % 1.0, 0.5 + t * 0.1, 1.0)
    return (int(r * 255) << 16) | (int(g * 255) << 8) | int(b * 255)


def biome_temperature(spec):
    """The game puts snow layers (and freezes water) where the biome temperature, minus 0.05 per 40 blocks above
    y 80, drops below 0.15. Mountain biomes get the temperature that puts that line on their own snow line (in the
    default 640 world), so forests and meadows below it stay green; fully frozen biomes keep their own value."""
    snow = spec.get("snow")
    if not snow:
        return spec["temperature"]
    v = terrain.VARIANTS[640]
    snow_y = terrain.SEA + snow * v["elev_ref"]
    return round(max(spec["temperature"], 0.15 + (snow_y - 80) * 0.05 / 40), 3)


def feature_order(vanilla_biomes):
    """One global order per step that every vanilla biome list follows (vanilla is consistent), with Orogeny's own
    features slotted in; every biome list is sorted by it, so the game's feature order check can never fail."""
    orders = []
    for step in range(B.STEPS):
        succ, first = {}, {}
        for b in vanilla_biomes.values():
            lst = b["features"][step] if step < len(b["features"]) else []
            for i, f in enumerate(lst):
                first.setdefault(f, len(first))
                succ.setdefault(f, set())
                if i + 1 < len(lst):
                    succ[f].add(lst[i + 1])
        indeg = {f: 0 for f in succ}
        for f, ss in succ.items():
            for t in ss:
                indeg[t] += 1
        ready = sorted([f for f, d in indeg.items() if d == 0], key=first.get)
        order = []
        while ready:
            f = ready.pop(0)
            order.append(f)
            for t in sorted(succ[f], key=first.get):
                indeg[t] -= 1
                if indeg[t] == 0:
                    ready.append(t)
            ready.sort(key=first.get)
        assert len(order) == len(succ), f"cycle in vanilla step {step}"
        orders.append(order)
    anchors = {1: "minecraft:lake_lava_surface", 2: "minecraft:forest_rock", 8: "minecraft:spring_water"}
    for name, (step, _, _) in B.FEATURES.items():
        fid = f"orogeny:{name}"
        order = orders[step]
        if step in anchors and anchors[step] in order:
            # after the anchor and after any Orogeny feature already placed there
            i = order.index(anchors[step]) + 1
            while i < len(order) and order[i].startswith("orogeny:"):
                i += 1
            order.insert(i, fid)
        else:
            order.append(fid)
    return [{f: i for i, f in enumerate(o)} for o in orders]


def biome_json(spec, vanilla_biomes, orders):
    analog = vanilla_biomes["minecraft:" + spec["analog"]]
    effects = dict(analog["effects"])
    effects.pop("grass_color_modifier", None)
    for k in ("grass_color", "foliage_color"):
        effects.pop(k, None)
    effects["sky_color"] = sky_color(spec["temperature"])
    for k, val in spec["colors"].items():
        effects[k] = val
    steps = []
    mountain_springs = spec["id"] in {"summit_glacier", "serrated_peaks", "alpine_tundra", "alpine_meadow",
                                      "scree_slopes", "subalpine_forest", "montane_forest", "cloud_forest",
                                      "glacial_valley", "fjord_coast", "canyon"}
    for step in range(B.STEPS):
        if step == 9:
            feats = set(spec["veg"])
        else:
            feats = set(analog["features"][step]) if step < len(analog["features"]) else set()
        feats |= set(spec["extra"].get(step, []))
        if step == 8 and mountain_springs:
            feats.add("orogeny:spring_water_high")
        # a vanilla feature no vanilla biome uses in this step goes to the end of the global order (still global)
        for f in sorted(f for f in feats if f not in orders[step]):
            orders[step][f] = len(orders[step])
        steps.append(sorted(feats, key=orders[step].get))
    return {
        "has_precipitation": spec["precipitation"],
        "temperature": biome_temperature(spec),
        "downfall": spec["downfall"],
        "effects": effects,
        "spawners": analog["spawners"],
        "spawn_costs": analog["spawn_costs"],
        "carvers": analog["carvers"],
        "features": steps,
    }


def write_json(path, value, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, separators=(",", ":")) if compact else json.dumps(value, indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")


def main():
    vanilla_biomes = load("biomes.json")
    vanilla_tags = load("biome_tags.json")
    router_parts = load("overworld_router_parts.json")
    vanilla_surface = load("overworld_surface_rule.json")
    dim_overworld = load("dimension_type_overworld.json")

    # clean what this script owns
    for d in (RES / "data/orogeny", RES / "data/minecraft", RES / "data/c", RES / "assets/orogeny/lang"):
        if d.exists():
            shutil.rmtree(d)
    for d in (RES / "resourcepacks").glob("*"):
        shutil.rmtree(d)

    p = D.Pack()
    shared = terrain.build_shared(p)
    routers = {h: terrain.build_variant(p, shared, h) for h in terrain.VARIANTS}

    data = RES / "data"
    for rel, value in p.files.items():
        write_json(RES / rel, value)

    # noise settings and dimension type per height
    specs = B.BIOMES
    param_list = B.parameter_list()
    for h, rt in routers.items():
        v = terrain.VARIANTS[h]
        router = dict(router_parts)
        router.update({
            "final_density": rt["final"], "initial_density_without_jaggedness": rt["initial"],
            "temperature": rt["temperature"], "vegetation": rt["vegetation"], "continents": rt["continents"],
            "erosion": rt["erosion"], "depth": rt["depth"], "ridges": rt["ridges"],
        })
        settings = {
            "sea_level": terrain.SEA, "disable_mob_generation": False, "aquifers_enabled": True,
            "ore_veins_enabled": True, "legacy_random_source": False,
            "default_block": {"Name": "minecraft:stone"},
            "default_fluid": {"Name": "minecraft:water", "Properties": {"level": "0"}},
            "noise": {"min_y": -64, "height": h, "size_horizontal": 1, "size_vertical": 2},
            "noise_router": router,
            "spawn_target": B.SPAWN_TARGET,
            "surface_rule": S.build(specs, v["elev_ref"], vanilla_surface),
        }
        write_json(data / f"orogeny/worldgen/noise_settings/overworld_{h}.json", settings, compact=True)
        dt = dict(dim_overworld)
        dt.update({"min_y": -64, "height": h, "logical_height": h})
        write_json(data / f"orogeny/dimension_type/overworld_{h}.json", dt)

        preset = {"dimensions": {
            "minecraft:overworld": {
                "type": f"orogeny:overworld_{h}",
                "generator": {"type": "minecraft:noise", "settings": f"orogeny:overworld_{h}",
                              "biome_source": {"type": "minecraft:multi_noise", "biomes": param_list}}},
            "minecraft:the_nether": {
                "type": "minecraft:the_nether",
                "generator": {"type": "minecraft:noise", "settings": "minecraft:nether",
                              "biome_source": {"type": "minecraft:multi_noise", "preset": "minecraft:nether"}}},
            "minecraft:the_end": {
                "type": "minecraft:the_end",
                "generator": {"type": "minecraft:noise", "settings": "minecraft:end",
                              "biome_source": {"type": "minecraft:the_end"}}},
        }}
        for kind in ("preset", "replace"):
            pack = RES / f"resourcepacks/{kind}_{h}"
            desc = (f"Orogeny world type, world height {h}" if kind == "preset"
                    else f"Orogeny as the Default world type, world height {h}")
            write_json(pack / "pack.mcmeta", {"pack": {"pack_format": PACK_FORMAT, "description": desc}})
            if kind == "preset":
                write_json(pack / "data/orogeny/worldgen/world_preset/orogeny.json", preset, compact=True)
                write_json(pack / "data/minecraft/tags/worldgen/world_preset/normal.json",
                           {"replace": False, "values": ["orogeny:orogeny"]})
            else:
                write_json(pack / "data/minecraft/worldgen/world_preset/normal.json", preset, compact=True)

    # features
    for name, (step, configured, placement) in B.FEATURES.items():
        if isinstance(configured, dict):
            write_json(data / f"orogeny/worldgen/configured_feature/{name}.json", configured)
            feature = f"orogeny:{name}"
        else:
            feature = configured
        write_json(data / f"orogeny/worldgen/placed_feature/{name}.json", {"feature": feature, "placement": placement})

    # biomes
    orders = feature_order(vanilla_biomes)
    for spec in specs:
        write_json(data / f"orogeny/worldgen/biome/{spec['id']}.json", biome_json(spec, vanilla_biomes, orders))

    # tags: everything the analog belongs to (minus water and coast tags), plus the spec's own
    tags = {}
    for spec in specs:
        bid = f"orogeny:{spec['id']}"
        analog = "minecraft:" + spec["analog"]
        for tag, members in vanilla_tags.items():
            if analog in members and tag not in B.SKIP_TAGS:
                tags.setdefault(tag, []).append(bid)
        for tag in spec["tags"]:
            tags.setdefault(tag, [])
            if bid not in tags[tag]:
                tags[tag].append(bid)
    for tag in ("minecraft:is_overworld", "c:is_overworld"):
        for spec in specs:
            bid = f"orogeny:{spec['id']}"
            tags.setdefault(tag, [])
            if bid not in tags[tag]:
                tags[tag].append(bid)
    for tag, members in tags.items():
        ns, path = tag.split(":", 1)
        write_json(data / f"{ns}/tags/worldgen/biome/{path}.json", {"replace": False, "values": sorted(members)})

    # names
    lang = RES / "assets/orogeny/lang"
    write_json(lang / "en_us.json", {f"biome.orogeny.{s['id']}": s["en"] for s in specs})
    write_json(lang / "pt_br.json", {f"biome.orogeny.{s['id']}": s["pt"] for s in specs})

    n_files = sum(1 for _ in (RES / "data").rglob("*.json"))
    print(f"wrote {n_files} data files, {len(param_list)} biome parameter entries, {len(tags)} biome tags")


if __name__ == "__main__":
    main()
