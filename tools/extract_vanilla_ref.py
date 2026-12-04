"""Copy the few vanilla 1.21.1 registry values the generator builds on (from a registry dump made by the eval harness
with dump=true in a vanilla run) into tools/vanilla_ref, so generating does not need a game run.

  python tools/extract_vanilla_ref.py runs/eval/vanilla/eval-out/registries
"""
import json
import sys
from pathlib import Path

src = Path(sys.argv[1])
out = Path(__file__).parent / "vanilla_ref"
out.mkdir(exist_ok=True)

ns = json.loads((src / "noise_settings/minecraft/overworld.json").read_text())
router = {k: ns["noise_router"][k] for k in ("barrier", "fluid_level_floodedness", "fluid_level_spread", "lava",
                                             "vein_toggle", "vein_ridged", "vein_gap")}
(out / "overworld_router_parts.json").write_text(json.dumps(router, indent=1))
(out / "overworld_surface_rule.json").write_text(json.dumps(ns["surface_rule"]))

biomes = {}
for f in sorted((src / "biome/minecraft").glob("*.json")):
    biomes["minecraft:" + f.stem] = json.loads(f.read_text())
(out / "biomes.json").write_text(json.dumps(biomes))
(out / "biome_tags.json").write_text((src / "biome_tags.json").read_text())
dt = json.loads((src / "dimension_type/minecraft/overworld.json").read_text())
(out / "dimension_type_overworld.json").write_text(json.dumps(dt, indent=1))
print("wrote", sorted(p.name for p in out.iterdir()))
