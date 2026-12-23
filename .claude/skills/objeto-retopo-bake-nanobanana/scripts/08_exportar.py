"""Monta o material PBR com os mapas existentes em tex/, renderiza a prévia e exporta FBX + GLB + .blend."""
from common import *
from PIL import Image
import shutil
p = parser(__doc__); p.add_argument("--nome", required=True); p.add_argument("--saida"); p.add_argument("--roughness", type=float, default=.8); a = p.parse_args(); W = Work(a.work); out = a.saida or W.p("export"); os.makedirs(out, exist_ok=True)
open_blend(W.p("low.blend")); L = meshes("low_"); m = material("M_" + a.nome, (.6, .6, .6, 1), a.roughness); nt = m.node_tree; b = nt.nodes["Principled BSDF"]
for i, k in enumerate(("albedo", "normal", "roughness", "metallic", "ao", "normal_directx")):
    f = W.p("tex", k + ".png")
    if not os.path.exists(f): continue
    g = os.path.join(out, f"{a.nome}_{k}.png"); shutil.copy(f, g)
    if k in ("ao", "normal_directx"): continue
    t = nt.nodes.new("ShaderNodeTexImage"); t.location = (-700, 300 - 300 * i); t.image = bpy.data.images.load(g); t.image.colorspace_settings.name = "sRGB" if k == "albedo" else "Non-Color"
    if k == "normal": q = nt.nodes.new("ShaderNodeNormalMap"); q.location = (-300, -100); nt.links.new(t.outputs[0], q.inputs["Color"]); nt.links.new(q.outputs[0], b.inputs["Normal"])
    else: nt.links.new(t.outputs[0], b.inputs[dict(albedo="Base Color", roughness="Roughness", metallic="Metallic")[k]])
for i, o in enumerate(L): assign(o, m); o.name = o.data.name = a.nome + (f"_{i:02d}" if len(L) > 1 else ""); o.select_set(True)
lo, hi = bounds(L); c = (lo + hi) / 2; D = float(np.linalg.norm(hi - lo)); ps = []
for az in (0, 60, 120, 180, 240, 300): clear_rig(); studio(c, D, az); ortho_camera(c, D * .92, D * 2, az, 10); ps.append(W.p("tmp", f"f{az}.png")); render(ps[-1], 800, 32)
contact(ps, os.path.join(out, a.nome + "_previa.png"), cols=3, cell=800); clear_rig()
for o in bpy.data.objects: o.select_set(o in L)
F = os.path.join(out, a.nome)
bpy.ops.export_scene.fbx(filepath=F + ".fbx", use_selection=True, object_types={"MESH"}, mesh_smooth_type="FACE", use_tspace=True, path_mode="COPY", embed_textures=True, add_leaf_bones=False)
bpy.ops.export_scene.gltf(filepath=F + ".glb", use_selection=True, export_tangents=True); bpy.ops.file.pack_all(); save_blend(F + ".blend"); print("EXPORT", sorted(os.listdir(out)))
