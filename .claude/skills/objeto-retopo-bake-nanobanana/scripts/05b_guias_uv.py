"""Guias para a IA pintar DIRETO na UV: 1 mapa de regiões (sem texto), 2 wireframe, 3 relevo, 4 modelo em 3D (clay + mesmas cores do mapa).
Rode 03_uv.py com --por-partes antes: ilhas grandes e em pé. Ilhas minúsculas saem do guia; 07b_aplicar_uv.py as completa pelas vizinhas em 3D.
Saída: guias/*.png e guias/guias.json"""
from common import *
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import colorsys
p = parser(__doc__); p.add_argument("--nome", default="objeto"); p.add_argument("--res", type=int, default=4096); p.add_argument("--min-ilha", type=float, default=.002, help="menor ilha mostrada, em fração da área ocupada")
p.add_argument("--base", type=float, default=0, help="fração da altura que vira uma região própria (raízes, pés, rodapé). 0 = não separar"); p.add_argument("--material", nargs="*", default=[], help="objeto de várias peças: uma cor por material, pelos números de scan.png. Ex.: madeira=00-14,20 ferro=15-19"); a = p.parse_args(); W = Work(a.work); S = a.res
open_blend(W.p("low.blend")); L = meshes("low_"); lo, hi = bounds(L); H = hi[2] - lo[2]
CORES = [(.27, .45, .80), (.08, .78, .92), (.58, .60, .88), (.82, .55, .85), (.0, .70, .85), (.49, .60, .85)]      # matiz, saturação, valor
NOMES = ["GREEN", "ORANGE / YELLOW", "BLUE", "PINK / PURPLE", "RED", "CYAN"]; peca = {}; mats = [x.split("=")[0] for x in a.material]
if len(mats) > len(CORES): raise SystemExit("No máximo 6 materiais: junte os parecidos.")
for k, x in enumerate(a.material):
    for t in x.split("=")[1].split(","): i, _, j = t.partition("-"); peca.update({f"low_{n:02d}": k for n in range(int(i), int(j or i) + 1)})
falta = [o.name for o in L if mats and o.name not in peca]
if falta: raise SystemExit("Peças sem material: " + " ".join(falta))
polys = []; ilha = []; classe = []; seams = []; lines = []
for o in L:
    me = o.data; bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active; at = bm.faces.layers.int.get("parte"); seen = set()
    baixa = {k for k in {f[at] for f in bm.faces} if at and k and np.mean([(f.calc_center_median().z - lo[2]) / H for f in bm.faces if f[at] == k]) < a.base * 1.6} if at else set()      # parte inteira rente ao chão = raiz
    for f0 in bm.faces:
        if f0 in seen: continue
        st, k = [f0], len(ilha) and max(ilha) + 1; seen.add(f0)
        while st:
            f = st.pop(); polys.append([(l[uvl].uv.x, 1 - l[uvl].uv.y) for l in f.loops]); ilha.append(k); z = (f.calc_center_median().z - lo[2]) / H; classe.append(peca[o.name] if mats else 2 if z < a.base or (at and f[at] in baixa) else (1 if at and f[at] else 0)); n = f.loops
            for l in f.loops:
                u, v = l[uvl].uv, l.link_loop_next[uvl].uv; q = [(u.x, 1 - u.y), (v.x, 1 - v.y)]; r = l.link_loop_radial_next; junto = r is not l and (r.link_loop_next[uvl].uv - u).length < 1e-6 and (r[uvl].uv - v).length < 1e-6
                (lines if junto else seams).append(q)
                if junto and r.face not in seen: seen.add(r.face); st.append(r.face)
    bm.free()
ilha = np.array(ilha); classe = np.array(classe); PA = [np.array(q) for q in polys]
ar = np.array([abs(sum(q[i][0] * q[(i + 1) % len(q)][1] - q[(i + 1) % len(q)][0] * q[i][1] for i in range(len(q)))) / 2 for q in PA]); ai = np.bincount(ilha, ar); vis = ai > a.min_ilha * ar.sum(); rng = np.random.default_rng(3)
tom = {(k, c): tuple(int(255 * x) for x in colorsys.hsv_to_rgb((CORES[c][0] + rng.uniform(-.035, .035)) % 1, CORES[c][1] * rng.uniform(.8, 1.05), CORES[c][2] * rng.uniform(.8, 1.05))) for k in range(len(ai)) for c in range(len(CORES))}
FUNDO = (24, 24, 28); reg = Image.new("RGB", (S, S), FUNDO); lab = Image.new("I", (S, S), 0); d, e = ImageDraw.Draw(reg), ImageDraw.Draw(lab); cor = []
for i, q in enumerate(PA):
    cor.append(tom[ilha[i], classe[i]]); z = [tuple(x * S for x in t) for t in q]
    if vis[ilha[i]]: d.polygon(z, fill=cor[-1], outline=cor[-1]); e.polygon(z, fill=int(ilha[i]) + 1, outline=int(ilha[i]) + 1)
reg.save(W.p("guias", f"{a.nome}_1_mapa_regioes.png")); lab = np.asarray(lab); m = lab > 0
wire = Image.new("RGB", (S, S), (0, 0, 0)); d = ImageDraw.Draw(wire)
for g, c, w in ((lines, (150, 150, 150), 2), (seams, (235, 40, 40), 5)):
    for u, v in g:
        x, y = [min(S - 1, max(0, int((u[i] + v[i]) / 2 * S))) for i in (0, 1)]
        if m[max(0, y - 3):y + 4, max(0, x - 3):x + 4].any(): d.line([(u[0] * S, u[1] * S), (v[0] * S, v[1] * S)], fill=c, width=w)
wire.save(W.p("guias", f"{a.nome}_2_wireframe.png"))
# relevo sem direção de luz: oclusão x curvatura tirada da normal (vales escuros, arestas claras)
T = Image.open(W.p("tex", "normal.png")).convert("RGB"); N = np.asarray(T).astype(np.float32) / 127.5 - 1; s = N.shape[0]; mm = np.load(W.p("tmp", "texels.npz"))["mask"]; X, Y = N[..., 0] * mm, N[..., 1] * mm; cv = 0
for g, w in ((1.2, .5), (4, 1.6), (10, 3.2)): cv = cv + w * (ndi.gaussian_filter(X, g, order=(0, 1)) - ndi.gaussian_filter(Y, g, order=(1, 0)))
ei = ndi.binary_erosion(mm, iterations=3); cv = np.where(ei, cv, 0); cv = cv / (np.percentile(np.abs(cv[ei]), 97) + 1e-9); ao = np.asarray(Image.open(W.p("tex", "ao.png")).convert("L")).astype(np.float32) / 255
r = np.clip((.38 + .34 * ao) * (1 + .5 * np.clip(cv, -1.3, 1.3)), .06, 1); r = np.asarray(Image.fromarray((r * 255).astype(np.uint8)).resize((S, S), Image.LANCZOS)); Image.fromarray(np.where(m, r, 0).astype(np.uint8)).convert("RGB").save(W.p("guias", f"{a.nome}_3_relevo.png"))
# folha 3D
c = (lo + hi) / 2; sz = float(np.linalg.norm(hi - lo)); clay = material("clay", (.62, .6, .58, 1), .7); nt = clay.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(W.p("tex", "normal.png")); t.image.colorspace_settings.name = "Non-Color"; q = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(t.outputs[0], q.inputs["Color"]); nt.links.new(q.outputs[0], nt.nodes["Principled BSDF"].inputs["Normal"])
full = Image.new("RGB", (2048, 2048), FUNDO); d = ImageDraw.Draw(full)
for i, z in enumerate(PA): d.polygon([tuple(x * 2048 for x in t) for t in z], fill=cor[i], outline=cor[i])
full.save(W.p("tmp", "regioes_todas.png")); cm = material("reg", rough=1); nt = cm.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(W.p("tmp", "regioes_todas.png")); nt.links.new(t.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"]); ps = []
ext = max(np.ptp(np.concatenate([coords(o.data) for o in L]) @ np.array(view_dirs(z, 8)[k])) for z in (0, 45, 90, 180) for k in (1, 2))
for mt in (clay, cm):
    for o in L: assign(o, mt)
    for az in (0, 45, 90, 180): clear_rig(); studio(c, sz, az); ortho_camera(c, ext * 1.08, sz * 2, az, 8); ps.append(W.p("tmp", f"g{len(ps)}.png")); render(ps[-1], 750, 24)
contact(ps, W.p("guias", f"{a.nome}_4_modelo_3d.png"), cols=4, cell=750)
Image.fromarray(np.where(m, 255, 0).astype(np.uint8)).save(W.p("tmp", "guia_mask.png")); j = dict(regioes={NOMES[c]: (mats[c] if mats else ("corpo", "apendices", "base")[c]) for c in sorted(set(classe.tolist()))}, ilhas=len(ai), ilhas_no_guia=int(vis.sum()), area_no_guia_pct=round(100 * float(ai[vis].sum() / ai.sum()), 1), res=S); W.save("guias/guias.json", j); print("GUIAS", j)
