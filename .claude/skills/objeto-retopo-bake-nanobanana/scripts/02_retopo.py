"""Retopologia por componente. Testa candidatos (revolucao, instant, decimado), mede o desvio contra a malha densa e escolhe.
Saída: low_quads.blend, retopo.json, retopo.png. Refaça só um componente com --so 03 --metodo 03=decimado"""
from common import *
import contextlib
p = parser(__doc__); p.add_argument("--tris", type=int, default=5000, help="orçamento TOTAL de triângulos")
p.add_argument("--metodo", nargs="*", default=[], help="força: 00=instant 01=decimado 02=revolucao")
p.add_argument("--peso", nargs="*", default=[], help="multiplica o orçamento de um componente: 02=1.5"); p.add_argument("--so", nargs="*", help="refaz só estes componentes")
a = p.parse_args(); W = Work(a.work); scan = W.load("scan.json"); force = dict(x.split("=") for x in a.metodo); mult = {k: float(v) for k, v in (x.split("=") for x in a.peso)}

@contextlib.contextmanager
def quiet():
    s = os.dup(1); n = os.open(os.devnull, os.O_WRONLY); os.dup2(n, 1)
    try: yield
    finally: os.dup2(s, 1); os.close(s); os.close(n)

def clean(me):
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"); bm.to_mesh(me); bm.free(); return me

def instant(h, tris):
    """Instant Meshes: malha dominada por quads que segue as curvas. Bom p/ formas orgânicas/curvas contínuas."""
    import pyinstantmeshes as im
    V, T = tri_arrays(h.data); src, out = W.p("tmp", h.name + "_in.obj"), W.p("tmp", h.name + "_im.obj")
    with open(src, "w") as f:
        f.write("".join("v %.7g %.7g %.7g\n" % tuple(v) for v in V.tolist())); f.write("".join("f %d %d %d\n" % tuple(t) for t in (T + 1).tolist()))
    with quiet(): im.remesh_file(src, out, target_face_count=max(12, tris // 2), crease_angle=30, deterministic=True)
    VV, FF = [], []
    for l in open(out):
        s = l.split()
        if l.startswith("v "): VV.append([float(x) for x in s[1:4]])
        elif l.startswith("f "): f = [int(x.split("/")[0]) - 1 for x in s[1:]]; FF.append(list(dict.fromkeys(f)))
    bvh = bvh_of(h.data); VV = [list(bvh.find_nearest(Vector(v))[0]) for v in VV]
    return clean(new_mesh("im", VV, [f for f in FF if len(f) > 2]))

def decimado(h, tris):
    """Colapso por quádricas + junção em quads. Preserva cantos vivos; topologia menos limpa. Bom p/ hard-surface."""
    o = h.copy(); o.data = h.data.copy(); bpy.context.scene.collection.objects.link(o); activate(o); n = n_tris(o.data)
    if n > tris:
        m = o.modifiers.new("d", "DECIMATE"); m.ratio = tris / n; m.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier=m.name)
    bm = bmesh.new(); bm.from_mesh(o.data)
    for g in (5, 15, 30): bmesh.ops.join_triangles(bm, faces=[f for f in bm.faces if len(f.verts) == 3], angle_face_threshold=math.radians(g), angle_shape_threshold=math.radians(g + 25))
    bm.to_mesh(o.data); bm.free(); me = o.data; bpy.data.objects.remove(o); return clean(me)

def rdp(P, eps):
    if len(P) < 3: return P
    d = P[-1] - P[0]; L = np.linalg.norm(d); q = P - P[0]
    x = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / L if L > 1e-12 else np.linalg.norm(q, axis=1); i = int(x.argmax())
    return np.vstack([rdp(P[:i + 1], eps)[:-1], rdp(P[i:], eps)]) if x[i] > eps else P[[0, -1]]

def revolucao(h, tris):
    """Se o componente é um sólido de revolução (barril, garrafa, roda, aro, toro), extrai o perfil e refaz por torno: loops perfeitos."""
    V = coords(h.data); S = surface_samples(h.data, 6000); c = S.mean(0); size = float(np.linalg.norm(V.max(0) - V.min(0)))
    ev, ax = np.linalg.eigh(np.cov((S - c).T)); gaps = [(abs(ev[(i + 1) % 3] - ev[(i + 2) % 3]) / ev.max(), i) for i in range(3)]; g, i = min(gaps)
    if g > .08: return None
    z = ax[:, i]; j = int(np.abs(z).argmax()); snap = np.eye(3)[j] * np.sign(z[j]); z = snap if abs(z @ snap) > .9995 else z
    x = np.cross(z, [1, 0, 0] if abs(z[0]) < .9 else [0, 1, 0]); x /= np.linalg.norm(x); y = np.cross(z, x)
    best = None
    for t in np.linspace(0, 2 * np.pi, 24, endpoint=False) + .13:      # corta em meios-planos e fica com o corte mais "cheio" (evita cair num sulco)
        e, n = x * math.cos(t) + y * math.sin(t), -x * math.sin(t) + y * math.cos(t); bm = bmesh.new(); bm.from_mesh(h.data)
        r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=c.tolist(), plane_no=n.tolist())
        adj = {}; P2 = {}
        for ed in (q for q in r["geom_cut"] if isinstance(q, bmesh.types.BMEdge)):
            p2 = [((np.array(v.co) - c) @ e, (np.array(v.co) - c) @ z) for v in ed.verts]
            if min(q[0] for q in p2) < -size * 1e-4: continue
            for v, q in zip(ed.verts, p2): P2[v.index if v.index >= 0 else id(v)] = q
            k = [v for v in ed.verts]; adj.setdefault(k[0], set()).add(k[1]); adj.setdefault(k[1], set()).add(k[0])
        loops, seen = [], set()
        for s in sorted(adj, key=lambda v: len(adj[v])):               # pontas (grau 1) primeiro: perfis abertos
            if s in seen: continue
            path, cur = [s], s; seen.add(s)
            while True:
                nx = [v for v in adj[cur] if v not in seen]
                if not nx: break
                cur = nx[0]; seen.add(cur); path.append(cur)
            loops.append((np.array([((np.array(v.co) - c) @ e, (np.array(v.co) - c) @ z) for v in path]), len(adj[s]) > 1 and s in adj[path[-1]]))
        bm.free()
        if len(loops) != 1: continue
        P, closed = loops[0]; q = P[:, 0].mean()
        if best is None or q > best[0]: best = (q, P, closed)
    if best is None: return None
    _, P, closed = best; Rm = P[:, 0].max()
    if not closed and max(P[0, 0], P[-1, 0]) > .15 * Rm: return None   # aberto longe do eixo
    if closed: k = int(P[:, 1].argmax()); P = np.vstack([np.roll(P, -k, 0), P[k]])
    for eps in size * np.geomspace(.0008, .03, 24):                    # simplifica o perfil até caber no orçamento
        Q = rdp(P, eps); m = len(Q) - 1; seg = int(np.clip(round(tris / (2 * m)), 8, 96)); seg -= seg % 4; err = Rm * (1 - math.cos(math.pi / max(seg, 8)))
        if seg >= 12 and err <= max(eps * 2.5, size * .002): break
    seg = max(8, seg)
    if closed: Q = Q[:-1]
    else:
        Q = Q.copy()
        if Q[0, 0] < .15 * Rm: Q[0, 0] = 0
        if Q[-1, 0] < .15 * Rm: Q[-1, 0] = 0
    VV, idx = [], []; th = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    k = 1 / math.sqrt(math.cos(math.pi / seg))                         # polígono centrado no círculo: erro dividido p/ dentro e p/ fora
    for r, zz in Q:
        if r < 1e-9: idx.append([len(VV)] * seg); VV.append(c + z * zz)
        else: idx.append(list(range(len(VV), len(VV) + seg))); VV += [c + (x * math.cos(t) + y * math.sin(t)) * r * k + z * zz for t in th]
    FF = []; n = len(Q)
    for i in range(n if closed else n - 1):
        for j in range(seg):
            f = list(dict.fromkeys([idx[i][j], idx[i][(j + 1) % seg], idx[(i + 1) % n][(j + 1) % seg], idx[(i + 1) % n][j]]))
            if len(f) > 2: FF.append(f)
    return clean(new_mesh("rev", VV, FF))

def quality(h, me, size, hb):
    if not len(me.polygons): return None
    d1 = distances(surface_samples(h.data, 8000), bvh_of(me)); d2 = distances(surface_samples(me, 8000), hb); t = topology(me)
    return dict(p95_pct=round(100 * float(max(np.percentile(d1, 95), np.percentile(d2, 95))) / size, 3), max_pct=round(100 * float(max(d1.max(), d2.max())) / size, 3), quads_pct=round(100 * t["quads"] / max(t["faces"], 1)), **t)

open_blend(W.p("high.blend")); H = meshes("high_"); area = np.array([area_of(o.data) for o in H]); share = area ** .7
share *= [mult.get(o.name[5:], 1) for o in H]; share /= share.sum(); rep = W.load("retopo.json"); keep = {}
if a.so:
    with bpy.data.libraries.load(W.p("low_quads.blend")) as (s, d): d.objects = [n for n in s.objects if n[4:] not in a.so]
    keep = {o.name[4:]: o for o in d.objects}
for o, s in zip(H, share):
    n = o.name[5:]
    if n in keep: continue
    tris = max(24, int(a.tris * s)); lo, hi = bounds([o]); size = float(np.linalg.norm(hi - lo)); hb = bvh_of(o.data); cand = {}
    funcs = dict(revolucao=revolucao, instant=instant, decimado=decimado)
    if n in force: funcs = {force[n]: funcs[force[n]]}
    for k, f in funcs.items():
        me = f(o, tris); q = quality(o, me, size, hb) if me else None
        if q: cand[k] = (me, q); print(n, k, q, flush=True)
        else: print(n, k, "não se aplica")
    if not cand: raise SystemExit(f"nenhum método serviu para {n}")
    ok = {k: v for k, v in cand.items() if v[1]["arestas_abertas"] <= topology(o.data)["arestas_abertas"] + 2 and v[1]["nao_manifold"] == 0} or cand
    d = ok["decimado"][1]["p95_pct"] if "decimado" in ok else 9
    if "revolucao" in ok and ok["revolucao"][1]["p95_pct"] <= max(1.0, 2 * d): k = "revolucao"
    elif "instant" in ok and ok["instant"][1]["p95_pct"] <= max(.35, 1.6 * d): k = "instant"
    else: k = "decimado" if "decimado" in ok else next(iter(ok))
    me, q = cand[k]; l = bpy.data.objects.new("low_" + n, me); me.name = "low_" + n; bpy.context.scene.collection.objects.link(l)
    rep[n] = dict(escolhido=k, orcamento=tris, candidatos={x: v[1] for x, v in cand.items()}); print("  ->", n, k)
for o in H: bpy.data.objects.remove(o)
for o in keep.values(): bpy.context.scene.collection.objects.link(o)
W.save("retopo.json", rep); save_blend(W.p("low_quads.blend")); L = meshes("low_"); print("TOTAL tris low:", sum(n_tris(o.data) for o in L), "de", sum(i["tris"] for i in scan["componentes"]))
clay = material("clay"); wire = emit_material("wire", lambda nt: (.02, .03, .12, 1)); lo, hi = bounds(L); c, D = (lo + hi) / 2, scan["diag"]
for o in L:
    assign(o, clay); w = o.copy(); w.data = o.data.copy(); bpy.context.scene.collection.objects.link(w); assign(w, wire)
    m = w.modifiers.new("w", "WIREFRAME"); m.thickness = D * .0016; m.use_even_offset = False
ps = []
for az, el in ((0, 10), (35, 30), (120, 20), (215, -30)): clear_rig(); studio(c, D, az); ortho_camera(c, D * 1.0, D * 2, az, el); ps.append(W.p("tmp", f"ret{len(ps)}.png")); render(ps[-1], 900, 12)
contact(ps, W.p("retopo.png"), cols=2, cell=900)
