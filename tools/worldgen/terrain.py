"""The terrain: one smooth height field H(x, z) in blocks, built from 2D noises, plus 3D detail on top of it.

Everything up to H is 2D and flat-cached (computed once per 4x4 column). The final density is
    sloped = (H - y) / K + strata(x, y, z) * cliffs
which is exact under the game's 4x8x4 interpolation, so the shape that comes out is the H designed here, with vanilla
caves cut into it. The pieces, from large to small:

  continents  C       very low frequency, warped; < 0 is sea. Sets the land base height and the ocean depth.
  range belts B       the zero lines of a low frequency noise (1 - |n|) become long winding cordilleras; a second,
                      weaker family makes side ranges. Uplift U varies the height along each range (passes, massifs).
  massif detail D     ridged multifractal (four octaves, each weighted by the one above), domain warped: crests,
                      spurs, cirques and the valleys between them. Glacial U shape high up, V shape lower down.
  jagged crests       a fine ridged noise that only shows near the summits.
  hills               foothills around the belts and rolling hill regions elsewhere.
  plateaus            terraced (mesas, tablelands) where the climate is dry, with steep risers.
  rivers              valleys carved along the zero lines of a river noise, wide and deep where the land is high;
                      a water channel at sea level where the valley floor gets down there, so rivers reach the sea.
  islands             volcanic islands in open ocean; range belts that run into the sea leave island chains.
"""

from .df import (Pack, add, mul, sub, mn, mx, absf, square, cube, flat_cache, cache_2d, cache_once, clamp, noise, erosion as gully_filter,
                 shifted, cfg, cfg_noise, y_coord, y_grad, spline, spline_inner, lerp, smooth_ramp, range_choice,
                 interpolated, blend_density, squeeze, ref)

SEA = 63

# per height variant: total height from y = -64 -> (top y, peak amplitude above the land, elevation used to normalise)
VARIANTS = {
    384: dict(top=319, peak=200, elev_ref=230),
    512: dict(top=447, peak=290, elev_ref=320),
    640: dict(top=575, peak=380, elev_ref=410),
    768: dict(top=703, peak=470, elev_ref=500),
}

K = 12.0  # blocks per unit of density near the surface (vanilla's "sloped cheese" is about 8 to 16)


def fc(df):
    # flat_cache for chunk generation; column_cache (Orogeny's) instead of cache_2d so the value is also reused outside
    # chunk generation (spawn search, structure biome checks, the slope surface condition)
    return flat_cache({"type": "orogeny:column_cache", "argument": df})


def build_shared(p: Pack):
    """Fields that do not depend on the world height. Returns a dict of references."""
    r = {}

    # --- noises -------------------------------------------------------------------------------------------------
    p.noise("continents", -10, [1, 0.7, 0.45, 0.3, 0.2, 0.12, 0.06])
    p.noise("warp_a", -9, [1, 1, 0.5])
    p.noise("warp_b", -9, [1, 1, 0.5])
    p.noise("range", -10, [1, 0.25])
    p.noise("range_side", -10, [1, 0.3])
    p.noise("range_warp_a", -9, [1, 0.6, 0.3])
    p.noise("range_warp_b", -9, [1, 0.6, 0.3])
    p.noise("uplift", -10, [1, 1, 0.5])
    p.noise("ridge_1", -9, [1])
    p.noise("ridge_2", -8, [1])
    p.noise("ridge_3", -7, [1])
    p.noise("ridge_4", -6, [1])
    p.noise("ridge_5", -5, [1])
    p.noise("detail_warp_a", -8, [1, 0.5])
    p.noise("detail_warp_b", -8, [1, 0.5])
    p.noise("glacial", -9, [1, 1])
    p.noise("hills", -8, [1, 0.6, 0.3])
    p.noise("hilliness", -10, [1, 1])
    p.noise("undulation", -9, [1, 0.5, 0.25])
    p.noise("plateau_region", -10, [1, 1])
    p.noise("river", -10, [1, 0.4, 0.15])
    p.noise("river_warp_a", -8, [1, 0.5])
    p.noise("river_warp_b", -8, [1, 0.5])
    p.noise("island", -8, [1, 0.6, 0.3])
    p.noise("island_region", -10, [1, 1])
    p.noise("sea_floor", -7, [1, 0.5, 0.25])
    p.noise("temperature", -10, [1.5, 0, 1, 0, 0, 0])
    p.noise("humidity", -10, [1, 1, 0, 0, 0, 0])
    p.noise("variant", -8, [1, 1])
    p.noise("strata", -4, [1, 0.5])
    p.noise("strata_mask", -7, [1])
    p.noise("deep_dark_region", -9, [1, 1])
    p.noise("strata_warp", -8, [1, 0.5])
    p.noise("surface_patch", -6, [1, 1])

    # --- continents ---------------------------------------------------------------------------------------------
    wa = p.define("warp/continent_x", fc(noise("warp_a", 1.0)))
    wb = p.define("warp/continent_z", fc(noise("warp_b", 1.0)))
    # continents: base wavelength ~15000 blocks, dominated by the lowest octave so oceans connect between continents
    # instead of forming inland basins; warped by ~700 blocks (shift is in noise space)
    c_raw = shifted("continents", mul(48.0, ref("warp/continent_x")), mul(48.0, ref("warp/continent_z")), xz=0.068)
    r["C"] = p.define("continents", fc(add(-0.04, mul(1.6, c_raw))))
    C = r["C"]

    # land 0 at the coast to 1 well inland; sea 0 on land to 1 in the open ocean
    r["land"] = p.define("land_factor", fc(smooth_ramp(C, -0.02, 0.14)))
    r["sea"] = p.define("sea_factor", fc(smooth_ramp(C, 0.0, -0.32)))

    # --- range belts ----------------------------------------------------------------------------------------------
    rwa = p.define("warp/range_x", fc(noise("range_warp_a", 1.0)))
    rwb = p.define("warp/range_z", fc(noise("range_warp_b", 1.0)))
    # major cordilleras: wavelength ~6000 blocks x range_frequency, warped ~420 blocks
    n_range = cfg_noise("range", 0.17, "range_frequency", mul(70.0, rwa), mul(70.0, rwb))
    n_side = cfg_noise("range_side", 0.36, "range_frequency", mul(110.0, rwb), mul(110.0, rwa))
    r["range_dist"] = p.define("range/distance", fc(absf(n_range)))
    r["side_dist"] = p.define("range/side_distance", fc(absf(n_side)))
    belt_major = spline(r["range_dist"], [(0.0, 1.0, 0), (0.035, 0.92, -3.0), (0.08, 0.45, -9.0), (0.13, 0.08, -3.0),
                                          (0.17, 0.0, 0)])
    belt_side = spline(r["side_dist"], [(0.0, 0.6, 0), (0.04, 0.48, -4.0), (0.09, 0.08, -3.0), (0.12, 0.0, 0)])
    r["belt"] = p.define("range/belt", fc(clamp(mx(belt_major, belt_side), 0.0, 1.0)))
    # foothill band around the belts (wider than the belt)
    hill_band = mx(spline(r["range_dist"], [(0.0, 1.0, 0), (0.15, 0.55, -3), (0.3, 0.0, 0)]),
                   spline(r["side_dist"], [(0.0, 0.7, 0), (0.12, 0.3, -3), (0.2, 0.0, 0)]))
    r["foothills"] = p.define("range/foothills", fc(hill_band))
    # uplift along the range: some stretches are low passes, some are high massifs
    r["uplift"] = p.define("range/uplift", fc(spline(noise("uplift", 0.6),
                                                     [(-0.6, 0.5, 0), (-0.1, 0.75, 0.5), (0.35, 1.0, 0.3), (0.7, 1.1, 0)])))

    # --- massif detail: ridged multifractal, domain warped ------------------------------------------------------
    dwa = p.define("warp/detail_x", fc(noise("detail_warp_a", 1.0)))
    dwb = p.define("warp/detail_z", fc(noise("detail_warp_b", 1.0)))

    def ridged(name, xz, warp):
        n = shifted(name, mul(warp, dwa), mul(warp, dwb), xz=xz)
        # |n| has a median of about 0.2; stretched so the crest-to-valley range uses the whole 0..1
        return square(clamp(sub(1.0, mul(1.45, absf(n))), 0.0, 1.0))

    def bell(name, xz, warp):
        # 1 / (1 + (n / 0.28)^2): a smooth massif around the zero line of the noise. Smooth on purpose: crests,
        # spurs and gullies come from the erosion filter, which needs a smooth slope to follow.
        n = shifted(name, mul(warp, dwa), mul(warp, dwb), xz=xz)
        pts = []
        for v in (-1.0, -0.7, -0.45, -0.28, -0.14, 0.0, 0.14, 0.28, 0.45, 0.7, 1.0):
            u = v / 0.28
            pts.append((v, 1.0 / (1.0 + u * u), -2.0 * u / (1.0 + u * u) ** 2 / 0.28))
        return spline(n, pts)

    # massifs about 1100 and 520 blocks across; the second one splits the first into separate mountains
    b1 = p.define("massif/b1", fc(bell("ridge_1", 0.45, 40.0)))
    b2 = p.define("massif/b2", fc(bell("ridge_2", 0.5, 30.0)))
    r["r3"] = p.define("massif/r3", fc(ridged("ridge_3", 0.55, 20.0)))
    r4 = p.define("massif/r4", fc(ridged("ridge_4", 0.6, 8.0)))
    r5 = p.define("massif/r5", fc(ridged("ridge_5", 0.7, 3.0)))
    r["D"] = p.define("massif/detail", fc(add(mul(0.45, b1), mul(0.55, mul(b1, b2)))))
    # glacial factor: 1 = U valleys with flat floors and steep walls, 0 = V valleys
    r["glacial"] = p.define("massif/glacial", fc(smooth_ramp(noise("glacial", 0.7), -0.35, 0.3)))
    # jagged crest detail, only used near summits
    r["jag"] = p.define("massif/jagged", fc(mul(r5, r4)))

    # --- climate (needed by the terrain for plateaus and canyons) --------------------------------------------
    r["temp"] = p.define("climate/temperature_raw", fc(shifted("temperature", mul(30.0, wa), mul(30.0, wb), xz=0.2)))
    r["humid"] = p.define("climate/humidity_raw", fc(shifted("humidity", mul(30.0, wb), mul(30.0, wa), xz=0.2)))
    # dry and warm: where mesas, plateaus and canyons happen
    dry = smooth_ramp(r["humid"], -0.05, -0.3)
    warm = smooth_ramp(r["temp"], -0.25, 0.15)
    region = p.define("climate/plateau_region", fc(smooth_ramp(noise("plateau_region", 0.5), -0.25, 0.15)))
    r["region"] = region
    r["drywarm"] = p.define("climate/dry_warm", fc(mul(dry, warm)))
    r["arid"] = p.define("climate/arid", fc(mul(r["drywarm"], region)))

    # --- hills ----------------------------------------------------------------------------------------------------
    # smooth rolling shape; the erosion filter cuts the gullies into it
    rolling = spline(noise("hills", 0.8), [(-0.6, 0.12, 0.0), (-0.25, 0.25, 0.7), (0.0, 0.6, 1.25), (0.25, 0.95, 0.7),
                                           (0.6, 1.08, 0.0)])
    r["hilliness"] = p.define("hills/hilliness", fc(smooth_ramp(noise("hilliness", 0.7), -0.2, 0.45)))
    r["hills"] = p.define("hills/shape", fc(rolling))
    r["undulation"] = p.define("hills/undulation", fc(noise("undulation", 0.6)))

    # --- rivers ---------------------------------------------------------------------------------------------------
    rva = p.define("warp/river_x", fc(noise("river_warp_a", 1.0)))
    rvb = p.define("warp/river_z", fc(noise("river_warp_b", 1.0)))
    r["river"] = p.define("river/distance", fc(absf(shifted("river", mul(24.0, rva), mul(24.0, rvb), xz=0.55))))

    # --- islands --------------------------------------------------------------------------------------------------
    isl = noise("island", 0.4)
    region_i = smooth_ramp(noise("island_region", 0.45), 0.2, 0.5)
    r["island"] = p.define("island/uplift", fc(mul(mul(region_i, r["sea"]), spline(isl, [(0.28, 0.0, 0), (0.5, 0.6, 2.0),
                                                                                          (0.8, 1.0, 0)]))))

    # sea floor roughness
    r["sea_floor"] = p.define("ocean/floor_detail", fc(noise("sea_floor", 0.7)))
    return r


def build_variant(p: Pack, r: dict, height: int):
    """The height field and the noise router pieces for one world height. Returns router dict."""
    v = VARIANTS[height]
    top, peak, elev_ref = v["top"], v["peak"], v["elev_ref"]
    pre = f"h{height}"
    C, land, sea, belt, D = r["C"], r["land"], r["sea"], r["belt"], r["D"]

    # land base: coast a little above sea, interiors 25-60 blocks up, gently undulating
    base = spline(C, [(-1.0, SEA - 95, 0), (-0.5, SEA - 78, 30), (-0.3, SEA - 52, 120), (-0.14, SEA - 24, 160),
                      (-0.04, SEA - 6, 120), (0.0, SEA + 1, 60), (0.06, SEA + 5, 50), (0.2, SEA + 14, 60),
                      (0.45, SEA + 30, 50), (0.8, SEA + 48, 30), (1.2, SEA + 55, 0)])
    base = add(base, mul(add(mul(9.0, land), mul(6.0, sea)), r["undulation"]))
    base = add(base, mul(mul(5.0, sea), r["sea_floor"]))
    base_ref = p.define(f"{pre}/base", fc(base))

    # mountains: belt x uplift x peak, shaped by the massif detail; config scales the whole thing
    scale = cfg("mountain_scale")
    amp = p.define(f"{pre}/mountain_amp", fc(mul(mul(float(peak), scale), mul(belt, r["uplift"]))))
    # smooth massifs; the erosion filter below turns them into crests, spurs and gullies
    massif = mul(amp, add(0.45, mul(0.6, D)))
    # jagged summits (added after erosion): up to 22 blocks of serrated rock where the mountain is above 60% of its peak
    summit = clamp(sub(mul(1.0 / (peak * 0.6), massif), 1.0), 0.0, 0.7)
    # full height on land; in the sea a belt rises from the floor at 30% and breaks the surface only at its peaks,
    # as island chains
    on_land = add(0.3, mul(0.7, land))
    mountains = p.define(f"{pre}/mountains", fc(mul(massif, on_land)))
    mountains_core = mul(amp, on_land)

    # hills: foothills next to the belts, rolling hills elsewhere where hilliness is high
    hill_amp = add(mul(75.0, r["foothills"]), mul(34.0, r["hilliness"]))
    hills = p.define(f"{pre}/hills", fc(mul(mul(hill_amp, r["hills"]), land)))

    raw = add(add(base_ref, mountains), hills)

    # islands: lift the sea floor where the island noise says so
    island_h = p.define(f"{pre}/island_lift", fc(mul(r["island"], add(mul(-1.0, sub(base_ref, SEA)),
                                                                       add(18.0, mul(70.0, r["D"]))))))
    raw = add(raw, island_h)
    # a soft ceiling on the smooth shape, so the tallest massifs flatten out before erosion and still get gullies
    raw = spline(raw, [(-200.0, -200.0, 1.0), (top - 140, top - 140, 1.0), (top - 60, top - 90, 0.4),
                       (top + 20, top - 70, 0.15), (top + 400, top - 50, 0.0)])
    env0 = p.define(f"{pre}/height_envelope_raw", fc(raw))

    # river valleys, cut into the smooth shape before erosion so the gullies drain into them. The channel (|n| < 0.012,
    # about 12 blocks wide) sits at the valley floor; around it the valley widens with the height of the land, from
    # ~20 blocks of bank in the lowlands to ~150 blocks in the mountains. Where the climate is arid the walls are
    # stepped and steep instead: canyons.
    lift = clamp(mul(1.0 / 300.0, sub(env0, SEA)), 0.0, 1.2)
    width = add(0.035, mul(0.24, lift))
    t = clamp(mul(sub(r["river"], 0.012), reciprocal(width, 0.03, 0.33)), 0.0, 1.0)
    # valley floor height: just below sea level outside the ranges (water), rising inside the belts so the valleys
    # climb into the mountains as dry high valleys and the water starts where they come down to the sea
    floor = add(SEA - 4.0, mul(mul(square(belt), r["uplift"]), 0.42 * peak))
    valley_v = spline(t, [(0.0, 0.0, 0), (0.1, 0.02, 0.3), (0.45, 0.33, 1.3), (1.0, 1.0, 1.0)])
    canyon = spline(t, [(0.0, 0.0, 0), (0.25, 0.02, 0.0), (0.36, 0.55, 6.0), (0.5, 0.68, 0.5), (0.58, 0.95, 4.0),
                        (1.0, 1.0, 0)])
    profile = lerp(r["arid"], valley_v, canyon)
    carved = mn(env0, add(floor, mul(profile, sub(env0, floor))))
    # only on land (the coast fades it out)
    env = p.define(f"{pre}/height_envelope", fc(lerp(land, env0, carved)))

    # gullies: stripes down every slope, branching, deep in the mountains and shallow on hills. Where the climate
    # carved glaciers (glacial factor) the gully profile becomes a U: flat floor, steep walls.
    er = p.define(f"{pre}/erosion", fc(gully_filter(env, 220.0, octaves=5, slope_strength=1.5, slope_cap=1.0,
                                                    branch_strength=0.6)))
    e_n = mul(1.0 / 1.9375, er)  # -1 at the bottom of the deepest gully, 0 on crests and flats
    u_prof = spline(e_n, [(-1.0, -1.0, 0.0), (-0.7, -0.9, 0.9), (-0.3, -0.3, 1.6), (0.0, 0.0, 0.6)])
    prof0 = lerp(r["glacial"], e_n, u_prof)
    sharp = spline(prof0, [(-1.0, -1.0, 0.7), (-0.5, -0.74, 0.9), (-0.2, -0.42, 1.4), (-0.05, -0.13, 2.1),
                           (0.0, 0.0, 2.6)])
    high_env = clamp(mul(1.0 / (0.3 * peak), sub(env, SEA + 0.35 * peak)), 0.0, 1.0)
    prof = p.define(f"{pre}/gully_profile", fc(lerp(mul(high_env, clamp(mul(1.0 / (0.45 * peak), amp), 0.0, 1.0)),
                                                    prof0, sharp)))
    depth = add(add(mul(0.17 * 1.9375, mountains_core), mul(0.35 * 1.9375, hills)),
                add(mul(6.0 * 1.9375, land), mul(0.25 * 1.9375, island_h)))
    # high ground (0 at half the peak height, 1 near the top): crest lines ~230 blocks apart turn the tops of the
    # massifs into aretes and horns instead of domes, with serrated rock on them
    high = clamp(mul(1.0 / (0.4 * peak), sub(massif, 0.5 * peak)), 0.0, 1.0)
    jag = add(mul(mul(16.0, summit), mul(r["jag"], add(1.0, prof))),
              mul(mul(0.15 * peak, high), mul(r["r3"], add(1.0, mul(0.5, prof)))))
    unc = p.define(f"{pre}/height_eroded", fc(add(add(env, mul(depth, prof)), jag)))

    # plateaus and mesas in arid regions: terraces with flat treads and steep risers. A riser squeezes 4 blocks of the
    # smooth height into ~28 blocks, so ordinary slopes become walls; riser_mask marks them for the 3D ledges.
    steps, riser = [], []
    h0 = SEA + 8
    while h0 < top - 60:
        steps += [(h0, h0, 0.03), (h0 + 26.0, h0 + 2.5, 0.03)]
        riser += [(h0 + 25.0, 0.0, 0), (h0 + 28.0, 1.0, 0), (h0 + 31.0, 0.0, 0)]
        h0 += 30.0
    terr = spline(unc, [(SEA - 200, SEA - 200, 1.0), (SEA, SEA, 1.0)] + steps)
    # not inside the range belts (desert ranges keep their peaks) and fading out above ~200 blocks
    below = smooth_ramp(unc, SEA + 150.0, SEA + 230.0, 1.0, 0.0)
    arid_land = p.define(f"{pre}/arid_land", fc(mul(mul(r["arid"], land), mul(below, sub(1.0, belt)))))
    h = lerp(arid_land, unc, terr)
    riser_mask = mul(arid_land, spline(unc, [(SEA, 0.0, 0)] + riser))

    # soft ceiling: nothing reaches the top of the world
    soft = spline(h, [(-200.0, -200.0, 1.0), (top - 150, top - 150, 1.0), (top - 70, top - 95, 0.45),
                      (top, top - 60, 0.15), (top + 400, top - 40, 0.0)])
    H = p.define(f"{pre}/height", fc(soft))

    # --- density -----------------------------------------------------------------------------------------------
    Y = y_coord()
    # 3D strata only on walls: the steep band of glacial valley walls in tall mountains, and mesa/canyon risers.
    # There they push rock shelves out and cut overhangs (ledges, saliencias); elsewhere they are zero, so flat ground
    # never gets floating bits.
    wall_u = spline(prof, [(-0.92, 0.0, 0), (-0.75, 1.0, 0), (-0.3, 1.0, 0), (-0.12, 0.0, 0)])
    tall = clamp(mul(1.0 / (0.45 * peak), amp), 0.0, 1.0)
    walls = p.define(f"{pre}/wall_mask", fc(clamp(add(mul(mul(wall_u, r["glacial"]), tall), riser_mask), 0.0, 1.0)))
    strata = noise("strata", 0.06, 0.9)
    strata_var = smooth_ramp(noise("strata_mask", 1.0), -0.3, 0.3, 0.45, 1.0)
    ledge = mul(walls, mul(0.55, mul(strata, strata_var)))
    sloped = p.define(f"{pre}/sloped", cache_once(add(mul(1.0 / K, sub(H, Y)), ledge)))

    # vanilla cave system on top (same functions vanilla uses, referenced so they stay vanilla)
    entrances = "minecraft:overworld/caves/entrances"
    under = underground(p, sloped)
    terrain = range_choice(sloped, -1000000.0, 1.5625, mn(sloped, mul(5.0, entrances)), under)
    # caves fade out high up: vanilla's cave noises assume mountains of ~200 blocks, and inside a thin 400-block peak
    # they punch holes right through the summit ridges
    cave_fade = y_grad(int(SEA + 0.45 * peak), int(SEA + 0.75 * peak), 0.0, 1.0)
    terrain = lerp(cave_fade, terrain, sloped)
    # top and bottom slides like vanilla: air near the ceiling, solid at the floor
    terrain = slide(terrain, -64, top)
    final = mn(squeeze(mul(0.64, interpolated(blend_density(terrain)))), "minecraft:overworld/caves/noodle")
    final_ref = p.define(f"{pre}/final_density", final)

    # initial density without jaggedness: linear in y, crosses 0.390625 exactly at H (the slope condition relies on it)
    initial = p.define(f"{pre}/initial_density", add(0.390625, mul(1.0 / K, sub(H, Y))))

    # --- biome parameters -------------------------------------------------------------------------------------
    elev = clamp(mul(1.0 / elev_ref, sub(H, SEA)), 0.0, 1.0)
    elev_ref_df = p.define(f"{pre}/biome/elevation", fc(elev))
    temperature = p.define(f"{pre}/biome/temperature", fc(sub(r["temp"], mul(1.15, elev_ref_df))))
    humidity = p.define(f"{pre}/biome/humidity", fc(r["humid"]))
    # continentalness: the raw value, except that any land above the shoreline counts as land (islands) and the
    # shoreline itself near the sea counts as coast, so beaches sit exactly where land meets water
    near_sea = range_choice(C, -10.0, 0.12, 1.0, 0.0)
    coast_band = range_choice(H, SEA - 2.5, SEA + 3.5, near_sea, 0.0)
    above = range_choice(H, SEA + 3.5, 10000.0, 1.0, 0.0)
    # land: islands far out at sea (raw value well below 0) get their own band, the rest at least 0.04
    land_c = range_choice(C, -10.0, -0.12, 0.015, mx(C, 0.04))
    # water: the raw value, except that the thin 0..0.04 strip counts as coastal land (shallows along the shore)
    water_c = range_choice(C, 0.0, 0.04, 0.04, C)
    cont = add(mul(coast_band, -0.15), mul(sub(1.0, coast_band), lerp(above, water_c, land_c)))
    continentalness = p.define(f"{pre}/biome/continentalness", fc(cont))
    # some lowland regions drop below -0.225: deep dark goes under them, and the aquifer keeps those depths dry the way
    # vanilla does (ancient cities)
    deep_flag = smooth_ramp(noise("deep_dark_region", 0.6), 0.15, 0.35)
    erosion = p.define(f"{pre}/biome/erosion", fc(add(add(-0.2, mul(1.2, elev_ref_df)), mul(-0.25, deep_flag))))
    # weirdness: landform. |w| near 0 in river channels, small on valley floors, large on crests; the sign comes from
    # a variant noise so each niche has two biome choices
    valley = clamp(mul(r["river"], reciprocal(width, 0.03, 0.33)), 0.0, 1.0)
    crest = clamp(mul(add(1.0, prof), add(0.35, mul(0.65, D))), 0.0, 1.0)
    landform = mn(valley, add(0.08, mul(0.92, crest)))
    # in dry warm country the sign follows the plateau region, so badlands sit on the terraced mesas
    variant_sign = range_choice(noise("variant", 0.6), 0.0, 10.0, 1.0, -1.0)
    region_sign = range_choice(r["region"], 0.5, 10.0, 1.0, -1.0)
    sign = range_choice(r["drywarm"], 0.3, 10.0, region_sign, variant_sign)
    weirdness = p.define(f"{pre}/biome/weirdness", fc(mul(sign, landform)))
    # depth: 0 at the surface, 1 about 96 blocks down, measured from at most 80 blocks above the sea so cave biomes
    # stay at vanilla depths under tall mountains (deep dark starts near y -20 under lowlands)
    depth = p.define(f"{pre}/biome/depth", mul(1.0 / 96.0, sub(mn(H, SEA + 80.0), Y)))

    return dict(final=final_ref, initial=initial, temperature=temperature, vegetation=humidity,
                continents=continentalness, erosion=erosion, ridges=weirdness, depth=depth, height=H)


def reciprocal(coord, lo, hi, n=10):
    """1/x on [lo, hi] as a spline (density functions have no division)."""
    pts = []
    for i in range(n):
        x = lo * (hi / lo) ** (i / (n - 1))
        pts.append((x, 1.0 / x, -1.0 / (x * x)))
    return spline(coord, pts)


def underground(p: Pack, sloped):
    """Vanilla's cave mix (cheese, spaghetti, pillars, entrances), keyed on our sloped density the way vanilla keys it on
    sloped_cheese, so caves keep their vanilla look and stay away from the surface the same way."""
    spaghetti_2d = "minecraft:overworld/caves/spaghetti_2d"
    roughness = "minecraft:overworld/caves/spaghetti_roughness_function"
    layer = mul(4.0, square(noise("minecraft:cave_layer", 1.0, 8.0)))
    cheese = add(clamp(add(0.27, noise("minecraft:cave_cheese", 1.0, 0.6666666666666666)), -1.0, 1.0),
                 clamp(add(1.5, mul(-0.64, sloped)), 0.0, 0.5))
    caves = mn(mn(add(layer, cheese), "minecraft:overworld/caves/entrances"), add(spaghetti_2d, roughness))
    pillars = "minecraft:overworld/caves/pillars"
    return mx(caves, range_choice(pillars, -1000000.0, 0.03, -1000000.0, pillars))


def slide(df, min_y, top):
    """Vanilla's slide: towards -0.078 at the top 80 blocks, towards 0.117 at the bottom 24."""
    upper = y_grad(top + 1 - 80, top + 1 - 64, 1.0, 0.0)
    df = lerp(upper, -0.078125, df)
    lower = y_grad(min_y, min_y + 24, 0.0, 1.0)
    return lerp(lower, 0.1171875, df)
