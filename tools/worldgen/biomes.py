"""Orogeny's biomes, their features, and the biome parameter table that places them (and vanilla biomes) by climate,
elevation and landform.

Biome parameters as the terrain writes them (see terrain.py):
  temperature   climate noise minus a lapse with elevation (high ground is colder)
  humidity      climate noise
  continentalness  < -0.16 open sea, -0.15 the shoreline band, -0.14..0 shallow sea, 0..0.03 islands,
                   0.03..0.12 coastal land, > 0.12 inland
  erosion       elevation: -0.2 at sea level to 1.0 at the reference height (below -0.2 only under deep dark regions)
  weirdness     landform with a sign for variants: |w| < 0.05 river channel, < 0.25 valley floor, < 0.6 slopes,
                above that crests and ridges
  depth         0 at the surface (measured from at most 80 blocks above sea), 1 about 96 blocks down
"""

NS = "orogeny"
STEPS = 11

# --- custom features ------------------------------------------------------------------------------------------------


def _count(n):
    if isinstance(n, int):
        return {"type": "minecraft:count", "count": n}
    return {"type": "minecraft:count", "count": {"type": "minecraft:weighted_list",
                                                  "distribution": [{"data": d, "weight": w} for d, w in n]}}


def _trees(features, default, count):
    configured = {"type": "minecraft:random_selector",
                  "config": {"features": [{"feature": f, "chance": c} for f, c in features], "default": default}}
    placement = [_count(count), {"type": "minecraft:in_square"},
                 {"type": "minecraft:surface_water_depth_filter", "max_water_depth": 0},
                 {"type": "minecraft:heightmap", "heightmap": "OCEAN_FLOOR"}, {"type": "minecraft:biome"}]
    return configured, placement


def _rare_tree(feature, chance):
    configured = {"type": "minecraft:random_selector", "config": {"features": [], "default": feature}}
    placement = [{"type": "minecraft:rarity_filter", "chance": chance}, {"type": "minecraft:in_square"},
                 {"type": "minecraft:surface_water_depth_filter", "max_water_depth": 0},
                 {"type": "minecraft:heightmap", "heightmap": "OCEAN_FLOOR"}, {"type": "minecraft:biome"}]
    return configured, placement


def _rock(block, count):
    return ({"type": "minecraft:forest_rock", "config": {"state": {"Name": f"minecraft:{block}"}}},
            [_count(count), {"type": "minecraft:in_square"}, {"type": "minecraft:heightmap", "heightmap": "MOTION_BLOCKING"},
             {"type": "minecraft:biome"}])


# feature id -> (generation step, configured feature json, placement list)
FEATURES = {
    "trees_subalpine": (9, *_trees([("minecraft:pine_checked", 0.4), ("minecraft:mega_spruce_checked", 0.05)],
                                   "minecraft:spruce_checked", [(8, 6), (10, 3), (13, 1)])),
    "trees_treeline": (9, *_trees([("minecraft:pine_checked", 0.5)], "minecraft:spruce_checked",
                                  [(0, 4), (1, 3), (2, 2), (3, 1)])),
    "trees_montane": (9, *_trees([("minecraft:spruce_checked", 0.4), ("minecraft:birch_checked", 0.25),
                                  ("minecraft:fancy_oak_checked", 0.08), ("minecraft:mega_spruce_checked", 0.06)],
                                 "minecraft:oak_checked", [(9, 6), (11, 3), (14, 1)])),
    "trees_cloud": (9, *_trees([("minecraft:mega_jungle_tree_checked", 0.12), ("minecraft:jungle_tree", 0.35),
                                ("minecraft:fancy_oak_checked", 0.15), ("minecraft:dark_oak_checked", 0.08)],
                               "minecraft:oak_checked", [(14, 6), (18, 3), (22, 1)])),
    "trees_moor": (9, *_trees([("minecraft:birch_checked", 0.35), ("minecraft:spruce_checked", 0.35)],
                              "minecraft:oak_checked", [(0, 6), (1, 3), (2, 1)])),
    "trees_shrubland": (9, *_trees([("minecraft:jungle_bush", 0.65), ("minecraft:acacia_checked", 0.1)],
                                   "minecraft:oak_checked", [(2, 4), (3, 4), (5, 2)])),
    "trees_steppe": (9, *_rare_tree("minecraft:spruce_checked", 7)),
    "trees_foothills": (9, *_trees([("minecraft:birch_checked", 0.25), ("minecraft:fancy_oak_checked", 0.15),
                                    ("minecraft:spruce_checked", 0.1)], "minecraft:oak_checked",
                                   [(1, 4), (3, 4), (5, 2)])),
    "trees_glacial_valley": (9, *_trees([("minecraft:pine_checked", 0.35), ("minecraft:birch_checked", 0.1)],
                                        "minecraft:spruce_checked", [(1, 4), (3, 4), (5, 2)])),
    "trees_highland_valley": (9, *_trees([("minecraft:birch_checked", 0.3), ("minecraft:spruce_checked", 0.25),
                                          ("minecraft:fancy_oak_checked", 0.1)], "minecraft:oak_checked",
                                         [(2, 4), (4, 4), (6, 2)])),
    "trees_fjord": (9, *_trees([("minecraft:pine_checked", 0.4)], "minecraft:spruce_checked",
                               [(2, 4), (5, 4), (7, 2)])),
    "trees_volcanic": (9, *_trees([("minecraft:acacia_checked", 0.4), ("minecraft:jungle_bush", 0.3)],
                                  "minecraft:oak_checked", [(0, 4), (1, 3), (2, 1)])),
    "boulders_stone": (2, *_rock("cobblestone", [(0, 3), (1, 2)])),
    "boulders_mossy": (2, *_rock("mossy_cobblestone", [(0, 2), (1, 2), (2, 1)])),
    "boulders_andesite": (2, *_rock("andesite", [(0, 3), (1, 2)])),
    # tarns: small lakes on flat ground high up (the lake feature gives up on slopes and edges by itself). A water lake
    # checks freezing with getBiome over origin + 0..15, and the biome zoom looks one quart further: from an origin
    # anywhere in the chunk that reaches two chunks away and crashes the feature step. Moving the origin 8 blocks back
    # keeps the lake and its biome checks inside the neighbouring chunks.
    "tarn": (1, {"type": "minecraft:lake", "config": {
        "fluid": {"type": "minecraft:simple_state_provider", "state": {"Name": "minecraft:water", "Properties": {"level": "0"}}},
        "barrier": {"type": "minecraft:simple_state_provider", "state": {"Name": "minecraft:stone"}}}},
        [{"type": "minecraft:rarity_filter", "chance": 5}, {"type": "minecraft:in_square"},
         {"type": "minecraft:random_offset", "xz_spread": -8, "y_spread": 0},
         {"type": "minecraft:heightmap", "heightmap": "WORLD_SURFACE_WG"}, {"type": "minecraft:biome"}]),
    # springs in the mountain walls (waterfalls), at heights vanilla's springs never reach
    "spring_water_high": (8, "minecraft:spring_water",
                          [_count(9), {"type": "minecraft:in_square"},
                           {"type": "minecraft:height_range", "height": {"type": "minecraft:uniform",
                                                                         "min_inclusive": {"absolute": 90},
                                                                         "max_inclusive": {"absolute": 620}}},
                           {"type": "minecraft:biome"}]),
}


def F(name):
    return f"{NS}:{name}"


V = "minecraft:"

# --- the biomes -----------------------------------------------------------------------------------------------------
# rock: strata palette; top: surface patches [(block, noise lo, noise hi)..., (default,)]; talus: (patch, default) at
# the foot of slopes; snow: snow line as a fraction of the reference elevation above sea (0 = everywhere not steep)

BIOMES = [
    dict(id="summit_glacier", en="Summit Glacier", pt="Geleira de Cume", analog="frozen_peaks",
         temperature=-0.8, downfall=0.9, precipitation=True,
         colors=dict(water_color=0x3FB6D6, water_fog_color=0x0E3F57),
         veg=[], extra={},
         rock="dark", top=[("snow_block",)], talus=("gravel", "snow_block"), snow=0.0, ice=True,
         tags=["minecraft:is_mountain", "c:is_mountain", "c:is_mountain/peak", "c:is_snowy", "c:is_icy", "c:is_cold",
               "c:is_cold/overworld"]),
    dict(id="serrated_peaks", en="Serrated Peaks", pt="Picos Serrilhados", analog="jagged_peaks",
         temperature=-0.6, downfall=0.85, precipitation=True,
         colors={}, veg=[], extra={},
         rock="alpine", top=[("stone", -0.2, 0.25), ("snow_block",)], talus=("gravel", "cobblestone"), snow=0.55,
         tags=["minecraft:is_mountain", "c:is_mountain", "c:is_mountain/peak", "c:is_snowy", "c:is_cold",
               "c:is_cold/overworld"]),
    dict(id="alpine_tundra", en="Alpine Tundra", pt="Tundra Alpina", analog="snowy_slopes",
         temperature=-0.2, downfall=0.5, precipitation=True,
         colors=dict(grass_color=0x8E9A5B, foliage_color=0x7A8A50),
         veg=[V + "glow_lichen", V + "patch_grass_taiga_2", V + "patch_berry_rare", F("trees_treeline")],
         extra={1: [F("tarn")], 2: [F("boulders_stone")]},
         rock="alpine", top=[("gravel", -0.95, -0.7), ("moss_block", 0.55, 0.7), ("coarse_dirt", -0.25, 0.0),
                             ("grass_block",)],
         talus=("gravel", "andesite"), snow=0.75,
         tags=["minecraft:is_mountain", "c:is_mountain", "c:is_mountain/slope", "c:is_cold", "c:is_cold/overworld",
               "c:is_sparse_vegetation", "c:is_sparse_vegetation/overworld"]),
    dict(id="alpine_meadow", en="Alpine Meadow", pt="Prado Alpino", analog="meadow",
         temperature=0.4, downfall=0.8, precipitation=True,
         colors=dict(grass_color=0x83BB5A),
         veg=[V + "glow_lichen", V + "patch_tall_grass_2", V + "patch_grass_plain", V + "flower_meadow",
              V + "trees_meadow"],
         extra={1: [F("tarn")], 2: [F("boulders_stone")]},
         rock="pale", top=[("coarse_dirt", -0.95, -0.82), ("grass_block",)], talus=("gravel", "cobblestone"),
         snow=0.85,
         tags=["minecraft:is_mountain", "c:is_mountain", "c:is_mountain/slope", "c:is_floral", "c:is_plateau"]),
    dict(id="scree_slopes", en="Scree Slopes", pt="Encostas de Cascalho", analog="stony_peaks",
         temperature=0.3, downfall=0.3, precipitation=True,
         colors={}, veg=[V + "glow_lichen", V + "patch_grass_badlands"], extra={2: [F("boulders_andesite")]},
         rock="granite", top=[("gravel", -0.4, 0.15), ("andesite", 0.15, 0.4), ("coarse_dirt", 0.6, 0.8), ("stone",)],
         talus=("gravel", "gravel"), snow=0.8, subsoil="gravel",
         tags=["minecraft:is_mountain", "c:is_mountain", "c:is_mountain/slope", "c:is_sparse_vegetation",
               "c:is_sparse_vegetation/overworld"]),
    dict(id="highland_steppe", en="Highland Steppe", pt="Estepe de Altitude", analog="windswept_hills",
         temperature=0.35, downfall=0.2, precipitation=True,
         colors=dict(grass_color=0xB5AF67, foliage_color=0x9FA05C),
         veg=[V + "patch_grass_savanna", V + "patch_dead_bush_2", V + "flower_plain", F("trees_steppe")],
         extra={2: [F("boulders_stone")]},
         rock="granite", top=[("coarse_dirt", -0.3, 0.05), ("gravel", 0.7, 0.8), ("grass_block",)],
         talus=("gravel", "coarse_dirt"), snow=0.85,
         tags=["minecraft:is_hill", "c:is_plateau", "c:is_dry", "c:is_dry/overworld", "c:is_sparse_vegetation",
               "c:is_sparse_vegetation/overworld", "minecraft:has_structure/village_plains"]),
    dict(id="subalpine_forest", en="Subalpine Forest", pt="Floresta Subalpina", analog="taiga",
         temperature=0.2, downfall=0.8, precipitation=True,
         colors=dict(grass_color=0x6E9C5A, foliage_color=0x4F7E4A),
         veg=[V + "patch_large_fern", V + "patch_grass_taiga_2", V + "brown_mushroom_taiga", V + "red_mushroom_taiga",
              V + "patch_berry_common", F("trees_subalpine")],
         extra={2: [F("boulders_mossy")]},
         rock="alpine", top=[("podzol", -0.1, 0.35), ("coarse_dirt", 0.75, 0.9), ("grass_block",)],
         talus=("gravel", "cobblestone"), snow=0.8,
         tags=["minecraft:is_mountain", "minecraft:is_taiga", "minecraft:is_forest", "c:is_mountain",
               "c:is_mountain/slope", "c:is_taiga", "c:is_forest", "c:is_tree/coniferous", "c:is_cold",
               "c:is_cold/overworld"]),
    dict(id="montane_forest", en="Montane Forest", pt="Floresta Montana", analog="forest",
         temperature=0.45, downfall=0.85, precipitation=True,
         colors=dict(grass_color=0x6CA94F, foliage_color=0x55913C),
         veg=[V + "patch_large_fern", V + "patch_grass_forest", V + "forest_flowers", V + "brown_mushroom_normal",
              V + "red_mushroom_normal", V + "patch_berry_common", F("trees_montane")],
         extra={2: [F("boulders_mossy")]},
         rock="granite", top=[("podzol", 0.3, 0.55), ("coarse_dirt", -0.9, -0.75), ("grass_block",)],
         talus=("gravel", "cobblestone"), snow=0.85,
         tags=["minecraft:is_mountain", "minecraft:is_forest", "c:is_mountain", "c:is_mountain/slope", "c:is_forest",
               "c:is_tree/coniferous", "c:is_tree/deciduous", "c:is_dense_vegetation",
               "c:is_dense_vegetation/overworld"]),
    dict(id="cloud_forest", en="Cloud Forest", pt="Floresta Nebular", analog="sparse_jungle",
         temperature=0.7, downfall=0.95, precipitation=True,
         colors=dict(fog_color=0xBFD0D8, grass_color=0x48B53E, foliage_color=0x3DA332, water_color=0x3D8E9C,
                     water_fog_color=0x0E3A44),
         veg=[V + "vines", V + "patch_grass_jungle", V + "patch_large_fern", V + "brown_mushroom_normal",
              V + "glow_lichen", F("trees_cloud")],
         extra={2: [F("boulders_mossy")]},
         rock="dark", top=[("moss_block", 0.1, 0.4), ("podzol", -0.6, -0.4), ("grass_block",)],
         talus=("mossy_cobblestone", "cobblestone"), snow=0.95, subsoil="dirt",
         tags=["minecraft:is_mountain", "minecraft:is_forest", "minecraft:is_jungle", "c:is_mountain",
               "c:is_mountain/slope", "c:is_jungle", "c:is_lush", "c:is_wet", "c:is_wet/overworld",
               "c:is_dense_vegetation", "c:is_dense_vegetation/overworld", "c:is_tree/jungle"]),
    dict(id="highland_moor", en="Highland Moor", pt="Charneca de Altitude", analog="plains",
         temperature=0.25, downfall=0.9, precipitation=True,
         colors=dict(grass_color=0x79935A, foliage_color=0x6C8A4E, fog_color=0xB7C4CC, water_color=0x3F5F6A,
                     water_fog_color=0x14252B),
         veg=[V + "patch_grass_taiga", V + "patch_large_fern", V + "brown_mushroom_taiga", V + "patch_berry_common",
              V + "flower_default", F("trees_moor")],
         extra={1: [F("tarn")], 2: [V + "forest_rock", F("boulders_stone")]},
         rock="dark", top=[("moss_block", 0.35, 0.6), ("coarse_dirt", -0.7, -0.5), ("podzol", -0.2, 0.0),
                           ("grass_block",)],
         talus=("mossy_cobblestone", "gravel"), snow=0.85,
         tags=["minecraft:is_hill", "c:is_wet", "c:is_wet/overworld", "c:is_plateau",
               "minecraft:has_structure/village_plains"]),
    dict(id="highland_shrubland", en="Highland Shrubland", pt="Matagal de Altitude", analog="savanna",
         temperature=0.75, downfall=0.35, precipitation=True,
         colors=dict(grass_color=0xA2AE58, foliage_color=0x8C9B45),
         veg=[V + "patch_grass_savanna", V + "flower_warm", V + "patch_berry_common", V + "patch_dead_bush_2",
              F("trees_shrubland")],
         extra={2: [F("boulders_andesite")]},
         rock="granite", top=[("coarse_dirt", -0.35, 0.0), ("grass_block",)], talus=("gravel", "coarse_dirt"),
         snow=0.9,
         tags=["minecraft:is_hill", "c:is_dry", "c:is_dry/overworld", "c:is_plateau",
               "minecraft:has_structure/village_savanna"]),
    dict(id="glacial_valley", en="Glacial Valley", pt="Vale Glacial", analog="taiga",
         temperature=0.15, downfall=0.75, precipitation=True,
         colors=dict(water_color=0x3FB6C8, water_fog_color=0x0D3B48, grass_color=0x75A35E),
         veg=[V + "patch_grass_taiga_2", V + "patch_tall_grass", V + "flower_default", V + "patch_berry_common",
              F("trees_glacial_valley")],
         extra={1: [F("tarn")], 2: [V + "forest_rock", F("boulders_stone")]},
         rock="alpine", top=[("gravel", -0.95, -0.85), ("podzol", 0.6, 0.75), ("grass_block",)],
         talus=("gravel", "cobblestone"), snow=0.8,
         tags=["minecraft:is_mountain", "minecraft:is_taiga", "c:is_mountain", "c:is_taiga", "c:is_cold",
               "c:is_cold/overworld", "minecraft:has_structure/village_taiga"]),
    dict(id="highland_valley", en="Highland Valley", pt="Vale Alto", analog="plains",
         temperature=0.55, downfall=0.7, precipitation=True,
         colors=dict(grass_color=0x7DB555),
         veg=[V + "patch_tall_grass", V + "patch_grass_plain", V + "flower_plains", V + "patch_sugar_cane",
              V + "patch_pumpkin", F("trees_highland_valley")],
         extra={2: [F("boulders_mossy")]},
         rock="granite", top=[("coarse_dirt", -0.95, -0.88), ("grass_block",)], talus=("gravel", "cobblestone"),
         snow=0.9,
         tags=["minecraft:is_hill", "c:is_plains", "minecraft:has_structure/village_plains"]),
    dict(id="foothills", en="Foothills", pt="Contrafortes", analog="forest",
         temperature=0.6, downfall=0.6, precipitation=True,
         colors={},
         veg=[V + "patch_grass_forest", V + "flower_default", V + "patch_tall_grass", V + "patch_pumpkin",
              F("trees_foothills")],
         extra={2: [F("boulders_mossy")]},
         rock="granite", top=[("coarse_dirt", -0.95, -0.85), ("grass_block",)], talus=("gravel", "cobblestone"),
         snow=None,
         tags=["minecraft:is_hill", "c:is_hill", "minecraft:has_structure/village_plains"]),
    dict(id="canyon", en="Canyon", pt="Cânion", analog="badlands",
         temperature=1.8, downfall=0.0, precipitation=False,
         colors=dict(water_color=0x7A9C8C, water_fog_color=0x2A3A33),
         veg=[V + "patch_grass_badlands", V + "patch_dead_bush_badlands", V + "patch_sugar_cane_badlands",
              V + "patch_cactus_decorated"],
         extra={}, surface="bandlands", rock="alpine", top=[("red_sand",)],
         tags=["minecraft:is_badlands", "c:is_badlands", "c:is_dry", "c:is_dry/overworld", "c:is_hot",
               "c:is_hot/overworld", "c:is_sandy"]),
    dict(id="fjord_coast", en="Fjord Coast", pt="Costa de Fiorde", analog="old_growth_spruce_taiga",
         temperature=0.1, downfall=0.85, precipitation=True,
         colors=dict(water_color=0x2E6B8A, water_fog_color=0x0B2533, grass_color=0x6A9958),
         veg=[V + "patch_grass_taiga", V + "patch_large_fern", V + "brown_mushroom_taiga", F("trees_fjord")],
         extra={2: [V + "forest_rock"]},
         rock="dark", top=[("podzol", 0.0, 0.3), ("moss_block", 0.6, 0.75), ("grass_block",)],
         talus=("gravel", "cobblestone"), snow=0.75,
         tags=["minecraft:is_mountain", "minecraft:is_taiga", "c:is_mountain", "c:is_mountain/slope", "c:is_taiga",
               "c:is_cold", "c:is_cold/overworld", "c:is_tree/coniferous"]),
    dict(id="volcanic_isle", en="Volcanic Isle", pt="Ilha Vulcânica", analog="stony_shore",
         temperature=0.9, downfall=0.5, precipitation=True,
         colors=dict(grass_color=0x76A83F, water_color=0x2FA4B0),
         veg=[V + "patch_grass_normal", V + "flower_warm", F("trees_volcanic")],
         extra={},
         rock="volcanic", top=[("coarse_dirt", -0.3, -0.05), ("tuff", 0.55, 0.7), ("grass_block",)],
         talus=("tuff", "gravel"), snow=None, subsoil="tuff",
         tags=["c:is_rare", "c:is_hot", "c:is_hot/overworld"]),
]
BY_ID = {b["id"]: b for b in BIOMES}

# tags never taken over from the analog (they describe water and coasts, which these biomes are not)
SKIP_TAGS = {"minecraft:is_river", "c:is_river", "minecraft:is_ocean", "c:is_ocean", "minecraft:is_deep_ocean",
             "c:is_deep_ocean", "minecraft:is_beach", "c:is_beach", "c:is_stony_shores", "c:is_shallow_ocean",
             "minecraft:has_structure/shipwreck_beached", "minecraft:has_structure/buried_treasure",
             "minecraft:has_structure/ocean_ruin_cold", "minecraft:has_structure/ocean_ruin_warm",
             "minecraft:has_structure/shipwreck", "minecraft:has_structure/ruined_portal_ocean",
             "c:hidden_from_locator_selection", "c:is_aquatic", "minecraft:plays_underwater_music",
             "minecraft:has_closer_water_fog", "minecraft:water_on_map_outlines", "c:is_windswept",
             "minecraft:has_structure/mineshaft_mesa"}

# --- parameter table --------------------------------------------------------------------------------------------------

T_EDGES = [-2.0, -0.55, -0.25, 0.05, 0.3, 0.55, 2.0]       # frozen, cold, cool, temperate, warm, hot
V_EDGES = [-2.0, -0.3, -0.1, 0.1, 0.3, 2.0]                # arid, dry, normal, humid, wet
E_EDGES = [-2.0, -0.08, 0.1, 0.3, 0.55, 2.0]               # lowland, upland, montane, alpine, summit
W_EDGES = [-1.0, -0.6, -0.25, -0.05, 0.0, 0.05, 0.25, 0.6, 1.0]
C_LAND = [(0.0, 0.03, "island"), (0.03, 0.12, "coastal"), (0.12, 1.2, "inland")]

RIVER, VALLEY, SLOPE, CREST = "river", "valley", "slope", "crest"


def w_class(i):
    """W interval index -> (landform, sign)."""
    return [(CREST, -1), (SLOPE, -1), (VALLEY, -1), (RIVER, -1), (RIVER, 1), (VALLEY, 1), (SLOPE, 1), (CREST, 1)][i]


def o(name):
    return name if ":" in name else f"{NS}:{name}"


def v(name):
    return f"minecraft:{name}"


def choose_land(T, Vh, cz, E, lf, s):
    """T 0..5, Vh 0..4, cz island/coastal/inland, E 0..4, landform, sign -> biome id."""
    arid, dry, normal, humid, wet = range(5)
    frozen, cold, cool, temperate, warm, hot = range(6)
    low, up, montane, alpine, summit = range(5)

    if cz == "island":
        if T >= temperate and Vh >= normal and s > 0:
            return o("volcanic_isle")
        if T == temperate and Vh == wet and s < 0 and E <= up:
            return v("mushroom_fields")

    if lf == RIVER and E <= up:
        return v("frozen_river") if T == frozen else v("river")

    if cz == "coastal" and E >= up and T <= cool and lf != RIVER:
        return o("fjord_coast")

    # arid and dry warm country: canyons in the valleys, badlands (mesas follow the same region), deserts
    if T >= warm and Vh <= dry and E <= montane:
        if lf in (RIVER, VALLEY) and E >= up:
            return o("canyon")
        if s > 0:
            if lf == CREST:
                return v("eroded_badlands")
            return v("wooded_badlands") if (E >= up and Vh == dry) else v("badlands")
        if T == hot or Vh == arid:
            return v("desert")
        return v("savanna_plateau") if E >= up else v("savanna")

    if E == summit:
        if T <= cool:
            if lf == CREST:
                return o("serrated_peaks")
            if lf == SLOPE:
                return o("summit_glacier") if s > 0 else v("jagged_peaks")
            return o("summit_glacier")
        if lf == CREST:
            return o("serrated_peaks")
        return v("stony_peaks") if s > 0 else o("alpine_tundra")

    if E == alpine:
        if T == frozen:
            if lf == CREST:
                return v("frozen_peaks")
            return v("snowy_slopes") if s > 0 else o("summit_glacier")
        if T == cold:
            if lf == CREST:
                return o("serrated_peaks")
            if lf in (RIVER, VALLEY):
                return o("glacial_valley")
            if Vh >= humid:
                return v("grove") if s > 0 else o("subalpine_forest")
            return o("alpine_tundra")
        if lf == CREST:
            return o("scree_slopes")
        if lf in (RIVER, VALLEY):
            return o("glacial_valley") if T == cool else o("alpine_meadow")
        if Vh <= dry:
            return o("highland_steppe") if T <= temperate else o("highland_shrubland")
        if T >= warm and Vh >= humid:
            return o("cloud_forest")
        if Vh == wet:
            return o("subalpine_forest")
        if Vh == humid:
            return o("subalpine_forest") if s > 0 else o("alpine_meadow")
        return o("alpine_meadow") if s > 0 else v("meadow")

    if E == montane:
        if T == frozen:
            if lf == CREST:
                return v("snowy_slopes")
            return v("snowy_taiga") if s > 0 else v("grove")
        if lf == CREST:
            if T >= warm:
                return v("windswept_savanna")
            return o("scree_slopes") if s > 0 else v("windswept_hills")
        if lf in (RIVER, VALLEY):
            if T <= cool:
                return o("glacial_valley")
            return o("cloud_forest") if (T >= warm and Vh >= humid) else o("highland_valley")
        if T == cold:
            if Vh >= humid:
                return o("subalpine_forest")
            if Vh == normal:
                return v("old_growth_spruce_taiga") if s > 0 else v("taiga")
            return o("highland_steppe")
        if T == cool:
            if Vh == wet:
                return o("subalpine_forest") if s > 0 else o("montane_forest")
            if Vh == humid:
                return o("montane_forest")
            if Vh == normal:
                return o("montane_forest") if s > 0 else o("highland_moor")
            return o("highland_steppe")
        if T == temperate:
            if Vh == wet:
                return o("montane_forest") if s > 0 else o("highland_moor")
            if Vh == humid:
                return o("montane_forest") if s > 0 else v("cherry_grove")
            if Vh == normal:
                return o("foothills") if s > 0 else o("alpine_meadow")
            return o("highland_shrubland")
        # warm, hot (not dry here)
        if Vh >= humid:
            return o("cloud_forest")
        return v("savanna_plateau") if s > 0 else o("highland_shrubland")

    if E == up:
        if T == frozen:
            if lf == CREST:
                return v("grove")
            return v("snowy_taiga") if Vh >= normal else v("snowy_plains")
        if lf == CREST:
            if T >= warm:
                return v("windswept_savanna")
            if T == cold:
                return v("windswept_forest") if Vh >= humid else v("windswept_gravelly_hills")
            return v("windswept_hills") if s > 0 else o("foothills")
        if lf == VALLEY and T in (cool, temperate):
            return o("highland_valley")
        if T == cold:
            if Vh == wet:
                return v("old_growth_spruce_taiga")
            if Vh == humid:
                return v("taiga")
            if Vh == normal:
                return v("taiga") if s > 0 else o("highland_moor")
            return o("highland_steppe")
        if T == cool:
            if Vh == wet:
                return v("old_growth_pine_taiga")
            if Vh == humid:
                return v("taiga") if s > 0 else v("birch_forest")
            if Vh == normal:
                return o("foothills") if s > 0 else o("highland_moor")
            return o("highland_steppe") if s > 0 else v("plains")
        if T == temperate:
            if Vh == wet:
                return v("dark_forest") if s > 0 else o("montane_forest")
            if Vh == humid:
                return v("forest") if s > 0 else v("birch_forest")
            if Vh == normal:
                return o("foothills") if s > 0 else v("flower_forest")
            return v("plains") if s > 0 else o("highland_shrubland")
        if T == warm:
            if Vh == wet:
                return v("jungle")
            if Vh == humid:
                return v("sparse_jungle") if s > 0 else v("forest")
            return v("savanna_plateau") if s > 0 else v("savanna")
        if Vh == wet:
            return v("bamboo_jungle") if s > 0 else v("jungle")
        if Vh == humid:
            return v("sparse_jungle")
        return v("savanna")

    # lowland
    if T == frozen:
        if Vh == arid and s < 0:
            return v("ice_spikes")
        return v("snowy_taiga") if Vh >= humid else v("snowy_plains")
    if lf == VALLEY and Vh == wet and T in (temperate, warm, hot):
        return v("mangrove_swamp") if (T >= warm and cz == "coastal") else v("swamp")
    if T == cold:
        if Vh == wet:
            return v("old_growth_spruce_taiga") if s > 0 else v("taiga")
        if Vh == humid:
            return v("taiga")
        if Vh == normal:
            return v("forest") if s > 0 else v("taiga")
        return v("plains")
    if T == cool:
        if Vh == wet:
            return v("old_growth_pine_taiga") if s > 0 else v("taiga")
        if Vh == humid:
            return v("birch_forest") if s > 0 else v("taiga")
        if Vh == normal:
            return v("forest") if s > 0 else v("plains")
        return v("plains")
    if T == temperate:
        if Vh == wet:
            return v("dark_forest") if s > 0 else v("swamp")
        if Vh == humid:
            return v("forest") if s > 0 else v("birch_forest")
        if Vh == normal:
            return v("plains") if s > 0 else v("flower_forest")
        return v("sunflower_plains") if (Vh == dry and s < 0) else v("plains")
    if T == warm:
        if Vh == wet:
            return v("jungle")
        if Vh == humid:
            return v("sparse_jungle") if s > 0 else v("forest")
        return v("plains") if s > 0 else v("savanna")
    if Vh == wet:
        return v("bamboo_jungle") if s > 0 else v("jungle")
    if Vh == humid:
        return v("sparse_jungle")
    return v("savanna")


def choose_water(T, kind, crest, s):
    """kind: deep / ocean / shallow / coast."""
    if kind == "coast":
        if T <= 0:
            return v("snowy_beach")
        if T == 1 or crest:
            return v("stony_shore")
        return v("beach")
    deep = kind == "deep"
    names = {0: "frozen_ocean", 1: "cold_ocean", 2: "ocean", 3: "ocean" if s < 0 else "lukewarm_ocean",
             4: "lukewarm_ocean", 5: "warm_ocean"}
    n = names[T]
    if deep:
        n = {"warm_ocean": "deep_lukewarm_ocean"}.get(n, "deep_" + n)
    return v(n)


def _box(t, h, c, e, w, d=(0.0, 0.0)):
    return dict(temperature=list(t), humidity=list(h), continentalness=list(c), erosion=list(e), weirdness=list(w),
                depth=list(d), offset=0.0)


def parameter_boxes():
    """All entries as (biome, box) before merging; depth is filled in later (surface entries get depth 0 and 1)."""
    out = []
    n_t, n_v, n_e, n_w = len(T_EDGES) - 1, len(V_EDGES) - 1, len(E_EDGES) - 1, len(W_EDGES) - 1
    full = (-2.0, 2.0)
    # water
    for T in range(n_t):
        t = (T_EDGES[T], T_EDGES[T + 1])
        for kind, c in (("deep", (-1.2, -0.45)), ("ocean", (-0.45, -0.16)), ("shallow", (-0.14, 0.0)),
                        ("coast", (-0.16, -0.14))):
            for wi in range(n_w):
                lf, s = w_class(wi)
                w = (W_EDGES[wi], W_EDGES[wi + 1])
                out.append((choose_water(T, kind if kind != "shallow" else "ocean", lf == CREST, s),
                            _box(t, full, c, full, w)))
    # land
    for T in range(n_t):
        t = (T_EDGES[T], T_EDGES[T + 1])
        for Vh in range(n_v):
            h = (V_EDGES[Vh], V_EDGES[Vh + 1])
            for lo, hi, cz in C_LAND:
                for E in range(n_e):
                    e = (E_EDGES[E], E_EDGES[E + 1])
                    for wi in range(n_w):
                        lf, s = w_class(wi)
                        w = (W_EDGES[wi], W_EDGES[wi + 1])
                        out.append((choose_land(T, Vh, cz, E, lf, s), _box(t, h, (lo, hi), e, w)))
    return out


AXES = ["temperature", "humidity", "continentalness", "erosion", "weirdness"]


def merge(boxes):
    """Greedy merge of neighbouring boxes with the same biome, one axis at a time, until nothing changes."""
    items = [(b, {k: tuple(v) if isinstance(v, list) else v for k, v in box.items()}) for b, box in boxes]
    changed = True
    while changed:
        changed = False
        for axis in AXES:
            groups = {}
            for b, box in items:
                key = (b,) + tuple(box[a] for a in AXES if a != axis)
                groups.setdefault(key, []).append(box)
            new = []
            for key, bs in groups.items():
                bs.sort(key=lambda x: x[axis][0])
                cur = dict(bs[0])
                for nb in bs[1:]:
                    if abs(nb[axis][0] - cur[axis][1]) < 1e-9:
                        cur[axis] = (cur[axis][0], nb[axis][1])
                        changed = True
                    else:
                        new.append((key[0], cur))
                        cur = dict(nb)
                new.append((key[0], cur))
            items = new
    return items


def parameter_list():
    entries = []
    for b, box in merge(parameter_boxes()):
        for depth in (0.0, 1.0):
            p = {k: (list(box[k]) if isinstance(box[k], tuple) else box[k]) for k in box}
            p["depth"] = depth
            entries.append({"biome": b, "parameters": p})
    full = [-2.0, 2.0]
    under = [
        (v("dripstone_caves"), dict(temperature=full, humidity=full, continentalness=[0.6, 1.2], erosion=full,
                                     weirdness=full, depth=[0.2, 0.9], offset=0.0)),
        (v("lush_caves"), dict(temperature=full, humidity=[0.3, 2.0], continentalness=full, erosion=full,
                                weirdness=full, depth=[0.2, 0.9], offset=0.0)),
        (v("deep_dark"), dict(temperature=full, humidity=full, continentalness=full, erosion=[-2.0, -0.375],
                               weirdness=full, depth=1.1, offset=0.0)),
    ]
    for b, p in under:
        entries.append({"biome": b, "parameters": p})
    return entries


def used_biomes():
    return sorted({e["biome"] for e in parameter_list()})


SPAWN_TARGET = [
    dict(temperature=[-1.0, 1.0], humidity=[-1.0, 1.0], continentalness=[0.12, 1.0], erosion=[-1.0, -0.12],
         weirdness=[-1.0, -0.16], depth=0.0, offset=0.0),
    dict(temperature=[-1.0, 1.0], humidity=[-1.0, 1.0], continentalness=[0.12, 1.0], erosion=[-1.0, -0.12],
         weirdness=[0.16, 1.0], depth=0.0, offset=0.0),
]
