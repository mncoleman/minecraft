"""python3 view.py module.function-list ... quick interior pictures. Used as a library."""
from walk import *


def room(w, x0, z0, x1, z1, F, name, px=22, H=5, step=5):
    """floor plan of a storey, lit, cut below the ceiling"""
    box = (x0, F - 1, z0, x1, F + 12, z1); p = f"{SCRATCH}/{name}.png"
    plan(w, box, p, px=px, cut_y=F + H, lit=True); label(p, box, px, step); return p


def inside(w, eye, look, name, r=26, W=1200, H=760, fov=88):
    b = (int(min(eye[0], look[0])) - r, int(eye[1]) - 14, int(min(eye[2], look[2])) - r, int(max(eye[0], look[0])) + r, int(eye[1]) + 34, int(max(eye[2], look[2])) + r)
    return shot(w, eye, look, f"{SCRATCH}/{name}.png", W=W, H=H, fov=fov, shadow=False, lit=True, box=b)
