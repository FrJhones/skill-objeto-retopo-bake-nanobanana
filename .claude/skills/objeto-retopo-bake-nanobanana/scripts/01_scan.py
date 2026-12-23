"""Importa o objeto denso, separa em componentes, mede e renderiza. Saída: high.blend, scan.json, scan.png"""
from common import *
p = parser(__doc__); p.add_argument("--src", required=True); p.add_argument("--min-frac", type=float, default=.0005, help="componentes com área menor que esta fração são agrupados com o vizinho mais próximo")
a = p.parse_args(); W = Work(a.work); reset(); ext = os.path.splitext(a.src)[1].lower()
imp = {".obj": bpy.ops.wm.obj_import, ".fbx": bpy.ops.import_scene.fbx, ".glb": bpy.ops.import_scene.gltf, ".gltf": bpy.ops.import_scene.gltf, ".stl": bpy.ops.wm.stl_import, ".ply": bpy.ops.wm.ply_import}
if ext == ".blend": open_blend(a.src)
elif ext in imp: imp[ext](filepath=a.src)
else: raise SystemExit("Formato não suportado: " + ext)
# geometria final (com modificadores e transformações) num único bmesh
dg = bpy.context.evaluated_depsgraph_get(); bm = bmesh.new()
for o in meshes():
    ev = o.evaluated_get(dg); me = ev.to_mesh(); me.transform(o.matrix_world)
    if o.matrix_world.determinant() < 0: me.flip_normals()
    n = len(bm.faces); bm.from_mesh(me); ev.to_mesh_clear()
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
V = np.array([v.co[:] for v in bm.verts]); diag = float(np.linalg.norm(V.max(0) - V.min(0)))
before = len(bm.verts); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=diag * 1e-6)   # STL/glTF chegam com vértices duplicados
bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=diag * 1e-7); loose = [v for v in bm.verts if not v.link_faces]; bmesh.ops.delete(bm, geom=loose, context="VERTS")
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
if any(len(f.verts) > 4 for f in bm.faces): bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
full = bpy.data.meshes.new("full"); bm.to_mesh(full); bm.free()
# componentes conexos
from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
E = np.empty(len(full.edges) * 2, np.int32); full.edges.foreach_get("vertices", E); E = E.reshape(-1, 2); nv = len(full.vertices)
nc, lab = connected_components(coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(nv, nv)), directed=False)
C, T = tri_arrays(full); ar = np.linalg.norm(np.cross(C[T[:, 1]] - C[T[:, 0]], C[T[:, 2]] - C[T[:, 0]]), axis=1) / 2
ca = np.bincount(lab[T[:, 0]], ar, nc); big = np.where(ca >= ca.sum() * a.min_frac)[0]; cen = np.array([C[lab == k].mean(0) for k in range(nc)]) if nc < 5000 else None
if cen is None: raise SystemExit(f"{nc} pedaços soltos: a malha parece sopa de triângulos; faça um voxel remesh antes (ver references/licoes.md)")
root = np.arange(nc)
for k in range(nc):
    if k not in big: root[k] = big[np.argmin(np.linalg.norm(cen[big] - cen[k], axis=1))]
order = sorted(set(root), key=lambda k: -ca[root == k].sum()); info = []
lv = root[lab]; polys = [tuple(q.vertices) for q in full.polygons]; pl = np.array([lv[q[0]] for q in polys])
for i, k in enumerate(order):
    ids = np.where(lv == k)[0]; re = np.full(nv, -1); re[ids] = np.arange(len(ids))
    me = new_mesh(f"high_{i:02d}", C[ids], [re[list(polys[j])] for j in np.where(pl == k)[0]])
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool)); o = bpy.data.objects.new(f"high_{i:02d}", me); bpy.context.scene.collection.objects.link(o)
    lo, hi = bounds([o]); info.append(dict(nome=f"{i:02d}", area_pct=round(100 * ca[root == k].sum() / ca.sum(), 2), dim=[round(float(x), 5) for x in hi - lo], centro=[round(float(x), 4) for x in (hi + lo) / 2], pecas=int((root == k).sum()), **topology(me)))
bpy.data.meshes.remove(full); save_blend(W.p("high.blend"))
lo, hi = bounds(meshes()); W.save("scan.json", dict(src=os.path.basename(a.src), diag=diag, min=lo.tolist(), max=hi.tolist(), vertices_soldados=before - nv, componentes=info))
rng = np.random.default_rng(4)
for o in meshes(): assign(o, material("c", (*(.25 + .5 * rng.random(3)), 1)))
c = (lo + hi) / 2; ps = []; lb = []
for az, el, n in ((0, 0, "frente"), (90, 0, "lado +X"), (180, 0, "costas"), (270, 0, "lado -X"), (35, 30, "3/4"), (215, 30, "3/4 costas"), (0, 90, "topo"), (0, -90, "baixo")):
    clear_rig(); studio(c, diag, az); ortho_camera(c, diag * 1.02, diag * 2, az, el); ps.append(W.p("tmp", f"scan{len(ps)}.png")); lb.append(n); render(ps[-1], 500, 8)
contact(ps, W.p("scan.png"), labels=lb)
for i in info: print(i)
print("diagonal", round(diag, 5), "| total de tris", sum(i["tris"] for i in info))
