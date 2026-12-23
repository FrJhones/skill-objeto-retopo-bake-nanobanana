"""Câmeras, profundidade e pesos de projeção compartilhados por 05_vistas.py e 07_projetar.py"""
from common import *
from scipy import ndimage as ndi
FIXAS = [(0, 12), (90, 12), (180, 12), (270, 12)]
CAND = [(z, e) for e in (-35, 45) for z in range(0, 360, 45)] + [(z, 10) for z in range(45, 360, 90)] + [(0, 89), (0, -89)]
def enquadre(objs):
    V = np.concatenate([coords(o.data) for o in objs]); c = (V.min(0) + V.max(0)) / 2; r = 0
    for az, el in FIXAS + CAND:
        _, x, y = view_dirs(az, el); r = max(r, np.abs((V - c) @ x).max(), np.abs((V - c) @ y).max())
    return c, float(2 * r * 1.04)
def profundidade(W, objs, c, scale, az, el, res, tag):
    lo = np.asarray(c) - scale; m = emit_material("posv", pos_socket(lo.tolist(), scale * 2)); old = [o.data.materials[0] if o.data.materials else None for o in objs]
    for o in objs: assign(o, m)
    clear_rig(); ortho_camera(c, scale, scale * 3, az, el); f = W.p("tmp", f"pos_{tag}.exr"); render(f, res, 1, exr=True); A = read_float(f)
    for o, q in zip(objs, old):
        if q: assign(o, q)
    d, _, _ = view_dirs(az, el); return np.where(A[..., 3] > .5, (A[..., :3] * scale * 2 + lo - c) @ d, -1e9), A[..., 3] > .5
def pesos(P, N, depth, alpha, c, scale, az, el, res):
    """para cada texel: coordenada (x,y) na vista e peso (0 = não visto)"""
    d, x, y = view_dirs(az, el); Q = P - c; px = scale / res; u = (Q @ x / scale + .5) * res - .5; v = (.5 - Q @ y / scale) * res - .5
    iu, iv = np.round(u).astype(int).clip(0, res - 1), np.round(v).astype(int).clip(0, res - 1); f = N @ d
    vis = np.abs(depth[iv, iu] - Q @ d) < px * (2 + 2.5 / np.maximum(f, .2)); mx = ndi.maximum_filter(depth, 5); mn = ndi.minimum_filter(depth, 5)
    borda = (mx - mn) > 14 * px; w = np.where(vis & (f > .15), np.clip(f, 0, 1) ** 4, 0); return u, v, w * np.where(borda[iv, iu], .06, 1.0)
def amostra(img, u, v): return np.stack([ndi.map_coordinates(img[..., k], [v, u], order=1, mode="nearest") for k in range(img.shape[2])], 1)
def cam_texto(az, el):
    if el > 80: return "TOP view (looking straight down)"
    if el < -80: return "BOTTOM view (looking straight up)"
    n = {0: "FRONT", 45: "FRONT-RIGHT", 90: "RIGHT SIDE", 135: "BACK-RIGHT", 180: "BACK", 225: "BACK-LEFT", 270: "LEFT SIDE", 315: "FRONT-LEFT"}[az]
    return n + (" view" if abs(el) <= 15 else " view from above" if el > 0 else " view from below")
