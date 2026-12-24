"""--via-pad-gap: the no-via cells around pads (no KiCad needed):

    python3 test/t_via_pad_gap.py
"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import box  # noqa: E402
from trouting.router import Router  # noqa: E402

fails = []


def check(what, got, want):
    ok = got == want
    print("%s %-66s %s" % ("ok  " if ok else "FAIL", what, got))
    if not ok:
        fails.append(what)


RES, W, H = 0.05, 400, 200       # a 20 x 10 mm grid, cell centres at (i + 0.5) * RES


class FakeBoard:
    def __init__(self, rules, pads):
        self.d = {"rules": rules, "pads": pads}
        self.li = {"F.Cu": 0, "B.Cu": 1}
        self.ni = {"A": 0, "B": 1}
        self.WH = W * H
        self.net_rule = [{"via_d": 0.6, "width": 0.2}, {"via_d": 0.6, "width": 0.2}]
        self.terminals = {n: [{"items": [{"kind": "pad", "name": "%s.%s" % (p["ref"], p["num"]), "at": p["at"]}
                                         for p in pads if self.ni.get(p["net"]) == n]}] for n in (0, 1)}

    def cells_in(self, geom, layer):
        ys, xs = np.mgrid[0:H, 0:W]
        m = shapely.contains_xy(geom, (xs.ravel() + 0.5) * RES, (ys.ravel() + 0.5) * RES)
        return (np.nonzero(m)[0] + layer * W * H).astype(np.int32)


def pad(ref, num, net, x0, y0, x1, y1, pth=False):
    g = box(x0, y0, x1, y1)
    p = {"ref": ref, "num": num, "net": net, "at": [(x0 + x1) / 2, (y0 + y1) / 2], "shapes": {"F.Cu": [list(g.exterior.coords)]}}
    if pth:
        p["drill_r"] = 0.2
    return p


def run(rules, pads, walled=()):
    r = types.SimpleNamespace(b=FakeBoard(rules, pads), nets=[0, 1], novia={0: np.zeros(0, np.int32), 1: np.zeros(0, np.int32)},
                              via_pads={}, neck_w=[None, None], tight={}, gap_kept=[], gap_thermal=[],
                              pad_escapes=lambda n, it, w, safe=None: it["name"] not in walled)
    Router.keep_vias_off_pads(r)
    return r


def blocked(r, n, x, y):
    return int(y / RES) * W + int(x / RES) in set(r.novia[n].tolist())


RULES = {"via_pad_gap": [0.1, 0.4, 1.0]}
smd = pad("U1", "1", "A", 2.0, 2.0, 3.0, 3.0)
pth = pad("J1", "1", "A", 8.0, 2.0, 9.0, 3.0, pth=True)

off = run({}, [smd, pth])
check("option off: nothing added", len(off.novia[0]) + len(off.novia[1]), 0)

on = run(RULES, [smd, pth])
# a via of radius 0.3: its centre stays 0.4 from an own pad, 0.7 from another SMD pad, 1.3 from another through-hole pad
check("own net: a centre 0.35 beside the pad is refused", blocked(on, 0, 3.35, 2.5), True)
check("own net: 0.45 beside the pad is free", blocked(on, 0, 3.45, 2.5), False)
check("own net through-hole pad: 0.45 is free", blocked(on, 0, 9.45, 2.5), False)
check("other SMD pad: 0.65 is refused", blocked(on, 1, 3.65, 2.5), True)
check("other SMD pad: 0.75 is free", blocked(on, 1, 3.75, 2.5), False)
check("other through-hole pad: 1.25 is refused", blocked(on, 1, 10.25, 2.5), True)
check("other through-hole pad: 1.35 is free", blocked(on, 1, 10.35, 2.5), False)

walled = run(RULES, [smd, pth], walled=("U1.1",))
check("a pad no track can leave: its own net is as without the option", blocked(walled, 0, 3.35, 2.5), False)
check("... other nets keep their distance", blocked(walled, 1, 3.65, 2.5), True)
check("... and it is listed", walled.gap_kept, ["A:U1.1"])

# a chip with a thermal pad (2.5 x 2.5 mm) and two small pins
chip = [pad("U2", "1", "B", 12.0, 2.0, 12.3, 2.8), pad("U2", "2", "B", 12.0, 4.0, 12.3, 4.8),
        pad("U2", "3", "A", 13.5, 2.0, 16.0, 4.5)]
t = run(RULES, chip)
check("thermal pad: its own net may put vias in it", blocked(t, 0, 14.75, 3.25), False)
check("thermal pad: other nets keep their distance", blocked(t, 1, 16.65, 3.25), True)
check("thermal pad listed", t.gap_thermal, ["A:U2.3"])

# two pads 1.0 apart: no via between them, also sideways a little above the gap
two = [pad("R1", "1", "A", 2.0, 6.0, 2.8, 7.0), pad("R1", "2", "B", 3.8, 6.0, 4.6, 7.0)]
b = run(RULES, two)
check("between the two pads of a small part: refused for either net", (blocked(b, 0, 3.3, 7.2), blocked(b, 1, 3.3, 7.2)), (True, True))
check("well above the gap: free", blocked(b, 0, 3.3, 7.75), False)

if fails:
    sys.exit("FAILED: " + ", ".join(fails))
print("all ok")
