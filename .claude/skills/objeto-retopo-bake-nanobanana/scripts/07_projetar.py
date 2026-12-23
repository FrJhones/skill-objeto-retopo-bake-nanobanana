"""Projeta as folhas pintadas de volta na UV, mistura as vistas, completa o que ninguém viu e mede tudo.
Saída: tex/<mapa>.png, projecao_<mapa>.json. Rode de novo depois de cada lote."""
from vistas_lib import *
from PIL import Image
from scipy.spatial import cKDTree
p = parser(__doc__); p.add_argument("--mapa", default="albedo"); p.add_argument("--min-iou", type=float, default=.95); p.add_argument("--forcar", action="store_true"); a = p.parse_args(); W = Work(a.work); cfg = W.load("ia/config.json")
open_blend(W.p("low.blend")); c, scale = enquadre(meshes("low_")); T = np.load(W.p("tmp", "texels.npz")); mask = T["mask"]; P, N = T["pos"][mask], T["nrm"][mask]; 
def figura(q):
    bg = np.median(np.r_[q[:20].reshape(-1, 3), q[-20:].reshape(-1, 3)], 0); return np.abs(q.astype(float) - bg).max(2) > 14
def alinhar(q, al):
    """sem máscara (Flow, app Gemini) a figura pode voltar alguns pixels deslocada ou em outra escala: acha escala e deslocamento pela silhueta"""
    from scipy.optimize import minimize
    R = al.shape[0]; A = ndi.gaussian_filter(al.astype(np.float32), 3)[::4, ::4]; F = ndi.gaussian_filter(figura(q).astype(np.float32), 3)[::4, ::4]; n = A.shape[0]; h = (n - 1) / 2
    def warp(M, p, o): sx, sy, dx, dy = 1 + p[0] / 100, 1 + p[1] / 100, p[2] / 4, p[3] / 4; return ndi.affine_transform(M, [sy, sx], [h - sy * h + dy, h - sx * h + dx], order=o, mode="nearest")
    e = lambda p: float(((warp(F, p, 1) - A) ** 2).sum()); best = min((minimize(e, [0, 0, x, y], method="Nelder-Mead", options=dict(initial_simplex=np.array([[0, 0, x, y], [2, 0, x, y], [0, 2, x, y], [0, 0, x + 12, y], [0, 0, x, y + 12]], float), maxiter=250)) for x, y in ((0, 0), (16, 0), (-16, 0), (0, 16), (0, -16))), key=lambda m: m.fun)
    if best.fun > .97 * e([0, 0, 0, 0]): return q, [0, 0, 0, 0]
    p = best.x; H = (R - 1) / 2; sx, sy = 1 + p[0] / 100, 1 + p[1] / 100
    return np.stack([ndi.affine_transform(q[..., k].astype(np.float32), [sy, sx], [H - sy * H + p[3], H - sx * H + p[2]], order=1, mode="nearest") for k in range(3)], -1).clip(0, 255).astype(np.uint8), [round(float(x), 2) for x in p]
C = np.zeros((len(P), 3)); Wt = np.zeros(len(P)); rep = {}
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4); enc = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
for l in sorted(cfg["lotes"], key=int):
    f = W.p("ia", f"lote{l}_{a.mapa}_ia.png")
    if not os.path.exists(f): continue
    b = np.asarray(Image.open(W.p("ia", f"lote{l}_{a.mapa}_base.png")).convert("RGB")); im = np.asarray(Image.open(f).convert("RGB").resize(b.shape[1::-1], Image.LANCZOS)); mk = np.asarray(Image.open(W.p("ia", f"lote{l}_{a.mapa}_mask.png"))) > 127; R = b.shape[0] // 2; antes = Wt > .02
    for i, (az, el) in enumerate(cfg["lotes"][l]):
        s = np.s_[i // 2 * R:(i // 2 + 1) * R, i % 2 * R:(i % 2 + 1) * R]; q = im[s]; z = np.load(W.p("tmp", f"vista_{l}_{i}.npz")); al = z["alpha"]
        q, aj = alinhar(q, al); fg = figura(q); band = ndi.binary_dilation(al, iterations=12) & ~ndi.binary_dilation(al, iterations=2)
        vaz = float((fg & band).sum() / max(band.sum(), 1)); perd = float((~fg & ndi.binary_erosion(al, iterations=2)).sum() / max(al.sum(), 1)); iou = 1 - vaz * band.sum() / max(al.sum(), 1) - perd      # silhueta devolvida x silhueta enviada
        rep[f"lote{l}_{i}"] = dict(vista=[az, el], silhueta=round(float(iou), 3), ajuste=aj)                       # ajuste: escala x%, escala y%, desloc. x, desloc. y em px
        if iou < a.min_iou and not a.forcar: rep[f"lote{l}_{i}"]["descartada"] = True; continue
        u, v, w = pesos(P, N, z["depth"], al, c, scale, az, el, R)
        if int(l) > 1: w = w * (ndi.map_coordinates(ndi.gaussian_filter(mk[s].astype(np.float32), 2), [v, u], order=1) ** 2) * np.where(antes, .15, 1)
        k = w > 0; C[k] += lin(amostra(q[..., :3].astype(np.float32) / 255, u[k], v[k])) * w[k, None]; Wt[k] += w[k]
cov = Wt > .02; X = np.zeros_like(C); ok = Wt > 1e-5
if not ok.any(): raise SystemExit("Nenhuma vista aceita: " + json.dumps(rep))
X[ok] = C[ok] / Wt[ok, None]
if (~ok).any():                                                        # nunca visto: média ponderada dos texels vizinhos em 3D com normal parecida
    s = scale; t = cKDTree(np.c_[P[ok] / s, N[ok] * .05]); d, j = t.query(np.c_[P[~ok] / s, N[~ok] * .05], k=8, workers=-1); w = 1 / (d + 1e-5) ** 2; X[~ok] = (X[ok][j] * w[..., None]).sum(1) / w.sum(1, keepdims=True)
g = enc(X.clip(0, 1)); I = np.zeros(mask.shape + (3,), np.float32); I[mask] = g; I = pad(I, mask); out = (I * 255).round().astype(np.uint8)
if a.mapa != "albedo": out = np.asarray(Image.fromarray(out).convert("L"))
Image.fromarray(out).save(W.p("tex", f"{a.mapa}.png")); cm = np.zeros(mask.shape, bool); cm[mask] = cov; np.save(W.p("tmp", f"cov_{a.mapa}.npy"), cm)
r = dict(coberto_pct=round(100 * float(cov.mean()), 1), visto_de_raspao_pct=round(100 * float((ok & ~cov).mean()), 1), completado_pct=round(100 * float((~ok).mean()), 1), vistas=rep); W.save(f"projecao_{a.mapa}.json", r); print("PROJ", r)
