"""--no-small-pad-vias: the no-via cells of small SMD pads (no KiCad needed):

    python3 test/t_small_pad_vias.py
"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.affinity import rotate  # noqa: E402
from shapely.geometry import box  # noqa: E402
from trouting.router import Router, short_side  # noqa: E402

fails = []


def check(what, got, want):
    ok = got == want or (isinstance(want, float) and abs(got - want) < 1e-6)
    print("%s %-62s %s" % ("ok  " if ok else "FAIL", what, got))
    if not ok:
        fails.append(what)


RES, W, H = 0.05, 200, 100       # a 10 x 5 mm grid, cell centres at (i + 0.5) * RES


class FakeBoard:
    def __init__(self, rules, pads):
        self.d = {"rules": rules}
        self.net_rule = [{"via_drill": 0.3, "width": 0.2}]
        self.terminals = {0: [{"items": pads}]}

    def cells_in(self, geom, layer):
        ys, xs = np.mgrid[0:H, 0:W]
        m = shapely.contains_xy(geom, (xs.ravel() + 0.5) * RES, (ys.ravel() + 0.5) * RES)
        return (np.nonzero(m)[0] + layer * W * H).astype(np.int32)


def pad(name, geom, pth=False):
    return {"kind": "pad", "name": name, "pth": pth, "geoms": {0: geom}}


def novia_after(rules, pads, escapes=True, via_pads=None):
    r = types.SimpleNamespace(b=FakeBoard(rules, pads), nets=[0], novia={0: np.zeros(0, np.int32)}, via_pads=via_pads or {},
                              pad_via_kept={}, pad_via_blocked={}, pad_escapes=lambda n, it, w: escapes)
    Router.keep_vias_out_of_small_pads(r)
    return r


small = box(2.0, 2.0, 2.5, 3.0)           # 0.5 x 1.0 mm
big = box(6.0, 1.0, 8.0, 3.0)             # 2 x 2 mm
check("short side of a rectangle", short_side(small), 0.5)
check("short side of a rotated rectangle", round(short_side(rotate(small, 45)), 6), 0.5)
check("a point has no area: inf", short_side(shapely.Point(1, 1)), float("inf"))

off = novia_after({}, [pad("U1.1", small)])
check("option off: nothing added", len(off.novia[0]), 0)

on = novia_after({"no_via_pad_mm": 1.5, "no_via_pad_extra": 0.05}, [pad("U1.1", small), pad("U1.2", big), pad("U1.3", small, pth=True)])
cells = set(on.novia[0].tolist())
inside = lambda x, y: int(y / RES) * W + int(x / RES) in cells
check("a cell inside the small pad is no-via", inside(2.2, 2.5), True)
check("a cell 0.15 mm beside it (hole radius 0.15 + 0.05) is no-via", inside(2.5 + 0.15, 2.5), True)
check("a cell 0.3 mm beside it is free", inside(2.5 + 0.3, 2.5), False)
check("the big pad is not touched", inside(7.0, 2.0), False)
check("a through-hole pad is not touched", len(on.pad_via_blocked), 0)

blocked = novia_after({"no_via_pad_mm": 1.5}, [pad("U1.1", small)], escapes=False)
check("a small pad no track can leave is listed", blocked.pad_via_blocked, {0: ["U1.1"]})
kept = novia_after({"no_via_pad_mm": 1.5}, [pad("U1.1", small)], escapes=False, via_pads={0: ["U1.1"]})
check("a pad exposed_pads lets keep its via is listed as kept, not blocked", (kept.pad_via_kept, kept.pad_via_blocked, len(kept.novia[0])),
      ({0: ["U1.1"]}, {}, 0))

if fails:
    sys.exit("FAILED: " + ", ".join(fails))
print("all ok")
