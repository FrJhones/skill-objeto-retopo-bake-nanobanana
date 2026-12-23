"""Aplica uma textura que a IA pintou DIRETO na UV: confere o encaixe das ilhas, descarta a borda que pegou fundo, completa pelo vizinho em 3D
e suaviza a diferença de cor entre ilhas que se tocam no modelo. Saída: tex/<mapa>.png, tex/<mapa>_original.png e aplicar_<mapa>.json"""
from common import *
from PIL import Image
from scipy import ndimage as ndi
from scipy.optimize import minimize
from scipy.spatial import cKDTree
p = parser(__doc__); p.add_argument("--img", required=True); p.add_argument("--mapa", default="albedo"); p.add_argument("--min-encaixe", type=float, default=.93); p.add_argument("--forcar", action="store_true")
p.add_argument("--retoque", action="store_true", help="dois materiais, claro sobre escuro (casca/madeira, tinta/metal): desmancha em lascas o corte seco nas costuras, tira o claro de onde não deve estar e iguala o tom do escuro")
p.add_argument("--lascas", type=float, default=.03, help="com --retoque: comprimento máximo das lascas, em fração da altura"); p.add_argument("--claro-ate", type=float, default=.05, help="com --retoque: até que distância do corpo, em fração da altura, o material claro pode avançar nos apêndices"); p.add_argument("--base", type=float, default=0, help="com --retoque: fração da altura, a partir do chão, sem material claro")
p.add_argument("--costura", type=float, default=60, help="alcance em pixels do ajuste de cor nas costuras; 0 desliga"); a = p.parse_args(); W = Work(a.work)
T = np.load(W.p("tmp", "texels.npz")); mask = T["mask"]; S = mask.shape[0]; g = np.asarray(Image.open(W.p("tmp", "guia_mask.png")).resize((S, S), Image.BILINEAR)) > 127
src = Image.open(a.img).convert("RGB"); prop = src.width / src.height; I = np.asarray(src.resize((S, S), Image.LANCZOS)).astype(np.float32)
esc = I.max(2)                                                          # fundo = preto/quase preto ligado às áreas livres; sulcos escuros dentro da ilha não contam
fig = ndi.binary_fill_holes(ndi.binary_opening(esc > 34, iterations=1))
mi, mg = ndi.binary_erosion(g, iterations=3), ndi.binary_dilation(g, iterations=12)   # tolera borda macia e tinta passando um pouco da ilha
def encaixe(f): return float(1 - (mi & ~f).sum() / mi.sum() - (f & ~mg).sum() / max((~mg).sum(), 1))

A = ndi.gaussian_filter(g.astype(np.float32), 5)[::8, ::8]; F = ndi.gaussian_filter(fig.astype(np.float32), 5)[::8, ::8]; h = (len(A) - 1) / 2
def warp(M, q, k, o): sx, sy = 1 + q[0] / 100, 1 + q[1] / 100; H = (M.shape[0] - 1) / 2; return ndi.affine_transform(M, [sy, sx], [H - sy * H + q[3] / k, H - sx * H + q[2] / k], order=o, mode="nearest")
erro = lambda q: float(((warp(F, q, 8, 1) - A) ** 2).sum()); z0 = [0, 0, 0, 0]
best = min((minimize(erro, [0, 0, x, y], method="Nelder-Mead", options=dict(initial_simplex=np.array([[0, 0, x, y], [2, 0, x, y], [0, 2, x, y], [0, 0, x + 24, y], [0, 0, x, y + 24]], float), maxiter=250)) for x, y in ((0, 0), (40, 0), (-40, 0), (0, 40), (0, -40))), key=lambda m: m.fun)
pr0, aj = encaixe(fig), z0
if best.fun < .97 * erro(z0): aj = [round(float(x), 2) for x in best.x]; I = np.stack([warp(I[..., k], aj, 1, 1) for k in range(3)], -1); fig = warp(fig.astype(np.float32), aj, 1, 1) > .5
pr = encaixe(fig); lb, n = ndi.label(g); por = ndi.mean(fig, lb, np.arange(1, n + 1)); tam = ndi.sum(g, lb, np.arange(1, n + 1)); grd = tam > .001 * g.sum(); n = int(grd.sum()); ruins = np.where((por < .85) & grd)[0]
r = dict(proporcao=round(prop, 3), encaixe_antes=round(pr0, 3), encaixe=round(pr, 3), ajuste_escala_xy_desloc_xy=aj, ilhas=n, ilhas_mal_preenchidas=len(ruins))
if pr < a.min_encaixe and not a.forcar: print("RECUSADA", r); raise SystemExit("As ilhas não batem com o guia: gere outra variação, ou --forcar para aplicar assim mesmo.")
# --- texels válidos: dentro da ilha; os 2 px de borda vêm misturados com o fundo e desenhariam uma linha na costura
dentro = ndi.binary_erosion(fig & g, iterations=2) & mask; P, N = T["pos"][mask], T["nrm"][mask]
# faces espremidas na UV (quase sem texels) mostrariam um pixel esticado: esses pixels também vêm dos vizinhos em 3D
open_blend(W.p("low.blend")); esp = np.zeros((S, S), bool); fs = [(np.array([o.data.uv_layers.active.data[l].uv[:] for l in f.loop_indices]), f.area) for o in meshes("low_") for f in o.data.polygons]
au = np.array([abs(sum(q[i][0] * q[(i + 1) % len(q)][1] - q[(i + 1) % len(q)][0] * q[i][1] for i in range(len(q)))) / 2 for q, _ in fs]); a3 = np.array([x for _, x in fs]); ruim = np.where(au / np.maximum(a3, 1e-15) < .05 * au.sum() / a3.sum())[0]
for i in ruim: q = fs[i][0] * S; x0, y0 = int(q[:, 0].min()) - 1, int(S - q[:, 1].max()) - 1; x1, y1 = int(q[:, 0].max()) + 2, int(S - q[:, 1].min()) + 2; esp[max(y0, 0):y1, max(x0, 0):x1] |= (x1 - x0) * (y1 - y0) < 400
r["faces_espremidas"] = len(ruim); dentro &= ~esp; ok = dentro[mask]; lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4); enc = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
X = lin((I[mask] / 255).clip(0, 1)).astype(np.float32); esq = float(np.ptp(P, axis=0).max())
def completa(X, ok):
    t = cKDTree(np.c_[P[ok] / esq, N[ok] * .02]); d, j = t.query(np.c_[P[~ok] / esq, N[~ok] * .02], k=8, workers=-1); w = 1 / (d + 1e-5) ** 2; Y = X.copy(); Y[~ok] = (X[ok][j] * w[..., None]).sum(1) / w.sum(1, keepdims=True); return Y
bruto = completa(X, ok); X = np.log(bruto + .01)                         # log: o ajuste vira ganho de cor e não estoura
# --- costuras: pares de texels de borda vizinhos em 3D e distantes na UV
li, ni = ndi.label(mask); L_ = li[mask]; yx = np.argwhere(mask); dist = ndi.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1][mask]; bo = np.where(dist < 3)[0]; tx = np.median(np.linalg.norm(np.diff(P[:200000], axis=0), axis=1))
def pares():
    t = cKDTree(P[bo]); d, j = t.query(P[bo], k=24, distance_upper_bound=tx * 5, workers=-1); jj = np.where(np.isfinite(d), j, 0); b = bo[jj]; far = np.isfinite(d) & (np.abs(yx[b] - yx[bo][:, None]).max(2) > 12) & ((N[b] * N[bo][:, None]).sum(2) > .2); k = far.argmax(1); q = far.any(1); return bo[q], b[np.arange(len(bo)), k][q]
i1, i2 = pares()
def degrau(X): return round(float(np.abs(enc(np.exp(X[i1]) - .01) - enc(np.exp(X[i2]) - .01)).mean() * 255), 2) if len(i1) else 0.0
cx = ndi.find_objects(li)
def borrar(X, s):                                                        # média local só com texels da mesma ilha
    M = np.zeros(mask.shape + (X.shape[1],), np.float32); M[mask] = X; O = np.zeros_like(M)
    for q, sl in enumerate(cx):
        m = li[sl] == q + 1; w = ndi.gaussian_filter(m.astype(np.float32), s, mode="constant") + 1e-5
        for k in range(X.shape[1]): O[sl][..., k][m] = (ndi.gaussian_filter(M[sl][..., k] * m, s, mode="constant") / w)[m]
    return O[mask]
r["degrau_costura_antes"] = degrau(X)
if a.retoque:
    pt = Image.new("L", (S, S), 0); from PIL import ImageDraw; dr = ImageDraw.Draw(pt)
    for o in meshes("low_"):
        at = o.data.attributes.get("parte"); uv = o.data.uv_layers.active.data
        if not at: continue
        bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); lay = bm.faces.layers.int["parte"]; falta = {f for f in bm.faces if f[lay] == 0}; grupos = []
        while falta:                                                    # corpo = só o maior pedaço contínuo; pedaços soltos marcados como corpo são pontas
            st = [falta.pop()]; g_ = []
            while st:
                f = st.pop(); g_.append(f)
                for h_ in {h for e in f.edges for h in e.link_faces} & falta: falta.discard(h_); st.append(h_)
            grupos.append(g_)
        corpo_f = {f.index for f in max(grupos, key=lambda c: sum(f.calc_area() for f in c))} if grupos else set(); bm.free()
        for f in o.data.polygons:
            if f.index not in corpo_f: q = [(uv[l].uv.x * S, (1 - uv[l].uv.y) * S) for l in f.loop_indices]; dr.polygon(q, fill=1, outline=1)
    apend = (ndi.mean(np.asarray(pt), li, np.arange(li.max() + 1)) > .5)[L_];      # por ilha: a borda não rasterizada contaria como corpo
    z = (P[:, 2] - P[:, 2].min()) / np.ptp(P[:, 2]); H = float(np.ptp(P[:, 2])); sm = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
    lum = lambda X: (enc((np.exp(X) - .01).clip(0, 1)) @ np.array([.3, .59, .11])) * 255
    rng = np.random.default_rng(4); ond = [(rng.normal(size=3), rng.uniform(0, 6.28)) for _ in range(9)]
    def ruido(Q):                                                        # 0..1, irregular, na escala de lascas
        v = sum(np.sin(Q @ (u / np.linalg.norm(u)) * 6.28 / (H * l) + f) for (u, f), l in zip(ond, (.05, .043, .036, .028, .024, .02, .016, .013, .011))); return np.clip(.5 + v / 6, 0, 1)
    # 1) tom do material escuro igual em todas as ilhas
    B = borrar(X, 8); cl = sm(lum(B), 105, 135); esc_ = cl < .05
    if esc_.mean() < .02 or (cl > .95).mean() < .02: print("AVISO: sem par claro/escuro nesta pintura; --retoque ignorado"); a.retoque = False
if a.retoque:
    ref = np.median(X[esc_], 0)
    for q in range(1, len(cx) + 1):
        k = L_ == q; e_ = k & esc_
        if e_.sum() < 60: continue
        dlt = ref - np.median(X[e_], 0); l_ = dlt.mean(); X[k] += ((dlt - l_) * .8 + l_ * .45) * (1 - cl[k])[:, None]
    # 2) claro fora do lugar (ponta de galho, raiz) vira material escuro, conservando o desenho do veio
    corpo = cKDTree(P[~apend]) if apend.any() and (~apend).any() else None; dc = np.zeros(len(P))
    if corpo is not None: dc[apend] = corpo.query(P[apend], workers=-1)[0] / H
    n_ = ruido(P); lim = a.claro_ate * (.4 + 1.2 * n_); fora = np.where(apend, sm(dc, lim, lim + .008), 0)
    if a.base: lb_ = a.base * (.6 + .8 * ruido(P * np.array([1, 1, .12]))); fora = np.maximum(fora, 1 - sm(z, lb_ - .006, lb_ + .006))
    m1 = fora * cl; X = X + m1[:, None] * (ref - B); r["claro_fora_do_lugar_pct"] = round(100 * float((m1 > .5).mean()), 2)
    # 3) corte seco claro/escuro numa costura: o escuro entra no claro em lascas; o comprimento de cada lasca depende do ponto da costura
    B = borrar(X, 8); l8 = lum(B); cl = sm(l8, 105, 135); l20 = lum(borrar(X, 20)); forte = (l20[i1] > 128) & (l20[i2] < 98) & (l8[i1] - l8[i2] > 32)      # só troca real de material, não sulco sombreado
    if forte.any():
        t = cKDTree(P[i1[forte]]); R = a.lascas * H; d, j = t.query(P, k=24, distance_upper_bound=R * 1.3, workers=-1); perto = np.isfinite(d[:, 0]); jj = np.where(np.isfinite(d), j, 0); w = np.isfinite(d) / (np.where(np.isfinite(d), d, 1) + H * .002); ww = w.sum(1, keepdims=True) + 1e-9
        Qp = (P[i1[forte]][jj] * w[..., None]).sum(1) / ww; alvo = (B[i2[forte]][jj] * w[..., None]).sum(1) / ww; comp = R * (.12 + .95 * ruido(Qp) ** 1.3); veio = (X - B).mean(1)
        m2 = (1 - sm(d[:, 0] / comp + np.clip(veio, -.4, .4) * .7, .82, 1.0)) * cl * perto; m2 = np.nan_to_num(m2); X = X + m2[:, None] * (alvo - B); r["lascas_pct"] = round(100 * float((m2 > .5).mean()), 2)
if a.costura and len(i1):
    for alc, s in ((a.costura, 10), (a.costura * .4, 3), (a.costura * .12, .8)):
        B = borrar(X, s); alvo = (B[i2] - B[i1]) / 2; D = np.zeros(mask.shape + (3,), np.float32); w = np.zeros(mask.shape, np.float32); D[tuple(yx[i1].T)] = alvo; w[tuple(yx[i1].T)] = 1; soma = np.zeros(mask.shape + (3,), np.float32)
        for q, sl in enumerate(cx):                                        # por ilha: difunde a correção da borda para dentro
            m = li[sl] == q + 1; ww = w[sl] * m
            if not ww.any(): continue
            dd, ix = ndi.distance_transform_edt(ww == 0, return_indices=True); base = D[sl][ix[0], ix[1]]; sg = max(1.0, s); gm = ndi.gaussian_filter(m.astype(np.float32), sg) + 1e-4
            for k in range(3): soma[sl][..., k][m] = (ndi.gaussian_filter(base[..., k] * m, sg) / gm * np.exp(-(dd / alc) ** 1.5))[m]
        X = X + soma[mask]
r["degrau_costura_depois"] = degrau(X); r["pintado_pct"] = round(100 * float(ok.mean()), 1); r["completado_pct"] = round(100 * float((~ok).mean()), 1)
def grava(V, nome):
    M = np.zeros(mask.shape + (3,), np.float32); M[mask] = enc(V.clip(0, 1)); o = Image.fromarray((pad(M, mask) * 255).round().astype(np.uint8)); (o if a.mapa == "albedo" else o.convert("L")).save(W.p("tex", nome))
grava(bruto, f"{a.mapa}_original.png"); grava(np.exp(X) - .01, f"{a.mapa}.png"); W.save(f"aplicar_{a.mapa}.json", r); print("APLICADA", r)
