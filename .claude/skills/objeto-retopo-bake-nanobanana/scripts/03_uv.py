"""Costuras + UV da malha simplificada. Regras: aresta viva = costura; ilha sem borda ou esticada demais é cortada pelo caminho mais escondido.
Também triangula (a normal só fica certa se a malha do bake for idêntica à exportada). Saída: low.blend, uv.json, uv.png"""
from common import *
import heapq
from collections import defaultdict
from PIL import Image, ImageDraw
p = parser(__doc__); p.add_argument("--angulo", type=float, default=50, help="acima deste ângulo a aresta é viva (e vira costura)")
p.add_argument("--sem-vivas", action="store_true", help="objetos orgânicos: sombreamento todo suave, costuras só onde for preciso")
p.add_argument("--estica", type=float, default=1.8, help="p90 de esticamento aceito por ilha"); p.add_argument("--margem", type=float, default=.003); p.add_argument("--fundir-seg", type=float, default=45, help="tempo máximo da fusão de ilhas, por componente"); p.add_argument("--por-partes", action="store_true", help="separa o corpo grosso (tronco) dos apêndices finos (galhos, raízes, alças) e deixa cada ilha em pé, no sentido do crescimento. Use quando a IA for pintar direto na UV")
p.add_argument("--var", type=float, default=.6, help="variação de escala aceita dentro da ilha"); p.add_argument("--nucleo", type=float, default=.38, help="espessura mínima do corpo, em fração da espessura máxima")
a = p.parse_args(); W = Work(a.work); open_blend(W.p("low_quads.blend"))

def islands(bm, faces):
    fs, seen, out = set(faces), set(), []
    for f in faces:
        if f in seen: continue
        st, c = [f], []; seen.add(f)
        while st:
            x = st.pop(); c.append(x)
            for e in x.edges:
                if e.seam: continue
                for g in e.link_faces:
                    if g in fs and g not in seen: seen.add(g); st.append(g)
        out.append(c)
    return out
def corners(isl):
    """vértices topológicos da ilha já cortada (um vértice por leque de faces) -> nº de V, E, F e bordas"""
    s = set(isl); V = 0; fan = {}
    for f in isl:
        for l in f.loops:
            if l in fan: continue
            V += 1; st = [l]; fan[l] = V
            while st:
                q = st.pop()
                for e in (q.edge, q.link_loop_prev.edge):
                    if e.seam: continue
                    for g in e.link_faces:
                        if g in s and g is not q.face:
                            for m in g.loops:
                                if m.vert is q.vert and m not in fan: fan[m] = V; st.append(m)
    E = B = 0
    for e in {e for f in isl for e in f.edges}:
        k = sum(g in s for g in e.link_faces)
        if e.seam or k == 1: E += k; B += k
        else: E += 1
    return V - E + len(isl), B
def path(src, dst, allow, cost):
    d = {v: 0.0 for v in src}; pr = {}; h = [(0.0, v.index, v) for v in src]; heapq.heapify(h)
    while h:
        x, _, v = heapq.heappop(h)
        if x > d[v]: continue
        if v in dst and v not in src:
            out = []
            while v in pr: e, v = pr[v]; out.append(e)
            return out
        for e in v.link_edges:
            if e not in allow: continue
            w = e.other_vert(v); n = x + cost(e)
            if n < d.get(w, 1e18): d[w] = n; pr[w] = (e, v); heapq.heappush(h, (n, w.index, w))
    return []
def farthest(v0, allow):
    d = {v0: 0.0}; h = [(0.0, v0.index, v0)]; last = v0
    while h:
        x, _, v = heapq.heappop(h)
        if x > d[v]: continue
        last = v
        for e in v.link_edges:
            if e in allow:
                w = e.other_vert(v); n = x + e.calc_length()
                if n < d.get(w, 1e18): d[w] = n; heapq.heappush(h, (n, w.index, w))
    return last, d
def tips(isl, allow, k=250):
    """pontas geodésicas (dedos, galhos, alças): cada uma precisa ser alcançada por uma costura para abrir sem esticar"""
    v0 = next(iter(isl[0].verts)); a1, _ = farthest(v0, allow); a2, d = farthest(a1, allow); out = [a1, a2]; L = d[a2]; best = {v: min(x, L) for v, x in d.items()}
    _, d2 = farthest(a2, allow)
    for v in best: best[v] = min(best[v], d2.get(v, 0))
    while len(out) < k:                                                 # máximos locais da distância ao centro
        v = max(best, key=best.get)
        if best[v] < .012 * L: break
        out.append(v); _, dv = farthest(v, allow)
        for q in best: best[q] = min(best[q], dv.get(q, 0))
    return out, L

def self_overlap(U):
    """fração de faces de uma ilha cujo centro cai dentro de outra face da mesma ilha (UV dobrado sobre si)"""
    T = np.array(U); n = len(T)
    if n < 3: return 0.0
    c = T.mean(1); lo, hi = T.min(1), T.max(1); hit = 0
    for i0 in range(0, n, 256):
        q = c[i0:i0 + 256]; m = ((q[:, None] >= lo[None]) & (q[:, None] <= hi[None])).all(2); i, j = np.where(m); k = i + i0 != j; i, j = i[k], j[k]
        a_, b_, c_ = T[j, 0], T[j, 1], T[j, 2]; p_ = q[i]; cr = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        s1, s2, s3 = cr(b_ - a_, p_ - a_), cr(c_ - b_, p_ - b_), cr(a_ - c_, p_ - c_); ins = ((s1 > 0) & (s2 > 0) & (s3 > 0)) | ((s1 < 0) & (s2 < 0) & (s3 < 0)); hit += len(np.unique(i[ins]))
    return hit / n
def planar(isl, uvl):
    n = sum((f.normal * f.calc_area() for f in isl), Vector()); n = n.normalized() if n.length > 1e-12 else isl[0].normal; t = n.orthogonal().normalized(); b = n.cross(t)
    for f in isl:
        for l in f.loops: l[uvl].uv = (l.vert.co.dot(t), l.vert.co.dot(b))
def partes(bm, bvh, size):
    """0 = corpo grosso, 1..n = apêndices. Devolve parte por face e distância de crescimento por vértice."""
    rng = np.random.default_rng(1); D = np.zeros(len(bm.faces))
    for f in bm.faces:
        n = f.normal; o = f.calc_center_median() - n * size * 1e-4; h = []
        for q in rng.normal(size=(12, 3)):
            d = (-n + Vector(q / np.linalg.norm(q)) * .55).normalized(); t = bvh.ray_cast(o, d); h.append(t[3] if t[0] is not None else 0)
        D[f.index] = np.median(h)
    ar = np.array([f.calc_area() for f in bm.faces]); nb = [[g.index for e in f.edges for g in e.link_faces if g is not f] for f in bm.faces]; L_ = np.log(np.maximum(D, size * 1e-4))
    for _ in range(12): L_ = np.array([(L_[i] * ar[i] + sum(L_[j] * ar[j] for j in nb[i])) / (ar[i] + sum(ar[j] for j in nb[i])) for i in range(len(L_))])
    D = np.exp(L_); core = D > a.nucleo * np.percentile(D, 97); lab = -np.ones(len(core), int)
    def comps(sel):
        out, seen = [], set()
        for i in np.where(sel)[0]:
            if i in seen: continue
            st, c = [i], []; seen.add(i)
            while st:
                x = st.pop(); c.append(x)
                for j in nb[x]:
                    if sel[j] and j not in seen: seen.add(j); st.append(j)
            out.append(c)
        return sorted(out, key=lambda c: -ar[c].sum())
    for c in comps(core)[1:]: core[c] = False                         # só o maior corpo é núcleo
    for c in comps(~core):                                             # lascas e saliências pequenas ficam com o corpo
        if ar[c].sum() < .008 * ar.sum(): core[c] = True
    for c in comps(core)[1:]: core[c] = False                         # pontas finas soltas não são corpo
    lab[core] = 0
    for k, c in enumerate(comps(~core)): lab[c] = k + 1
    vs = {v for f in bm.faces if lab[f.index] == 0 for v in f.verts}; d = {v: 0.0 for v in vs}; h = [(0.0, v.index, v) for v in vs]; heapq.heapify(h)
    while h:
        x, _, v = heapq.heappop(h)
        if x > d[v]: continue
        for e in v.link_edges:
            w = e.other_vert(v); n = x + e.calc_length()
            if n < d.get(w, 1e18): d[w] = n; heapq.heappush(h, (n, w.index, w))
    return lab, {v: d.get(v, v.co.z) for v in bm.verts}                 # pedaço solto do corpo: cresce para cima
rep = []
for o in meshes("low_"):
    activate(o); me = o.data
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY"); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for l in list(bm.loops.layers.uv): bm.loops.layers.uv.remove(l)
    bm.loops.layers.uv.new("UVMap"); bm.to_mesh(me); bm.free(); bvh = bvh_of(me); size = max(o.dimensions)
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True); bpy.ops.object.mode_set(mode="EDIT"); bm = bmesh.from_edit_mesh(me)  # modo FACE: em modo vértice o unwrap pegaria faces vizinhas
    bm.select_mode = {"FACE"}; bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table(); bm.normal_update()
    rng = np.random.default_rng(0); occ = np.zeros(len(bm.verts))       # ocultação: costura prefere cantos escondidos e côncavos
    dirs = rng.normal(size=(24, 3)); dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    for v in bm.verts:
        n = np.array(v.normal); D = dirs * np.sign(dirs @ n)[:, None]; q = v.co + v.normal * size * 2e-3
        occ[v.index] = np.mean([bvh.ray_cast(q, Vector(d), size * .25)[0] is not None for d in D]) + .25 * max(0, -n[2])
    for e in bm.edges:
        ang = math.degrees(e.calc_face_angle(0)) if len(e.link_faces) == 2 else 180
        e.seam = len(e.link_faces) != 2 or (not a.sem_vivas and ang > a.angulo); e.smooth = not e.seam
    lab = np.zeros(len(bm.faces), int); cresce = {v: v.co.z for v in bm.verts}
    if a.por_partes:
        lab, g_ = partes(bm, bvh, size); base = {v: (g_[v] if any(lab[f.index] for f in v.link_faces) else None) for v in bm.verts}
        for e in bm.edges:
            if len(e.link_faces) == 2 and lab[e.link_faces[0].index] != lab[e.link_faces[1].index]: e.seam = True
        cresce = g_
        print("PARTES", {int(k): int((lab == k).sum()) for k in np.unique(lab)})
    cost = lambda e: e.calc_length() * (1 + 5 * (1 - min(1, (occ[e.verts[0].index] + occ[e.verts[1].index]) / 2)))
    uvl = bm.loops.layers.uv.active; bpy.context.scene.tool_settings.use_uv_select_sync = True
    def unwrap(isl):
        best = None
        for f in bm.faces: f.select_set(False)
        for f in isl: f.select_set(True)
        for m in ("MINIMUM_STRETCH", "ANGLE_BASED"):
            bmesh.update_edit_mesh(me)
            try: bpy.ops.uv.unwrap(method=m, margin=0)
            except Exception: continue
            st, w, fl = [], [], []
            for f in isl:
                u = np.array([l[uvl].uv[:] for l in f.loops]); x = np.array([l.vert.co[:] for l in f.loops]); M = np.array([u[1] - u[0], u[2] - u[0]]).T; Pm = np.array([x[1] - x[0], x[2] - x[0]]).T
                det = np.linalg.det(M); fl.append(det); w.append(f.calc_area()); st.append(np.linalg.svd(Pm @ np.linalg.inv(M), compute_uv=False) if abs(det) > 1e-14 else [9, 1])
            s = np.array(st); r = s[:, 0] / np.maximum(s[:, 1], 1e-9); i = np.argsort(r); c = np.cumsum(np.array(w)[i]); p90 = float(r[i][np.searchsorted(c, .9 * c[-1])]); a_ = np.sqrt(s[:, 0] * s[:, 1]); fl = np.array(fl); bad = min((fl > 0).sum(), (fl < 0).sum())
            ovl = self_overlap([[l[uvl].uv[:] for l in f.loops] for f in isl]); sc = min(p90, 20) + 5 * bad / len(isl) + 8 * ovl
            if best is None or sc < best[0]: best = (sc, m, p90, int(bad), [[l[uvl].uv.copy() for l in f.loops] for f in isl], float(np.std(np.log(np.maximum(a_, 1e-9)))), ovl)
            if bad == 0 and p90 < 1.35 and ovl == 0: break
        for f, us in zip(isl, best[4]):
            for l, u in zip(f.loops, us): l[uvl].uv = u
        return best
    def split(isl, k=2):
        """divide a ilha em k regiões conexas de área parecida (sementes distantes + crescimento)"""
        s = set(isl); seeds = [isl[0]]; cen = {f: np.array(f.calc_center_median()) for f in isl}
        def grow(ss):
            d = {f: 0.0 for f in ss}; own = {f: i for i, f in enumerate(ss)}; h = [(0.0, f.index, f) for f in ss]
            while h:
                x, _, f = heapq.heappop(h)
                if x > d[f]: continue
                for e in f.edges:
                    if e.seam: continue
                    for g in e.link_faces:
                        if g in s and g is not f:
                            n = x + np.linalg.norm(cen[f] - cen[g]) * (1 + 2 * max(0, .5 - occ[e.verts[0].index]))
                            if n < d.get(g, 1e18): d[g] = n; own[g] = own[f]; heapq.heappush(h, (n, g.index, g))
            return d, own
        for _ in range(3): d, _o = grow(seeds[:1]); seeds = [max(d, key=d.get)]
        while len(seeds) < k: d, _o = grow(seeds); seeds.append(max(d, key=d.get))
        _, own = grow(seeds)
        for f in isl:
            for e in f.edges:
                g = [x for x in e.link_faces if x in s]
                if len(g) == 2 and own.get(g[0]) != own.get(g[1]): e.seam = True
    todo = islands(bm, list(bm.faces)); done = []; it = 0
    while todo and it < 5000:
        it += 1; isl = todo.pop(); fs = set(isl); inner = {e for f in isl for e in f.edges if not e.seam}; chi, B = corners(isl); vs = {v for f in isl for v in f.verts}
        bnd = {v for f in isl for e in f.edges if e.seam for v in e.verts}
        if len(isl) > 2 and (chi != 1 or (chi == 1 and B == 0)):
            if B == 0:                                                 # fechada: árvore de costuras ligando todas as pontas
                T, L = tips(isl, inner); tree = {T[0]}
                for t in sorted(T[1:], key=lambda v: (v.co - T[0].co).length):
                    es = path({t}, tree, inner, cost)
                    for e in es: e.seam = True; tree.update(e.verts)
                    tree.add(t)
            else:                                                      # anel/alça: liga as bordas entre si
                loops = []; left = set(bnd)
                while left:
                    st = [left.pop()]; c = set(st)
                    while st:
                        v = st.pop()
                        for e in v.link_edges:
                            if e.seam:
                                w = e.other_vert(v)
                                if w in left: left.discard(w); c.add(w); st.append(w)
                    loops.append(c)
                es = path(loops[0], set().union(*loops[1:]), inner, cost) if len(loops) > 1 else []
                if es:
                    for e in es: e.seam = True
                else: split(isl)                                       # gênero > 0
            nxt = islands(bm, isl)
            if len(nxt) == 1 and corners(nxt[0]) == (chi, B): split(isl); nxt = islands(bm, isl)
            todo += nxt; continue
        u = unwrap(isl)
        if (u[2] > a.estica or u[3] > .01 * len(isl) or u[5] > a.var or u[6] > .004) and len(isl) > 6:
            n0 = len(islands(bm, isl)); split(isl); nxt = islands(bm, isl)
            if len(nxt) > n0: todo += nxt; continue
        if u[3] > .02 * len(isl) or u[6] > .03 or u[2] > 4:                                   # sobra minúscula e torcida: projeção plana, sem dobras
            planar(isl, uvl); u = (0, "PLANAR", 1.0, 0, None, 0, 0)
        done.append((isl, u))
    # fusão gulosa: junta ilhas pequenas à vizinha com a maior costura em comum, se continuar aberta, sem dobra e pouco esticada
    import time; t0 = time.time(); D = {i: x for i, x in enumerate(done)}; own = {f: i for i, (isl, _) in D.items() for f in isl}; q = sorted(D, key=lambda i: len(D[i][0])); tried = set()
    while q and time.time() - t0 < a.fundir_seg:
        i = q.pop(0)
        if i not in D: continue
        nb = defaultdict(list)
        for f in D[i][0]:
            for e in f.edges:
                if e.seam and e.smooth and len(e.link_faces) == 2:
                    g = e.link_faces[0] if e.link_faces[1] is f else e.link_faces[1]
                    if own[g] != i and lab[g.index] == lab[f.index]: nb[own[g]].append(e)
        for j in sorted(nb, key=lambda j: -sum(e.calc_length() for e in nb[j]))[:3]:
            key = (min(i, j), max(i, j), len(D[i][0]) + len(D[j][0]))
            if key in tried: continue
            tried.add(key)
            for e in nb[j]: e.seam = False
            m = D[i][0] + D[j][0]; ok_ = corners(m)[0] == 1
            if ok_:
                old = {f: [l[uvl].uv.copy() for l in f.loops] for f in m}; u = unwrap(m); ok_ = u[2] <= a.estica and u[3] == 0 and u[6] == 0 and u[5] < a.var * .85
                if not ok_:
                    for f, us in old.items():
                        for l, c in zip(f.loops, us): l[uvl].uv = c
            if ok_:
                D[i] = (m, u); del D[j]
                for f in m: own[f] = i
                q.append(i); break
            for e in nb[j]: e.seam = True
    done = list(D.values())
    # costuras internas longas não precisam ser vivas; só arestas vivas mudam o sombreamento
    for isl, u in done:                                                # densidade de texel uniforme
        a3 = sum(f.calc_area() for f in isl); au = 0
        for f in isl: q = [l[uvl].uv for l in f.loops]; au += abs((q[1] - q[0]).cross(q[2] - q[0])) / 2
        k = math.sqrt(a3 / max(au, 1e-14)); P = [l[uvl] for f in isl for l in f.loops]; cs, sn = 1.0, 0.0
        if a.por_partes:                                               # gira para o crescimento apontar p/ cima da imagem: o veio fica vertical em todas as ilhas
            G = np.zeros(2)
            for f in isl:
                t = [np.array(l[uvl].uv[:]) for l in f.loops]; y = [(l.vert.co.z if lab[f.index] == 0 else cresce[l.vert]) for l in f.loops]; M = np.array([t[1] - t[0], t[2] - t[0]]); dt = np.linalg.det(M)
                if abs(dt) > 1e-14: G += np.linalg.solve(M, [y[1] - y[0], y[2] - y[0]]) * abs(dt)
            g = math.atan2(G[0], G[1]); cs, sn = math.cos(g), math.sin(g)
        for q in P: x, y = q.uv; q.uv = ((cs * x - sn * y) * k, (sn * x + cs * y) * k)
        rep.append(dict(obj=o.name, faces=len(isl), p90=round(u[2], 3), invertidas=u[3], metodo=u[1]))
    ps_ = lab.astype(np.int32); bmesh.update_edit_mesh(me); bpy.ops.object.mode_set(mode="OBJECT")
    at = me.attributes.get("parte") or me.attributes.new("parte", "INT", "FACE"); at.data.foreach_set("value", ps_); me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
L = meshes("low_")
for o in bpy.data.objects: o.select_set(o in L)
bpy.context.view_layer.objects.active = L[0]; bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=not a.por_partes, margin_method="FRACTION", margin=a.margem, shape_method="CONCAVE", scale=True); bpy.ops.object.mode_set(mode="OBJECT")
save_blend(W.p("low.blend"))
S = 2048; cnt = np.zeros((S, S), np.uint8); im = Image.new("RGB", (S, S), (24, 24, 28)); d = ImageDraw.Draw(im); rng = np.random.default_rng(2); dens = []
for o in L:
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv.active
    for isl in islands(bm, list(bm.faces)):
        col = tuple(int(x) for x in rng.integers(90, 235, 3))
        for f in isl:
            q = [(l[uvl].uv.x * S, (1 - l[uvl].uv.y) * S) for l in f.loops]; d.polygon(q, fill=col, outline=(30, 30, 30)); cx, cy = np.mean(q, 0); z = [(cx + (x - cx) * .7, cy + (y - cy) * .7) for x, y in q]
            x0, y0 = np.floor(np.min(z, 0)).astype(int).clip(0, S - 1); x1, y1 = (np.ceil(np.max(z, 0)).astype(int) + 1).clip(1, S); t = Image.new("L", (int(x1 - x0), int(y1 - y0))); ImageDraw.Draw(t).polygon([(x - x0, y - y0) for x, y in z], fill=1); cnt[y0:y1, x0:x1] += np.asarray(t)
            u = np.array(q) / S; A2 = abs(np.cross(np.r_[u[1] - u[0], 0], np.r_[u[2] - u[0], 0])[2]) / 2; dens.append((A2, f.calc_area()))
    bm.free()
im.save(W.p("uv.png")); dens = np.array(dens); r = dict(ilhas=len(rep), cobertura=round(float(dens[:, 0].sum()), 3), sobreposicao_px=int((cnt > 1).sum()), invertidas=sum(x["invertidas"] for x in rep), pior_p90=max(x["p90"] for x in rep), texel_por_unidade_2048=round(2048 * math.sqrt(dens[:, 0].sum() / dens[:, 1].sum()), 1))
W.save("uv.json", dict(resumo=r, ilhas=rep)); print("UV", r)
