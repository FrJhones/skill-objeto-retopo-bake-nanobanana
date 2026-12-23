"""Transfere o detalhe da malha densa para a simplificada: normal (tangente, OpenGL) e AO. Cada componente só enxerga o seu par (bake por nome).
Também gera mapas internos de posição/normal por texel, usados na projeção da textura. Saída: tex/normal.png, tex/normal_directx.png, tex/ao.png, bake.png"""
from common import *
from PIL import Image
p = parser(__doc__); p.add_argument("--res", type=int, default=2048); p.add_argument("--extrusao", type=float, default=0, help="0 = automática (pelo desvio medido)"); p.add_argument("--amostras-ao", type=int, default=24)
a = p.parse_args(); W = Work(a.work); S = a.res; open_blend(W.p("low.blend")); L = meshes("low_")
with bpy.data.libraries.load(W.p("high.blend")) as (s, d): d.objects = [n for n in s.objects if n.startswith("high_")]
for o in d.objects: bpy.context.scene.collection.objects.link(o)
H = {o.name[5:]: o for o in d.objects}; lo, hi = bounds(L); size = float((hi - lo).max()) * 1.02; org = ((lo + hi) / 2 - size / 2).tolist()
sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.use_denoising = False; b = sc.render.bake; b.margin = 0; b.use_clear = False
def bake(kind, objs, samples, sel, make, fl=True):
    im = bpy.data.images.new(kind + "_im", S, S, alpha=True, float_buffer=fl); im.colorspace_settings.name = "Non-Color"; im.generated_color = (0, 0, 0, 0); sc.cycles.samples = samples
    for o in objs:
        m = make(); assign(o, m); t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im; m.node_tree.nodes.active = t; n = o.name[4:]; activate(o); kw = {}
        for k, h in H.items(): h.hide_render = (k != n) if kind == "NORMAL" else (sel is False)
        for q in objs: q.hide_render = q != o
        if sel:
            h = H[n]; assign(h, clay); h.select_set(True); ext = a.extrusao or EXT[n]; kw = dict(use_selected_to_active=True, cage_extrusion=ext, max_ray_distance=ext * 2.2)
        bpy.ops.object.bake(type=kind if kind in ("NORMAL", "AO") else "EMIT", margin=0, use_clear=False, **kw)
    A = np.empty(S * S * 4, np.float32); im.pixels.foreach_get(A); bpy.data.images.remove(im); return A.reshape(S, S, 4)[::-1]
clay = material("clay"); EXT = {}
for o in L:                                                            # gaiola: um pouco além do maior desvio típico entre as malhas
    h = H[o.name[4:]]; q = distances(surface_samples(h.data, 6000), bvh_of(o.data)); q2 = distances(surface_samples(o.data, 6000), bvh_of(h.data)); EXT[o.name[4:]] = float(max(np.percentile(q, 99.5), np.percentile(q2, 99.5)) * 1.6 + max(o.dimensions) * 5e-4)
pos = bake("POS", L, 1, False, lambda: emit_material("p", pos_socket(org, size))); nrm = bake("NRM", L, 1, False, lambda: emit_material("n", nrm_socket)); mask = pos[..., 3] > .5
nb = bake("NORMAL", L, 16, True, lambda: material("x")); ao = bake("AO", L, a.amostras_ao, True, lambda: material("x")); hit = nb[..., 3] > .5
v = nb[..., :3] * 2 - 1; ln = np.linalg.norm(v, axis=2); bad = mask & (~hit | (ln < .5) | (v[..., 2] < .02)); ok = mask & ~bad
from scipy import ndimage as ndi
nf = pad(nb[..., :3], ok); nf[..., :] = nf; v = nf * 2 - 1; v /= np.maximum(np.linalg.norm(v, axis=2, keepdims=True), 1e-6); n8 = np.round((v * .5 + .5) * 255).astype(np.uint8)
Image.fromarray(n8).save(W.p("tex", "normal.png")); dx = n8.copy(); dx[..., 1] = 255 - dx[..., 1]; Image.fromarray(dx).save(W.p("tex", "normal_directx.png"))
g = ao[..., 0].copy(); g = np.where(mask, ndi.gaussian_filter(np.where(ok, g, 0), 1) / np.maximum(ndi.gaussian_filter(ok.astype(np.float32), 1), 1e-3), 0); Image.fromarray((pad(g, ok).clip(0, 1) * 255).astype(np.uint8)).save(W.p("tex", "ao.png"))
cid = np.zeros((S, S), np.uint8)
np.savez_compressed(W.p("tmp", "texels.npz"), pos=(pos[..., :3] * size + np.array(org)).astype(np.float32), nrm=(nrm[..., :3] * 2 - 1).astype(np.float32), mask=mask)
# --- comparação: densa x simplificada sem normal x simplificada com normal, mesma luz ---
nm = material("low_n"); nt = nm.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(W.p("tex", "normal.png")); t.image.colorspace_settings.name = "Non-Color"; q = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(t.outputs[0], q.inputs["Color"]); nt.links.new(q.outputs[0], nt.nodes["Principled BSDF"].inputs["Normal"])
c = (lo + hi) / 2; D = float(np.linalg.norm(hi - lo)); ps, lb, err = [], [], {}
for az, el in ((20, 12), (200, 12)):
    clear_rig(); studio(c, D, az); ortho_camera(c, D * .98, D * 2, az, el); ims = []
    for k, m in (("densa", clay), ("low sem normal", clay), ("low com normal", nm)):
        for h in H.values(): h.hide_render = k != "densa"; assign(h, clay)
        for o in L: o.hide_render = k == "densa"; assign(o, m)
        ps.append(W.p("tmp", f"bk{len(ps)}.png")); lb.append(k); render(ps[-1], 900, 24); ims.append(np.asarray(Image.open(ps[-1]).convert("RGBA"), np.float32))
    al = (ims[0][..., 3] > 250) & (ims[1][..., 3] > 250)
    for i, k in ((1, "sem_normal"), (2, "com_normal")): err.setdefault(k, []).append(float(np.abs(ims[i][..., :3] - ims[0][..., :3])[al].mean()))
contact(ps, W.p("bake.png"), cols=3, cell=900, labels=lb); r = dict(res=S, texels_sem_acerto_pct=round(100 * float(bad.sum() / mask.sum()), 3), extrusao=EXT, diferenca_para_densa={k: round(float(np.mean(x)), 2) for k, x in err.items()}, cobertura_pct=round(100 * float(mask.mean()), 1))
W.save("bake.json", r); print("BAKE", r)
