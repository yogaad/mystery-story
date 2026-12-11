"""Save the thumbnail frame (first 0.3 s of the video) as a 1080x1920 PNG cover for upload.
Run: python3 tools/scenes/thumbnail_cover.py [project_id] [time]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from mha import store  # noqa: E402
from mha.engine import raster  # noqa: E402
from mha.engine.evaluate import frame_plan  # noqa: E402

if __name__ == "__main__":
    pid = sys.argv[1] if len(sys.argv) > 1 else "mary-celeste-rough-cut"
    t = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15
    p = store.load(pid)
    A = raster.Assets()
    im = raster.draw_frame(frame_plan(p, t, 1080, 1920), 1080, 1920, A)
    out = os.path.join(store.project_dir(pid), "thumbnail.png")
    im.convert("RGB").save(out, optimize=True)
    print(out, "missing:", sorted(A.missing) or "-")
