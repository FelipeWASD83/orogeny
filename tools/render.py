"""Drawing helpers shared by preview.py and eval.py: hillshaded elevation, block-colour maps, biome maps, profiles."""

import colorsys
import hashlib

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# elevation tint (metres above sea, relative to a 300-block reference): lowland green to rock to snow
LAND_STOPS = [
    (0, (92, 140, 70)), (12, (110, 155, 80)), (40, (150, 165, 95)), (80, (176, 160, 110)), (140, (150, 128, 100)),
    (220, (128, 118, 110)), (300, (150, 148, 146)), (380, (225, 228, 232)), (460, (250, 250, 252)),
]
WATER_DEEP = np.array([18, 40, 92], dtype=np.float64)
WATER_SHALLOW = np.array([64, 130, 190], dtype=np.float64)


def _ramp(values, stops):
    xs = np.array([s[0] for s in stops], dtype=np.float64)
    cs = np.array([s[1] for s in stops], dtype=np.float64)
    out = np.empty(values.shape + (3,))
    for c in range(3):
        out[..., c] = np.interp(values, xs, cs[:, c])
    return out


def hillshade(H, cell, azimuth=315.0, altitude=40.0, exaggerate=1.0):
    gz, gx = np.gradient(H * exaggerate, cell)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gz))
    aspect = np.arctan2(-gx, gz)
    az = np.radians(azimuth)
    alt = np.radians(altitude)
    shade = np.sin(alt) * np.sin(slope) + np.cos(alt) * np.cos(slope) * np.cos(az - np.pi / 2 - aspect)
    return np.clip(shade, 0, 1)


def hillshade_rgb(H, cell, sea=63, top=575, water=None):
    """H: ground height. water: optional water surface height (same shape); default sea level where H < sea."""
    if water is None:
        water = np.where(H < sea, sea, H)
    depth = np.clip(water - H, 0, None)
    land = _ramp(H - sea, LAND_STOPS)
    shade = hillshade(H, cell)
    land = land * (0.35 + 0.75 * shade[..., None])
    t = np.clip(depth / 60.0, 0, 1)[..., None]
    wcol = WATER_SHALLOW * (1 - t) + WATER_DEEP * t
    wshade = hillshade(H, cell, exaggerate=0.5)
    wcol = wcol * (0.8 + 0.25 * wshade[..., None])
    img = np.where((depth > 0)[..., None], wcol, land)
    return np.clip(img, 0, 255).astype(np.uint8)


def stable_color(name, sat=0.55, val=0.85):
    h = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
    hue = (h % 1000) / 1000.0
    r, g, b = colorsys.hsv_to_rgb(hue, sat + (h >> 10) % 30 / 100.0, val - (h >> 16) % 20 / 100.0)
    return int(r * 255), int(g * 255), int(b * 255)


# hand-picked colours for the common blocks, so the top-block map reads like a map
BLOCK_COLORS = {
    "minecraft:grass_block": (96, 150, 60), "minecraft:short_grass": (96, 150, 60), "minecraft:tall_grass": (90, 145, 58),
    "minecraft:stone": (125, 125, 125), "minecraft:andesite": (136, 136, 136), "minecraft:diorite": (190, 190, 190),
    "minecraft:granite": (149, 103, 85), "minecraft:tuff": (108, 109, 102), "minecraft:calcite": (223, 224, 220),
    "minecraft:deepslate": (80, 80, 82), "minecraft:cobblestone": (110, 110, 110), "minecraft:gravel": (130, 124, 122),
    "minecraft:dirt": (134, 96, 67), "minecraft:coarse_dirt": (119, 85, 59), "minecraft:podzol": (91, 63, 24),
    "minecraft:rooted_dirt": (144, 103, 76), "minecraft:mud": (60, 57, 60), "minecraft:moss_block": (89, 109, 45),
    "minecraft:snow": (248, 250, 250), "minecraft:snow_block": (240, 244, 245), "minecraft:powder_snow": (245, 248, 250),
    "minecraft:ice": (145, 183, 253), "minecraft:packed_ice": (141, 180, 250), "minecraft:blue_ice": (116, 167, 253),
    "minecraft:water": (52, 95, 200), "minecraft:sand": (219, 207, 163), "minecraft:red_sand": (190, 102, 33),
    "minecraft:sandstone": (216, 203, 155), "minecraft:red_sandstone": (186, 99, 29), "minecraft:terracotta": (152, 94, 67),
    "minecraft:clay": (160, 166, 179), "minecraft:mycelium": (111, 98, 101), "minecraft:lava": (207, 92, 20),
    "minecraft:oak_leaves": (60, 110, 40), "minecraft:spruce_leaves": (40, 80, 45), "minecraft:birch_leaves": (100, 140, 60),
    "minecraft:dark_oak_leaves": (45, 90, 30), "minecraft:jungle_leaves": (50, 130, 30), "minecraft:acacia_leaves": (95, 120, 40),
    "minecraft:mangrove_leaves": (60, 110, 40), "minecraft:cherry_leaves": (230, 170, 200), "minecraft:azalea_leaves": (90, 120, 40),
    "minecraft:flowering_azalea_leaves": (110, 120, 70), "minecraft:basalt": (80, 80, 85), "minecraft:smooth_basalt": (72, 72, 78),
    "minecraft:magma_block": (140, 60, 20), "minecraft:mossy_cobblestone": (100, 120, 90), "minecraft:packed_mud": (142, 106, 79),
    "minecraft:dripstone_block": (134, 107, 92), "minecraft:white_terracotta": (210, 178, 161), "minecraft:orange_terracotta": (161, 83, 37),
    "minecraft:yellow_terracotta": (186, 133, 35), "minecraft:brown_terracotta": (77, 51, 35), "minecraft:red_terracotta": (143, 61, 46),
    "minecraft:light_gray_terracotta": (135, 107, 98), "minecraft:bedrock": (40, 40, 40), "minecraft:air": (0, 0, 0),
}


def block_color(name):
    if name in BLOCK_COLORS:
        return BLOCK_COLORS[name]
    for key, word in (("leaves", (60, 110, 45)), ("log", (100, 80, 50)), ("wood", (100, 80, 50)), ("flower", (190, 170, 60)),
                      ("terracotta", (150, 90, 60)), ("ore", (125, 125, 125)), ("snow", (245, 248, 250)),
                      ("grass", (96, 150, 60)), ("fern", (80, 130, 55)), ("mushroom", (160, 120, 100))):
        if key in name:
            return word
    return stable_color(name, 0.3, 0.7)


def font(size=16):
    for f in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def label(img, text, size=22, pos=(8, 6)):
    d = ImageDraw.Draw(img)
    f = font(size)
    x, y = pos
    bbox = d.textbbox((x, y), text, font=f)
    d.rectangle((bbox[0] - 4, bbox[1] - 3, bbox[2] + 4, bbox[3] + 3), fill=(0, 0, 0))
    d.text((x, y), text, fill=(255, 255, 255), font=f)
    return img


def side_by_side(images, titles, gap=8, bg=(24, 24, 24), title_size=26):
    h = max(i.height for i in images) + title_size + 14
    w = sum(i.width for i in images) + gap * (len(images) - 1)
    out = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(out)
    f = font(title_size)
    x = 0
    for img, t in zip(images, titles):
        d.text((x + 6, 4), t, fill=(240, 240, 240), font=f)
        out.paste(img, (x, title_size + 14))
        x += img.width + gap
    return out


def perspective(H, rgb, cell, cam, yaw_deg, pitch=-0.18, fov_deg=70.0, size=(1280, 560), max_dist=None,
                sky=(170, 200, 230), haze=(190, 205, 220), vscale=1.0):
    """Voxel-space style render of a height field. H: [z, x] heights; rgb: [z, x, 3] colours; cell: blocks per sample;
    cam: (x, z, y) in sample coordinates for x/z and blocks for y. Returns a PIL image."""
    W, Ht = size
    nz, nx = H.shape
    if max_dist is None:
        max_dist = max(nx, nz) * 1.2
    img = np.zeros((Ht, W, 3), dtype=np.float64)
    img[:] = sky
    ybuf = np.full(W, Ht, dtype=np.int64)
    yaw = np.radians(yaw_deg)
    half = np.tan(np.radians(fov_deg) / 2)
    cols = np.linspace(-half, half, W)
    dirx = np.cos(yaw) + 0 * cols
    dirz = np.sin(yaw) + 0 * cols
    # perpendicular for the screen spread
    px, pz = -np.sin(yaw), np.cos(yaw)
    rx = dirx + cols * px
    rz = dirz + cols * pz
    cx, cz, cy = cam
    horizon = Ht * 0.5 - pitch * Ht
    focal = (W / 2) / half
    d = 1.0
    hz = np.array(haze, dtype=np.float64)
    while d < max_dist:
        sx = cx + rx * d
        sz = cz + rz * d
        ix = np.clip(sx.astype(np.int64), 0, nx - 1)
        iz = np.clip(sz.astype(np.int64), 0, nz - 1)
        inside = (sx >= 0) & (sx < nx) & (sz >= 0) & (sz < nz)
        h = H[iz, ix]
        scr = (horizon - (h - cy) * vscale / (d * cell) * focal).astype(np.int64)
        scr = np.clip(scr, 0, Ht)
        col = rgb[iz, ix].astype(np.float64)
        f = min(1.0, (d / max_dist) ** 1.4)
        col = col * (1 - f * 0.85) + hz * f * 0.85
        draw = inside & (scr < ybuf)
        for i in np.nonzero(draw)[0]:
            img[scr[i]:ybuf[i], i] = col[i]
        ybuf = np.where(draw, scr, ybuf)
        d += 0.6 + d * 0.004
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
