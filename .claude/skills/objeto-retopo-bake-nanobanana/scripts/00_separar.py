"""Separa um arquivo com vários objetos em um FBX por objeto, com a base centralizada na origem. Uso: --src arquivo --saida pasta [--nomes a b c]
(ordem: do maior para o menor em volume da caixa)"""
import argparse, os, bpy, numpy as np
from mathutils import Matrix
p = argparse.ArgumentParser(description=__doc__); p.add_argument("--src", required=True); p.add_argument("--saida", required=True); p.add_argument("--nomes", nargs="*", default=[]); a = p.parse_args(); os.makedirs(a.saida, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True); e = os.path.splitext(a.src)[1].lower()
{".fbx": bpy.ops.import_scene.fbx, ".obj": bpy.ops.wm.obj_import, ".glb": bpy.ops.import_scene.gltf, ".gltf": bpy.ops.import_scene.gltf}[e](filepath=a.src)
O = [o for o in bpy.data.objects if o.type == "MESH"]
if len(O) == 1:                                                        # um objeto só: separa por partes soltas
    bpy.context.view_layer.objects.active = O[0]; O[0].select_set(True); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT"); O = [o for o in bpy.data.objects if o.type == "MESH"]
O.sort(key=lambda o: -float(np.prod(np.maximum(o.dimensions, 1e-6)))); bpy.context.view_layer.update()
for i, o in enumerate(O):
    if o.data.users > 1: o.data = o.data.copy()
    o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix(); V = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", V); V = V.reshape(-1, 3); z = V[:, 2]; b = V[z < z.min() + .05 * np.ptp(z)]; c = (b.min(0) + b.max(0)) / 2
    o.data.transform(Matrix.Translation((-c[0], -c[1], -z.min()))); n = a.nomes[i] if i < len(a.nomes) else f"objeto_{i:02d}"; o.name = o.data.name = n
    for x in bpy.data.objects: x.select_set(x == o)
    bpy.ops.export_scene.fbx(filepath=os.path.join(a.saida, n + ".fbx"), use_selection=True, object_types={"MESH"}, add_leaf_bones=False); print("SEPARADO", n, len(o.data.polygons), "faces")
