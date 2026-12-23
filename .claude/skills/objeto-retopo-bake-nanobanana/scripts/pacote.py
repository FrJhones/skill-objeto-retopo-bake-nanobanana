"""ETAPA 2 do roteiro: malha -> asset simplificado com normal + pacote para o usuário pintar no Flow.
  1ª chamada, --src:    diagnóstico. Abra scan.png e decida --tipo, --base e --material.
  2ª chamada, --tipo:   retopologia, UV, bake e guias. Testa duas UVs e fica com a de ilhas mais legíveis.
  3ª chamada, --prompt: junta guias, referência de cor e o prompt escrito pelo Claude em entrega/<nome>_pacote_flow.zip"""
import argparse, json, os, shutil, subprocess, sys, zipfile
from PIL import Image
AQUI = os.path.dirname(os.path.abspath(__file__)); p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--work", required=True); p.add_argument("--nome", default="Objeto"); p.add_argument("--src")
p.add_argument("--tipo", choices=("organico", "rigido"), help="organico: formas contínuas (árvore, pedra, osso). rigido: peças fabricadas, cantos vivos"); p.add_argument("--tris", type=int, default=0, help="0 = automático"); p.add_argument("--base", type=float, default=0); p.add_argument("--material", nargs="*", default=[]); p.add_argument("--res", type=int, default=2048)
p.add_argument("--prompt", help="arquivo com o prompt pronto (references/prompt_uv.txt preenchido)"); p.add_argument("--ref", help="imagem de referência de cor do usuário"); a = p.parse_args(); W = os.path.abspath(a.work); os.makedirs(W, exist_ok=True); J = lambda *x: os.path.join(W, *x)
def roda(script, *args, work=None):
    r = subprocess.Popen([sys.executable, os.path.join(AQUI, script), "--work", work or W, *map(str, args)], stdout=open(os.path.join(work or W, script[:-3] + ".log"), "w"), stderr=subprocess.STDOUT); r.log = r.args[1]; r.arq = os.path.join(work or W, script[:-3] + ".log"); return r
def espera(r, fatal=True):
    if r.wait() == 0: return True
    print(f"FALHOU {os.path.basename(r.log)}:\n" + "".join(open(r.arq, errors="replace").readlines()[-15:]))
    if fatal: raise SystemExit(1)
    return False
if a.src:
    espera(roda("01_scan.py", "--src", os.path.abspath(a.src))); print("DIAGNOSTICO", J("scan.png"), "|", J("scan.json"))
elif a.tipo:
    import bpy
    bpy.ops.wm.open_mainfile(filepath=J("high.blend")); pecas = sum(o.type == "MESH" and o.name.startswith("high_") for o in bpy.data.objects); tris = a.tris or min(12000, 4000 + 100 * pecas)
    espera(roda("02_retopo.py", "--tris", tris)); org = ["--sem-vivas", "--por-partes"]
    ops = dict(a=org + ["--estica", 2.6, "--var", .9], b=org + ["--estica", 3.5, "--var", 1.2]) if a.tipo == "organico" else dict(a=[], b=["--por-partes"])
    rs = {}
    for k, x in ops.items():
        d = J("uv_" + k); os.makedirs(d, exist_ok=True); [shutil.copy(J(f), d) for f in ("low_quads.blend", "high.blend", "scan.json")]; rs[k] = roda("03_uv.py", *x, "--margem", .005, "--fundir-seg", 60, work=d)
    ok = {k: json.load(open(J("uv_" + k, "uv.json")))["resumo"] for k, r in rs.items() if espera(r, False)}
    if not ok: raise SystemExit("Nenhuma UV saiu")
    m = min(ok, key=lambda k: (ok[k]["invertidas"] > 0, ok[k]["ilhas"] * (1 + max(0, ok[k]["pior_p90"] - 4)))); print("UV", ok, "-> escolhida", m)
    for f in ("low.blend", "uv.png", "uv.json"): shutil.copy(J("uv_" + m, f), J(f))
    for k in ops: shutil.rmtree(J("uv_" + k))
    espera(roda("04_bake.py", "--res", a.res)); espera(roda("05b_guias_uv.py", "--nome", a.nome, "--base", a.base, *(["--material", *a.material] if a.material else [])))
    for f in ("02_retopo.log", "04_bake.log", "05b_guias_uv.log"): print(next((l.strip()[:600] for l in reversed(open(J(f), errors="replace").readlines()) if l.startswith(("TOTAL", "BAKE", "GUIAS"))), f))
    print("CONFIRA", J("retopo.png"), J("bake.png"), J("guias", f"{a.nome}_1_mapa_regioes.png"), J("guias", f"{a.nome}_4_modelo_3d.png"))
elif a.prompt:
    t = open(a.prompt, encoding="utf-8").read(); falta = [x for x in ("[SUBJECT]", "[REGIONS]", "[STYLE]") if x in t]
    if falta: raise SystemExit("Prompt incompleto: " + " ".join(falta))
    if not a.ref: raise SystemExit("Faltou --ref: o prompt cita a imagem 5 (referência de cor)")
    os.makedirs(J("entrega"), exist_ok=True); z = zipfile.ZipFile(J("entrega", a.nome + "_pacote_flow.zip"), "w", zipfile.ZIP_DEFLATED); ref = J("guias", a.nome + "_5_referencia_cor.png"); Image.open(a.ref).convert("RGB").save(ref)
    for k in ("1_mapa_regioes", "2_wireframe", "3_relevo", "4_modelo_3d", "5_referencia_cor"): z.write(J("guias", f"{a.nome}_{k}.png"), f"{a.nome}_{k}.png")
    z.writestr(f"{a.nome}_prompt.txt", t); z.close(); print("ENTREGUE", z.filename)
else: p.error("use --src, --tipo ou --prompt")
