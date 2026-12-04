"""Quick look at the terrain height field without the game: python tools/preview.py [size] [stride] [height]
Writes tools/out/preview_*.png (hillshaded height, and the biome-parameter fields)."""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from worldgen import df as D, terrain  # noqa: E402
from worldgen.sim import Sim  # noqa: E402
from render import hillshade_rgb  # noqa: E402

size = int(sys.argv[1]) if len(sys.argv) > 1 else 16384
stride = int(sys.argv[2]) if len(sys.argv) > 2 else 32
height = int(sys.argv[3]) if len(sys.argv) > 3 else 640
cx = int(sys.argv[4]) if len(sys.argv) > 4 else 0
cz = int(sys.argv[5]) if len(sys.argv) > 5 else 0

p = D.Pack()
shared = terrain.build_shared(p)
router = terrain.build_variant(p, shared, height)
n = size // stride
xs = cx - size // 2 + np.arange(n) * stride
zs = cz - size // 2 + np.arange(n) * stride
X, Z = np.meshgrid(xs.astype(np.float64), zs.astype(np.float64))
sim = Sim(p.files, p.noises, seed=int(sys.argv[6]) if len(sys.argv) > 6 else 1)
t = time.time()
H = sim.eval(router["height"], X, Z)
print(f"eval {n}x{n} in {time.time()-t:.1f}s")
pct = np.percentile(H, [1, 5, 25, 50, 75, 95, 99, 99.9])
print("H percentiles 1/5/25/50/75/95/99/99.9:", np.round(pct, 1))
print("ocean fraction:", np.mean(H < 63).round(3), " >200:", np.mean(H > 200).round(3), " >350:", np.mean(H > 350).round(3))
out = Path(__file__).parent / "out"
out.mkdir(exist_ok=True)
img = hillshade_rgb(H, stride, sea=63, top=terrain.VARIANTS[height]["top"])
Image.fromarray(img).save(out / f"preview_height_{size}_{stride}.png")
for name in ["temperature", "vegetation", "continents", "erosion", "ridges"]:
    v = sim.eval(router[name], X, Z)
    print(name, np.round(np.percentile(v, [1, 25, 50, 75, 99]), 3))
    g = np.clip((v + 1) / 2 * 255, 0, 255).astype(np.uint8)
    Image.fromarray(g).save(out / f"preview_{name}.png")
