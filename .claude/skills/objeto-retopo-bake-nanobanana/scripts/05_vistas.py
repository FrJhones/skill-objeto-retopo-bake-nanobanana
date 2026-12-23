"""Monta a folha 2x2 de vistas que o Nano Banana vai pintar. Lote 1 = quatro lados. Lotes 2+ = as quatro vistas que mais cobrem o que
ainda falta, já com a textura atual aplicada; a máscara libera só o que falta. Saída: ia/loteN_<mapa>_base.png, _mask.png, _prompt.txt"""
from vistas_lib import *
from PIL import Image
p = parser(__doc__); p.add_argument("--lote", type=int, default=1); p.add_argument("--mapa", default="albedo", choices=["albedo", "roughness", "metallic"]); p.add_argument("--celula", type=int, default=1024)
p.add_argument("--descricao", help="o que é o objeto, materiais e cores (guardado p/ os próximos lotes)"); p.add_argument("--estilo"); a = p.parse_args(); W = Work(a.work); cfg = W.load("ia/config.json")
for k in ("descricao", "estilo"):
    if getattr(a, k): cfg[k] = getattr(a, k)
if not cfg.get("descricao"): raise SystemExit("Informe --descricao na primeira vez")
R = a.celula; open_blend(W.p("low.blend")); L = meshes("low_"); c, scale = enquadre(L); T = np.load(W.p("tmp", "texels.npz")); mask = T["mask"]; P, N = T["pos"][mask], T["nrm"][mask]
cov_f = W.p("tmp", f"cov_{a.mapa}.npy"); cov = np.load(cov_f) if a.lote > 1 and os.path.exists(cov_f) else np.zeros(mask.shape, bool)
lotes = cfg.setdefault("lotes", {})
if str(a.lote) in lotes and a.mapa != "albedo": vs = [tuple(v) for v in lotes[str(a.lote)]]         # roughness/metallic reutilizam as vistas do albedo
elif a.lote == 1: vs = FIXAS
else:
    idx = np.random.default_rng(0).choice(len(P), min(120000, len(P)), replace=False); falta = ~cov[mask][idx]; ga = {}
    for v in CAND: dp, al = profundidade(W, L, c, scale, *v, 512, "c"); ga[v] = pesos(P[idx], N[idx], dp, al, c, scale, *v, 512)[2] > .02
    vs = []
    for _ in range(4): v = max(ga, key=lambda k: (ga[k] & falta).sum()); vs.append(v); falta &= ~ga.pop(v)
lotes[str(a.lote)] = vs
# material: cinza sombreado onde falta pintar; cor pura (sem luz) onde já há textura
m = material("base", (.62, .62, .62, 1), .8); nt = m.node_tree; out = nt.nodes["Material Output"]; b = nt.nodes["Principled BSDF"]
def tex(path, data=True):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path); t.image.colorspace_settings.name = "Non-Color" if data else "sRGB"; return t
q = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tex(W.p("tex", "normal.png")).outputs[0], q.inputs["Color"]); nt.links.new(q.outputs[0], b.inputs["Normal"])
at = tex(W.p("tex", "ao.png")); mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.inputs[0].default_value = 1; nt.links.new(at.outputs[0], mul.inputs[0]); mul.inputs[6].default_value = (.2, .2, .2, 1); mul.inputs[7].default_value = (.62, .62, .62, 1); nt.links.new(mul.outputs[2], b.inputs["Base Color"])
cor = W.p("tex", "albedo.png") if a.mapa != "albedo" and a.lote == 1 else W.p("tex", f"{a.mapa}.png")
usa = np.ones(mask.shape, bool) if (a.mapa != "albedo" and a.lote == 1) else cov
if usa.any() and os.path.exists(cor):
    f = W.p("tmp", "usa.png"); Image.fromarray((pad(usa, mask) * 255).astype(np.uint8)).save(f); e = nt.nodes.new("ShaderNodeEmission"); nt.links.new(tex(cor, False).outputs[0], e.inputs[0]); mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex(f).outputs[0], mx.inputs[0]); nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(e.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs[0])
BG = 200; folha = np.full((2 * R, 2 * R, 3), BG, np.uint8); mk = np.zeros((2 * R, 2 * R), np.uint8)
for i, (az, el) in enumerate(vs):
    dp, al = profundidade(W, L, c, scale, az, el, R, f"L{a.lote}_{i}"); np.savez_compressed(W.p("tmp", f"vista_{a.lote}_{i}.npz"), depth=dp.astype(np.float32), alpha=al)
    for o in L: assign(o, m)
    clear_rig(); studio(c, scale, az); ortho_camera(c, scale, scale * 3, az, el); f = W.p("tmp", f"v{i}.png"); render(f, R, 32); im = np.asarray(Image.open(f).convert("RGBA"), np.float32); k = im[..., 3:] / 255
    y0, x0 = i // 2 * R, i % 2 * R; folha[y0:y0 + R, x0:x0 + R] = im[..., :3] * k + BG * (1 - k)
    if a.lote == 1: q_ = ndi.binary_dilation(al, iterations=3)
    else:                                                              # pixels cujo texel ainda não tem cor confiável
        u, v, w = pesos(P, N, dp, al, c, scale, az, el, R); g = np.zeros((R, R), bool); s = (w > 0) & ~cov[mask]; g[np.round(v[s]).astype(int).clip(0, R - 1), np.round(u[s]).astype(int).clip(0, R - 1)] = 1
        q_ = ndi.binary_dilation(ndi.binary_closing(g, iterations=2), iterations=5) & ndi.binary_dilation(al, iterations=3)
    mk[y0:y0 + R, x0:x0 + R] = q_ * 255
n = f"lote{a.lote}_{a.mapa}"; Image.fromarray(folha).save(W.p("ia", n + "_base.png")); Image.fromarray(mk).save(W.p("ia", n + "_mask.png"))
onde = "top-left, top-right, bottom-left, bottom-right".split(", "); vista = "; ".join(f"{o}: {cam_texto(*v)}" for o, v in zip(onde, vs))
cab = f"Edit the first image. It is a 2x2 sheet with four orthographic renders of ONE single 3D object seen from different sides ({vista}). Object: {cfg['descricao']}\n"
regras = """Hard constraints (the result is projected back onto the 3D mesh, so every pixel must stay registered):
- Keep the exact silhouette, position, scale and camera of each of the four views. Do not move, redraw, add or remove any part. No new branches, leaves, props or ground.
- Follow the relief already visible in the render: paint details where the form shows them.
- All four views show the same object: same materials, same colors, same pattern scale in all of them.
- Keep the plain grey background. No text, labels, borders or watermarks.
"""
if a.mapa == "albedo":
    corpo = ("Paint the object's surface material over the grey clay render.\n" if a.lote == 1 else "Some areas are already painted (flat color) and some are still unpainted grey clay. Paint ONLY the grey unpainted areas and leave the already painted areas untouched, continuing the neighbouring colors and patterns seamlessly.\n") + regras + "- Output is an ALBEDO / base color map: flat even lighting, no cast shadows, no highlights, no reflections, no directional light. Remove the grey shading of the clay render.\n" + (f"Style: {cfg['estilo']}\n" if cfg.get("estilo") else "")
else:
    esc = dict(roughness="ROUGHNESS map: pure greyscale, white = fully matte/rough, black = mirror-smooth. Typical values: raw wood or paper 0.8-0.95, painted wood 0.5-0.7, worn metal 0.35-0.5, polished metal 0.15-0.3", metallic="METALLIC map: strictly black (non-metal) or white (bare metal), no greys except rust transitions")[a.mapa]
    corpo = f"Convert the painted object into its PBR {esc}. Judge each material from its color. No lighting, no shading.\n" + regras
open(W.p("ia", n + "_prompt.txt"), "w").write(cab + corpo + "If more images are attached, they are color and material references only: never copy their shapes or layout.\n"); W.save("ia/config.json", cfg); print("LOTE", n, vs, "| área liberada pela máscara: %.1f%%" % (100 * (mk > 0).mean()))
