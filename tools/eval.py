"""Side-by-side evaluation of Orogeny, vanilla, and Terralith + Tectonic, generated headless on dev servers.

  python tools/eval.py prepare [--detail CX CZ] [--detail-chunks N] [--overview BLOCKS STRIDE] [names...]
  python tools/eval.py run orogeny|vanilla|duo [--profile]  (one server; ./gradlew runEval<Name>)
  python tools/eval.py render [names...]               (images into docs/eval)

prepare writes runs/eval/<name>/ (server.properties with the same seed, eval.properties, configs) and copies the jars
it needs read-only from the Prism instance: C2ME for all three (so the comparison is fair), Terralith, Tectonic and
Lithostitched for the duo, plus the instance's own config files for those mods. Nothing in the instance is changed.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from render import hillshade_rgb, block_color, stable_color, side_by_side, label, font, perspective  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs/eval"
DOCS = ROOT / "docs/eval"
# the Minecraft folder of a launcher instance with C2ME, Terralith, Tectonic and Lithostitched installed: the comparison
# runs copy those jars and their configs from it (read only). Set OROGENY_INSTANCE or write the path into
# tools/instance.local.txt (not versioned).
_LOCAL = Path(__file__).parent / "instance.local.txt"
INSTANCE = Path(os.environ.get("OROGENY_INSTANCE")
               or (_LOCAL.read_text(encoding="utf-8").strip() if _LOCAL.exists() else "instance-not-set"))
SEED = 20261204
NAMES = ["orogeny", "vanilla", "duo"]
TITLES = {"orogeny": "Orogeny", "vanilla": "Vanilla", "duo": "Terralith + Tectonic"}

SERVER_PROPERTIES = f"""allow-nether=true
difficulty=easy
enable-command-block=false
gamemode=survival
generate-structures=true
initial-enabled-packs=vanilla
level-name=world
level-seed={SEED}
level-type=minecraft\\:normal
max-tick-time=-1
online-mode=false
server-ip=127.0.0.1
server-port=25599
simulation-distance=2
spawn-protection=0
sync-chunk-writes=false
view-distance=2
"""


def find_jar(prefix):
    for f in (INSTANCE / "mods").glob("*.jar"):
        if f.name.lower().startswith(prefix.lower()):
            return f
    raise SystemExit(f"jar not found in the Prism instance: {prefix}*")


def prepare(args):
    c2me = find_jar("c2me-neoforge")
    duo_jars = [find_jar("Terralith"), find_jar("tectonic"), find_jar("lithostitched")]
    for name in args.names or NAMES:
        d = RUNS / name
        d.mkdir(parents=True, exist_ok=True)
        if (d / "world").exists():
            shutil.rmtree(d / "world")
        if (d / "eval-out").exists():
            shutil.rmtree(d / "eval-out")
        (d / "server.properties").write_text(SERVER_PROPERTIES)
        (d / "eval.properties").write_text(
            f"overviewBlocks={args.overview[0]}\noverviewStride={args.overview[1]}\n"
            f"detailCx={args.detail[0]}\ndetailCz={args.detail[1]}\ndetailChunks={args.detail_chunks}\n"
            f"warmupChunks={args.warmup}\n")
        mods = d / "mods"
        if mods.exists():
            shutil.rmtree(mods)
        mods.mkdir()
        cfg = d / "config"
        cfg.mkdir(exist_ok=True)
        jars = [c2me] + (duo_jars if name == "duo" else [])
        for j in jars:
            shutil.copy2(j, mods / j.name)
        shutil.copy2(INSTANCE / "config/c2me.toml", cfg / "c2me.toml")
        if name == "duo":
            for f in ("tectonic.json", "terralith.json", "lithostitched.json"):
                shutil.copy2(INSTANCE / "config" / f, cfg / f)
        # Orogeny is in every run (it is the dev mod); in vanilla and duo it must not replace the default world type
        (cfg / "orogeny-common.toml").write_text(
            "[world]\n\treplaceOverworld = %s\n\tworldHeight = %d\n" % ("true" if name == "orogeny" else "false",
                                                                     args.height))
        print(f"prepared {d} with {[j.name for j in jars]}")


def run(args):
    task = "runEval" + args.name.capitalize()
    log = RUNS / f"{args.name}-run.log"
    with open(log, "w", encoding="utf-8") as f:
        cmd = [str(ROOT / "gradlew.bat"), task, "-q"] + (["-Pjfr=true"] if args.profile else [])
        r = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    print(f"{task} exit {r.returncode}, log {log}")


# --- loading and drawing ----------------------------------------------------------------------------------------------

class Run:
    def __init__(self, name):
        self.name = name
        d = RUNS / name / "eval-out"
        self.meta = json.loads((d / "meta.json").read_text())
        o = self.meta["overview"]
        n = o["n"]
        self.ov_h = np.fromfile(d / "overview_height.i16", dtype="<i2").reshape(n, n).astype(np.float64)
        self.ov_b = np.fromfile(d / "overview_biome.u16", dtype="<u2").reshape(n, n)
        det = self.meta["detail"]
        s = det["size"]
        rd = lambda f, t: np.fromfile(d / f, dtype=t).reshape(s, s)
        self.surface = rd("detail_surface.i16", "<i2").astype(np.float64)
        self.floor = rd("detail_floor.i16", "<i2").astype(np.float64)
        self.top = rd("detail_top.u16", "<u2")
        self.floorblock = rd("detail_floorblock.u16", "<u2")
        self.det_b = rd("detail_biome.u16", "<u2")
        self.blocks = self.meta["blocks"]
        self.biomes = self.meta["biomes"]
        h = self.meta["height"]
        self.profiles = {}
        for axis in ("z", "x"):
            for i in range(3):
                f = d / f"profile_{axis}{i}.u16"
                if f.exists():
                    self.profiles[(axis, i)] = np.fromfile(f, dtype="<u2").reshape(s, h)


def biome_colour(name):
    fixed = {"ocean": (40, 70, 160), "deep_ocean": (25, 45, 120), "river": (60, 110, 220), "beach": (230, 220, 160),
             "plains": (140, 190, 90), "forest": (60, 130, 60), "desert": (230, 205, 120), "taiga": (60, 110, 90),
             "snowy_plains": (235, 240, 245), "savanna": (190, 180, 90), "jungle": (40, 160, 40),
             "badlands": (200, 110, 60), "swamp": (80, 110, 80), "frozen_ocean": (150, 170, 220),
             "cold_ocean": (40, 60, 140), "lukewarm_ocean": (50, 100, 170), "warm_ocean": (60, 130, 190)}
    short = name.split(":", 1)[-1]
    if short in fixed:
        return fixed[short]
    if "ocean" in short:
        return (40, 70, 150)
    if "river" in short:
        return (60, 110, 220)
    return stable_color(name, 0.5, 0.85)


def biome_image(idx, names, scale=1):
    pal = np.array([biome_colour(n) for n in names] + [(0, 0, 0)], dtype=np.uint8)
    img = pal[np.minimum(idx, len(names))]
    im = Image.fromarray(img)
    if scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    return im


def legend(names_counts, width=560, size=15):
    rows = [(n, c) for n, c in names_counts if c > 0]
    h = 8 + 20 * len(rows)
    im = Image.new("RGB", (width, h), (24, 24, 24))
    d = ImageDraw.Draw(im)
    f = font(size)
    for i, (n, c) in enumerate(rows):
        y = 6 + 20 * i
        d.rectangle((6, y, 22, y + 14), fill=biome_colour(n))
        d.text((30, y - 1), f"{n.replace('minecraft:', '')}  {c:.1f}%", fill=(230, 230, 230), font=f)
    return im


def topblock_image(run):
    names = run.blocks
    pal = np.array([block_color(n) for n in names] + [(0, 0, 0)], dtype=np.float64)
    rgb = pal[np.minimum(run.top, len(names))]
    shade = hillshade_rgb(run.surface, 1, top=run.meta["minY"] + run.meta["height"]).astype(np.float64)
    lum = shade.mean(axis=2, keepdims=True) / 160.0
    return Image.fromarray(np.clip(rgb * (0.45 + 0.6 * lum), 0, 255).astype(np.uint8))


def profile_image(run, key, y_lo=-64, y_hi=640, px=1):
    prof = run.profiles[key]
    names = run.blocks
    min_y = run.meta["minY"]
    h = run.meta["height"]
    pal = np.array([block_color(n) if n != "minecraft:air" else (150, 190, 230) for n in names] + [(0, 0, 0)],
                   dtype=np.uint8)
    rows = y_hi - y_lo
    img = np.empty((rows, prof.shape[0], 3), dtype=np.uint8)
    img[:] = (150, 190, 230)
    for y in range(y_lo, y_hi):
        r = y_hi - 1 - y
        j = y - min_y
        if 0 <= j < h:
            img[r] = pal[np.minimum(prof[:, j], len(names))]
    return Image.fromarray(img)


def render(args):
    DOCS.mkdir(parents=True, exist_ok=True)
    for old in DOCS.glob("profile_*.png"):  # cut positions change with the detail square
        old.unlink()
    runs = [Run(n) for n in (args.names or NAMES) if (RUNS / n / "eval-out/meta.json").exists()]
    titles = [TITLES[r.name] for r in runs]

    # 1. overview height
    ims = []
    for r in runs:
        o = r.meta["overview"]
        ims.append(Image.fromarray(hillshade_rgb(r.ov_h, o["stride"], top=r.meta["minY"] + r.meta["height"])))
    side_by_side(ims, titles).save(DOCS / "overview_height.png")

    # 2. overview biomes with legends
    ims, legs = [], []
    for r in runs:
        ims.append(biome_image(r.ov_b, r.biomes))
        counts = np.bincount(r.ov_b.ravel(), minlength=len(r.biomes)) / r.ov_b.size * 100
        order = np.argsort(-counts)
        legs.append(legend([(r.biomes[i], counts[i]) for i in order[:28]]))
    side_by_side(ims, titles).save(DOCS / "overview_biomes.png")
    side_by_side(legs, titles, title_size=18).save(DOCS / "overview_biomes_legend.png")

    # 3. detail top blocks (shaded) and detail heights
    side_by_side([topblock_image(r) for r in runs], titles).save(DOCS / "detail_blocks.png")
    side_by_side([Image.fromarray(hillshade_rgb(r.floor, 1, top=r.meta["minY"] + r.meta["height"])) for r in runs],
                 titles).save(DOCS / "detail_height.png")

    # 4. profiles (same cuts in every run)
    y_hi = max(r.meta["minY"] + r.meta["height"] for r in runs)
    for key in [("z", 1), ("x", 1), ("z", 0), ("x", 2)]:
        ims = [profile_image(r, key, -64, y_hi) for r in runs if key in r.profiles]
        stacked = Image.new("RGB", (ims[0].width, sum(i.height + 30 for i in ims)), (24, 24, 24))
        y = 0
        for im, t in zip(ims, titles):
            label(stacked, t, size=18, pos=(8, y + 4))
            stacked.paste(im, (0, y + 28))
            y += im.height + 30
        r0 = runs[0]
        coord = r0.meta["detail"]["profileZ" if key[0] == "z" else "profileX"][key[1]]
        stacked.save(DOCS / f"profile_{key[0]}{key[1]}_{key[0]}={coord}.png")

    # 5. perspective views of the detail square
    ims = []
    for r in runs:
        H = r.surface
        rgb = np.array(topblock_image(r))
        n = H.shape[0]
        # same camera rule for every run: behind the south edge, above the highest point, looking north and down at
        # the middle of the square (the renderer pitches by shifting the horizon)
        W, Hs, fov = 900, 460, 70
        cam = (n * 0.5, n * 1.25, max(float(H.max()), 150.0) + 100)
        focal = (W / 2) / np.tan(np.radians(fov) / 2)
        shift = (cam[2] - float(np.median(H))) / (n * 0.75) * focal
        pitch = (0.5 * Hs - (0.6 * Hs - shift)) / Hs
        ims.append(perspective(H, rgb, 1, cam, -90, pitch=pitch, fov_deg=fov, size=(W, Hs), max_dist=n * 1.6))
    side_by_side(ims, titles).save(DOCS / "detail_perspective.png")

    # 6. numbers
    lines = ["| | " + " | ".join(titles) + " |", "|---|" + "---|" * len(runs)]

    def row(label_, f):
        lines.append(f"| {label_} | " + " | ".join(f(r) for r in runs) + " |")

    row("world height", lambda r: f"{r.meta['minY']} to {r.meta['minY'] + r.meta['height'] - 1}")
    row("chunks/s (full generation, after warm-up)", lambda r: f"{r.meta['timing_detail']['chunksPerSecond']:.1f}")
    row("ms per chunk", lambda r: f"{r.meta['timing_detail']['msPerChunk']:.0f}")
    row("overview sampling (s)", lambda r: f"{r.meta['overview']['seconds']:.1f}")
    row("ocean (overview)", lambda r: f"{(r.ov_h < r.meta['seaLevel']).mean() * 100:.0f}%")
    row("ground height p50 / p90 / p99 / max (overview land)",
        lambda r: "/".join(f"{v:.0f}" for v in np.percentile(r.ov_h[r.ov_h >= r.meta['seaLevel']], [50, 90, 99, 100])))
    row("highest block in the detail square", lambda r: f"{r.surface.max():.0f}")

    def slope(r):
        gz, gx = np.gradient(r.floor)
        s = np.hypot(gx, gz)
        land = r.floor > r.meta["seaLevel"]
        return f"{np.median(s[land]):.2f} / {(s[land] > 1).mean() * 100:.0f}%"
    row("detail slope median / share steeper than 45 deg", slope)
    row("biomes seen (overview)", lambda r: str(len(np.unique(r.ov_b))))
    row("spawn", lambda r: f"{r.meta['spawn']['x']} {r.meta['spawn']['y']} {r.meta['spawn']['z']} "
                           f"{r.meta['spawn']['biome'].replace('minecraft:', '')} on "
                           f"{r.meta['spawn']['ground'].replace('minecraft:', '')}")
    row("structures started in the detail square", lambda r: str(len(r.meta["structures"])))
    (DOCS / "numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("images in", DOCS)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--detail", nargs=2, type=int, default=[0, 0], help="detail square centre, in chunks")
    p.add_argument("--detail-chunks", type=int, default=64)
    p.add_argument("--warmup", type=int, default=16)
    p.add_argument("--overview", nargs=2, type=int, default=[16384, 32])
    p.add_argument("--height", type=int, default=640)
    p.add_argument("names", nargs="*", help="only these runs (default: all three)")
    p.set_defaults(fn=prepare)
    p = sub.add_parser("run")
    p.add_argument("name", choices=NAMES)
    p.add_argument("--profile", action="store_true", help="record a JFR profile into runs/eval/<name>/eval.jfr")
    p.set_defaults(fn=run)
    p = sub.add_parser("render")
    p.add_argument("names", nargs="*")
    p.set_defaults(fn=render)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
