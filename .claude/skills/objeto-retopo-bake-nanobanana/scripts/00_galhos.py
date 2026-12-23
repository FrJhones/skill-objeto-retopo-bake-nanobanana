"""OPCIONAL, para árvores/corais/estruturas ramificadas: espalha em 3D uma copa que está achatada num plano só.
Extrai o esqueleto por distância geodésica a partir do tronco, gira cada galho em torno do eixo do galho-pai (com rampa suave,
sem mudar comprimentos nem espessuras) e procura a combinação que dá mais volume sem galhos se cruzando.
Tronco abaixo de --z0, casca e raízes não mudam. Entrada: high.blend; saída: high.blend (com cópia em high_antes.blend), galhos.json"""
from common import *
import shutil, time
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra, connected_components
p = parser(__doc__); p.add_argument("--obj", default="high_00"); p.add_argument("--z0", type=float, default=.22, help="altura (fração) do tronco a partir da qual pode mexer")
p.add_argument("--ang", type=float, nargs=2, default=(45, 120), help="faixa de giro dos galhos laterais, em graus"); p.add_argument("--ang-principal", type=float, default=30)
p.add_argument("--tentativas", type=int, default=600); p.add_argument("--seed", type=int, default=1); p.add_argument("--bin", type=float, default=.011, help="passo do esqueleto, fração da diagonal"); p.add_argument("--min-galho", type=float, default=.06, help="galhos mais curtos que isto (fração da diagonal) acompanham o pai"); p.add_argument("--suave", type=int, default=14, help="passos de suavização da rotação; aumente se enrugar"); p.add_argument("--subdiv", type=int, default=1)
a = p.parse_args(); W = Work(a.work)
if not os.path.exists(W.p("high_antes.blend")): shutil.copy(W.p("high.blend"), W.p("high_antes.blend"))
open_blend(W.p("high_antes.blend")); o = bpy.data.objects[a.obj]; me = o.data
if a.subdiv:
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=a.subdiv, use_grid_fill=True); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
V, T = tri_arrays(me); V = V.astype(float); nv = len(V); lo, hi = V.min(0), V.max(0); diag = np.linalg.norm(hi - lo); z0 = lo[2] + a.z0 * (hi[2] - lo[2])
E = np.unique(np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0); L = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
up = V[:, 2] >= z0; k = up[E].all(1); G = coo_matrix((L[k], (E[k, 0], E[k, 1])), shape=(nv, nv)).tocsr()
S = coo_matrix((np.ones(k.sum() * 2), (np.r_[E[k, 0], E[k, 1]], np.r_[E[k, 1], E[k, 0]])), shape=(nv, nv)).tocsr(); S2 = (S @ S).tocoo(); q2 = S2.row < S2.col   # vizinhos de 2ª ordem: distância menos "em degraus"
G = coo_matrix((np.linalg.norm(V[S2.row[q2]] - V[S2.col[q2]], axis=1), (S2.row[q2], S2.col[q2])), shape=(nv, nv)).tocsr().maximum(G); nc, lab = connected_components(G, directed=False)
crown = lab == lab[int(V[:, 2].argmax())]; cross = E[up[E].sum(1) == 1]; src = np.unique(cross[up[cross]]); src = src[crown[src]]
dist = dijkstra(G, directed=False, indices=src, min_only=True); dist[~crown] = np.inf
# --- esqueleto: componentes conexos de cada faixa de distância ---
h = a.bin * diag; b = np.where(crown, np.floor(np.where(crown, dist, 0) / h), -1).astype(int); same = k & (b[E[:, 0]] == b[E[:, 1]]) & crown[E[:, 0]]
_, node = connected_components(coo_matrix((np.ones(same.sum()), (E[same, 0], E[same, 1])), shape=(nv, nv)), directed=False)
# uma faixa com dois "pais" é o mesmo anel partido em pedaços: une os pais, do topo p/ a base, até sobrar uma árvore
root = np.arange(node.max() + 1)
def find(x):
    while root[x] != x: root[x] = root[root[x]]; x = root[x]
    return x
X = E[k & crown[E[:, 0]]]; X = X[b[X[:, 0]] != b[X[:, 1]]]; X = np.where((b[X[:, 0]] < b[X[:, 1]])[:, None], X[:, ::-1], X); merges = 0      # coluna 0 = faixa mais alta
pairs = np.unique(np.c_[b[X], node[X]], axis=0)                     # nível alto, nível baixo, nó alto, nó baixo
for lv in range(b.max(), 0, -1):
    up1 = {}
    for _, lb, n, m in pairs[pairs[:, 0] == lv]: up1.setdefault((find(n), lb), set()).add(find(m))     # só une nós do mesmo nível
    for ms in up1.values():
        ms = list(ms)
        for m in ms[1:]:
            if find(m) != find(ms[0]): root[find(m)] = find(ms[0]); merges += 1
root[:] = [find(x) for x in range(len(root))]; z = node[crown & (b == 0)]; node = root[node]; node[crown & (b == 0)] = node[crown & (b == 0)].min()
ids, inv = np.unique(node[crown], return_inverse=True); N = len(ids); nd = np.full(nv, -1); nd[crown] = inv; cv = np.where(crown)[0]
cnt = np.bincount(inv, minlength=N); P = np.stack([np.bincount(inv, V[cv, i], N) / cnt for i in range(3)], 1); lev = np.zeros(N, int); lev[inv] = b[cv]
rad = np.bincount(inv, np.linalg.norm(V[cv] - P[inv], axis=1), N) / cnt; par = np.full(N, -1); best = {}
for u, v in E[k & crown[E[:, 0]] & (b[E[:, 0]] != b[E[:, 1]])]:
    n, m = nd[u], nd[v]
    if lev[n] < lev[m]: n, m = m, n
    best.setdefault(n, {}); best[n][m] = best[n].get(m, 0) + 1
for n, x in best.items(): par[n] = max(x, key=lambda m: (lev[m], x[m]))
order = np.argsort(lev, kind="stable"); ch = [[] for _ in range(N)]
for n in order:
    if par[n] >= 0: ch[par[n]].append(n)
sub = np.zeros(N); depth = np.zeros(N)
for n in order[::-1]:
    if par[n] >= 0: s = np.linalg.norm(P[n] - P[par[n]]); sub[par[n]] += sub[n] + s; depth[par[n]] = max(depth[par[n]], depth[n] + h)
for _ in range(3):                                                     # linha central suave
    Pn = P.copy(); c_ = np.array([n for n in range(N) if par[n] >= 0 and len(ch[n]) == 1]); Pn[c_] = .5 * P[c_] + .25 * P[par[c_]] + .25 * P[[ch[n][0] for n in c_]]; P = Pn
# --- bifurcações: casca/espinhos curtos seguem o pai; o resto pode girar ---
def trunk_axis(n):
    q = n
    for _ in range(4): q = par[q] if par[q] >= 0 else q
    d = P[n] - P[q]; return d / max(np.linalg.norm(d), 1e-9) if q != n else np.array([0, 0, 1.0])
joints = []
for n in order:
    real = [c for c in ch[n] if depth[c] + h > max(2.2 * rad[n], a.min_galho * diag)]
    if len(real) < 2: continue
    real.sort(key=lambda c: -sub[c]); ax = trunk_axis(n)
    for i, c in enumerate(real):
        q = c
        for _ in range(6): q = max(ch[q], key=lambda x: sub[x]) if ch[q] else q
        d = P[q] - P[n]; joints.append((c, ax, i == 0, min(max(9 * rad[c], 7 * h), max(depth[c] * .7, 4 * h)), d / max(np.linalg.norm(d), 1e-9)))
jid = {c: i for i, (c, *_) in enumerate(joints)}; J = len(joints)
print(f"esqueleto: {N} nós, {J} galhos ajustáveis, {merges} fusões de galhos", flush=True)
anc = [[] for _ in range(N)]
for n in order: anc[n] = (anc[par[n]] if par[n] >= 0 else []) + ([jid[n]] if n in jid else [])
def rot(ax, t):
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
# núcleo de suavização ao longo da árvore: a curvatura se distribui e bifurcações próximas não acumulam dobra
_i = np.where(par >= 0)[0]; _j = par[_i]; Kt = np.eye(N)
_A = np.zeros((N, N)); _A[_i, _j] = 1; _A[_j, _i] = 1; _A += np.eye(N) * 1; _A /= _A.sum(1, keepdims=True)
for _ in range(a.suave): Kt = _A @ Kt
def swing(j, t):
    """menor rotação que leva a direção do galho à direção girada em torno do pai: evita torcer (e enrugar) o galho no próprio eixo"""
    d = joints[j][4]; e = rot(joints[j][1], t) @ d; x = np.cross(d, e); s = np.linalg.norm(x); return (x / s, math.atan2(s, d @ e)) if s > 1e-6 else (d, 0.0)
def pose(th):
    sw = [swing(j, t) for j, t in enumerate(th)]
    R = np.zeros((N, 3, 3)); Q = P.copy()
    for n in order:
        M = np.eye(3)
        for j in anc[n]:
            c, _, _, Lr, _ = joints[j]; w = min(1.0, (lev[n] - lev[c] + 1) * h / Lr); w = w * w * (3 - 2 * w); M = M @ rot(sw[j][0], sw[j][1] * w)
        R[n] = M
    U, _, Vt = np.linalg.svd(np.tensordot(Kt, R, 1)); R = U @ Vt; R[lev < 3] = np.eye(3)
    for n in order:
        if par[n] >= 0: Q[n] = Q[par[n]] + (R[par[n]] + R[n]) / 2 @ (P[n] - P[par[n]])
    return R, Q
ch_nodes = np.array([n for n in range(N) if anc[n]]); far = None; ii, jj = np.triu_indices(N, 1)
gd = dijkstra(coo_matrix((np.linalg.norm(P[np.where(par >= 0)[0]] - P[par[par >= 0]], axis=1), (np.where(par >= 0)[0], par[par >= 0])), shape=(N, N)), directed=False)
need = 1.3 * (rad[ii] + rad[jj]) + .3 * h; ok = gd[ii, jj] > 3 * need; ii, jj, need = ii[ok], jj[ok], need[ok]
tips = np.array([n for n in range(N) if not ch[n] and anc[n]])
X0 = P[ch_nodes][:, :2].mean(0)
C0 = X0; W0 = np.linalg.norm(P[tips][:, :2] - C0, axis=1).mean()
def score(Q):
    clash = int((((Q[ii] - Q[jj]) ** 2).sum(1) < need ** 2).sum()); X = Q[ch_nodes][:, :2]; X = X - X.mean(0); ev = np.linalg.eigvalsh(X.T @ X); vol = math.sqrt(ev[0] / ev[1])
    wide = np.linalg.norm(Q[tips][:, :2] - C0, axis=1).mean() / W0
    az = np.arctan2(*(Q[tips][:, :2] - C0).T); H = np.histogram(az, 12, (-np.pi, np.pi))[0] / len(tips); ent = -(H[H > 0] * np.log(H[H > 0])).sum() / math.log(12)
    off = np.linalg.norm(X0 - Q[ch_nodes][:, :2].mean(0)) / diag
    drop = np.maximum(0, P[tips][:, 2] - Q[tips][:, 2] - .06 * diag).mean() / diag
    return 1.2 * min(vol, .8) + ent + 1.5 * min(wide, 1.05) - .25 * clash - 14 * drop - 7 * off, dict(cruzamentos=clash, volume=round(vol, 3), azimute=round(float(ent), 3), abertura=round(float(wide), 3))
rng = np.random.default_rng(a.seed); A0, A1 = np.radians(a.ang); Am = math.radians(a.ang_principal); t0 = time.time()
def draw(j):
    return rng.uniform(-Am, Am) if joints[j][2] else rng.choice([-1, 1]) * rng.uniform(A0, A1)
base = score(P); bestv = None
for it in range(a.tentativas):                                         # 1/3 sorteio global, 2/3 refinamento local
    if it < a.tentativas // 3 or bestv is None: th = np.array([draw(j) for j in range(J)])
    else:
        th = bestv[1].copy()
        for j in rng.choice(J, rng.integers(1, 4), replace=False): th[j] = draw(j)
    s = score(pose(th)[1])
    if bestv is None or s[0] > bestv[0]: bestv = (s[0], th, s[1])
print("antes ", base[1], "\ndepois", bestv[2], f"({time.time() - t0:.0f}s)")
R, Q = pose(bestv[1])
# --- aplica: cada vértice mistura a transformação do nó com a do pai (contínuo ao longo do galho) ---
# Suaviza a TRANSFORMAÇÃO (matriz 3x4 por vértice), nunca o deslocamento: suavizar deslocamento enruga trechos que só giraram.
tr = Q - np.einsum("nij,nj->ni", R, P); aff = np.concatenate([R.reshape(N, 9), tr], 1); n = nd[cv]; m = np.where(par[n] >= 0, par[n], n)
f = np.clip(dist[cv] / h - b[cv], 0, 1)[:, None]; F = np.tile(np.r_[np.eye(3).ravel(), 0, 0, 0], (nv, 1)); F[cv] = f * aff[n] + (1 - f) * aff[m]
A = coo_matrix((np.ones(len(E) * 2), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(nv, nv)).tocsr(); deg = np.asarray(A.sum(1)).ravel()[:, None]; fix = ~crown
for _ in range(12): F0 = F[fix]; F = .5 * F + .5 * (A @ F) / deg; F[fix] = F0
V2 = np.einsum("nij,nj->ni", F[:, :9].reshape(-1, 3, 3), V) + F[:, 9:]; me.vertices.foreach_set("co", V2.astype(np.float32).ravel()); me.update()
def selfx(V):
    q = BVHTree.FromPolygons(V.tolist(), T.tolist()); S = [set(t) for t in T.tolist()]; return sum(1 for i, j in q.overlap(q) if i < j and not S[i] & S[j])
L2 = np.linalg.norm(V2[E[:, 0]] - V2[E[:, 1]], axis=1); r = L2 / np.maximum(L, 1e-9)
rep = dict(antes=base[1], depois=bestv[2], autointerseccoes_antes=selfx(V), autointerseccoes_depois=selfx(V2), estiramento_p1_p99=[round(float(x), 3) for x in np.percentile(r, [1, 99])], dim_antes=(hi - lo).round(4).tolist(), dim_depois=(V2.max(0) - V2.min(0)).round(4).tolist(), galhos=J)
W.save("galhos.json", rep); print(rep); save_blend(W.p("high.blend"))
s = W.load("scan.json")
if s: L_, H_ = bounds(meshes()); s.update(min=L_.tolist(), max=H_.tolist(), diag=float(np.linalg.norm(H_ - L_))); W.save("scan.json", s)
