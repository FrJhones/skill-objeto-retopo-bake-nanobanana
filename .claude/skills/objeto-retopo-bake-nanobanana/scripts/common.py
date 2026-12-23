"""Utilidades comuns. Todos os scripts recebem --work PASTA (estado e saídas ficam lá)."""
import argparse, json, math, os
import bpy, bmesh, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def parser(desc):
    p = argparse.ArgumentParser(description=desc); p.add_argument("--work", required=True); return p

class Work:
    def __init__(s, root): s.root = os.path.abspath(root); os.makedirs(s.root, exist_ok=True)
    def p(s, *rel):
        f = os.path.join(s.root, *rel); os.makedirs(os.path.dirname(f), exist_ok=True); return f
    def load(s, name, default=None):
        f = s.p(name); return json.load(open(f)) if os.path.exists(f) else ({} if default is None else default)
    def save(s, name, data): json.dump(data, open(s.p(name), "w"), indent=1, ensure_ascii=False)

def reset(): bpy.ops.wm.read_factory_settings(use_empty=True)
def open_blend(path): bpy.ops.wm.open_mainfile(filepath=path)
def save_blend(path): bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
def meshes(prefix=""): return sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(prefix)], key=lambda o: o.name)
def activate(o):
    for x in bpy.data.objects: x.select_set(x == o)
    bpy.context.view_layer.objects.active = o

def coords(me):
    v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", v); return v.reshape(-1, 3)
def tri_arrays(me):
    me.calc_loop_triangles(); n = len(me.loop_triangles)
    t = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get("vertices", t); return coords(me), t.reshape(-1, 3)
def n_tris(me): return sum(len(p.vertices) - 2 for p in me.polygons)
def area_of(me):
    a = np.empty(len(me.polygons), np.float32); me.polygons.foreach_get("area", a); return float(a.sum())
def new_mesh(name, V, F):
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V).tolist(), [], [list(map(int, f)) for f in F]); me.validate(); me.update(); return me
def bvh_of(me):
    V, T = tri_arrays(me); return BVHTree.FromPolygons(V.tolist(), T.tolist())

def surface_samples(me, n, seed=0):
    V, T = tri_arrays(me); a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    ar = np.linalg.norm(np.cross(b - a, c - a), axis=1); r = np.random.default_rng(seed)
    i = r.choice(len(T), n, p=ar / ar.sum()); u, v = r.random(n), r.random(n); m = u + v > 1; u[m], v[m] = 1 - u[m], 1 - v[m]
    return a[i] + (b[i] - a[i]) * u[:, None] + (c[i] - a[i]) * v[:, None]
def distances(points, bvh): return np.array([(bvh.find_nearest(Vector(p))[3] or 0.0) for p in points.tolist()])

def topology(me):
    bm = bmesh.new(); bm.from_mesh(me)
    r = dict(tris=sum(len(f.verts) - 2 for f in bm.faces), faces=len(bm.faces),
             quads=sum(len(f.verts) == 4 for f in bm.faces), ngons=sum(len(f.verts) > 4 for f in bm.faces),
             arestas_abertas=sum(e.is_boundary for e in bm.edges), nao_manifold=sum(len(e.link_faces) > 2 for e in bm.edges))
    bm.free(); return r

# ---------- renderização (Cycles CPU: funciona sem GPU e sem tela) ----------
def material(name, color=(.55, .5, .47, 1), rough=.55):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color; b.inputs["Roughness"].default_value = rough; return m
def emit_material(name, build):
    """build(nt) devolve um socket de cor/vetor ligado à emissão."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0]); s = build(nt)
    if isinstance(s, tuple): e.inputs[0].default_value = s
    else: nt.links.new(s, e.inputs[0])
    return m
def assign(o, m): o.data.materials.clear(); o.data.materials.append(m)

def pos_socket(lo, size):
    def f(nt):
        g = nt.nodes.new("ShaderNodeNewGeometry"); a = nt.nodes.new("ShaderNodeVectorMath"); a.operation = "SUBTRACT"
        d = nt.nodes.new("ShaderNodeVectorMath"); d.operation = "DIVIDE"
        nt.links.new(g.outputs["Position"], a.inputs[0]); a.inputs[1].default_value = lo
        nt.links.new(a.outputs[0], d.inputs[0]); d.inputs[1].default_value = (size,) * 3; return d.outputs[0]
    return f
def nrm_socket(nt):
    g = nt.nodes.new("ShaderNodeNewGeometry"); a = nt.nodes.new("ShaderNodeVectorMath"); a.operation = "MULTIPLY_ADD"
    nt.links.new(g.outputs["Normal"], a.inputs[0]); a.inputs[1].default_value = (.5,) * 3; a.inputs[2].default_value = (.5,) * 3; return a.outputs[0]

def view_dirs(az, el):
    """direção câmera->objeto invertida (aponta p/ a câmera), eixo direito e eixo cima. az=0 olha a frente (-Y); az=90 o lado +X."""
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    r = np.array([math.cos(a), math.sin(a), 0.0]); return d, r, np.cross(d, r)
def ortho_camera(center, scale, dist, az, el):
    from mathutils import Matrix
    d, r, u = view_dirs(az, el); cd = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cd)
    bpy.context.scene.collection.objects.link(cam); cd.type = "ORTHO"; cd.ortho_scale = scale; cd.clip_end = dist * 4; cd.clip_start = dist * .001
    p = np.asarray(center) + d * dist; M = Matrix([[r[i], u[i], d[i], p[i]] for i in range(3)] + [[0, 0, 0, 1]]); cam.matrix_world = M
    bpy.context.scene.camera = cam; return cam
def studio(center, size, cam_az=0):
    sc = bpy.context.scene; w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (.75, .78, .85, 1); bg.inputs[1].default_value = .45
    for az, el, s in ((cam_az - 45, 45, 2.4), (cam_az + 70, 15, .8)):
        l = bpy.data.lights.new("sol", "SUN"); l.energy = s; l.angle = .3; o = bpy.data.objects.new("sol", l); sc.collection.objects.link(o)
        d, _, _ = view_dirs(az, el); o.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler()
def clear_rig():
    for o in [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT")]: bpy.data.objects.remove(o)
def render(path, res, samples=16, exr=False):
    sc = bpy.context.scene; r = sc.render; r.engine = "CYCLES"; c = sc.cycles; c.device = "CPU"; c.samples = samples; c.use_denoising = False
    c.max_bounces = 0 if exr else 2; c.pixel_filter_type = "BOX" if exr else "BLACKMAN_HARRIS"; c.filter_width = .01 if exr else 1.5
    r.resolution_x = r.resolution_y = res; r.resolution_percentage = 100; r.film_transparent = True; r.use_persistent_data = True
    s = r.image_settings; s.file_format = "OPEN_EXR" if exr else "PNG"; s.color_mode = "RGBA"; s.color_depth = "32" if exr else "8"
    sc.view_settings.view_transform = "Standard"; r.filepath = path; bpy.ops.render.render(write_still=True)
def read_float(path):
    im = bpy.data.images.load(path); im.colorspace_settings.name = "Non-Color"; w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im); return a.reshape(h, w, 4)[::-1]  # linha 0 = topo

def bounds(objs):
    V = np.concatenate([coords(o.data) for o in objs]); return V.min(0), V.max(0)
def contact(paths, out, cols=4, cell=700, labels=None):
    from PIL import Image, ImageDraw
    ims = [Image.open(p).convert("RGBA").resize((cell, cell)) for p in paths]; rows = -(-len(ims) // cols)
    s = Image.new("RGB", (cols * cell, rows * cell), (225, 225, 228))
    for i, im in enumerate(ims):
        s.paste(im, (i % cols * cell, i // cols * cell), im)
        if labels: ImageDraw.Draw(s).text((i % cols * cell + 10, i // cols * cell + 8), labels[i], fill=(20, 20, 20), font_size=24)
    s.save(out)

def pad(img, mask):
    """estende as bordas das ilhas (padding) com o texel válido mais próximo"""
    from scipy import ndimage as ndi
    i = ndi.distance_transform_edt(~mask, return_distances=False, return_indices=True); return img[i[0], i[1]]
