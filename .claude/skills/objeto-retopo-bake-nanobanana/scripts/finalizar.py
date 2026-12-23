"""ETAPA 4 do roteiro: pintura do Flow -> textura aplicada, prévia, FBX/GLB/.blend/mapas e zip final. Reabre os arquivos para conferir."""
import argparse, glob, os, shutil, subprocess, sys, zipfile
AQUI = os.path.dirname(os.path.abspath(__file__)); p = argparse.ArgumentParser(description=__doc__); p.add_argument("--work", required=True); p.add_argument("--nome", default="Objeto"); p.add_argument("--img", required=True)
a, extra = p.parse_known_args()                                         # o resto (--retoque, --base, --lascas, --costura...) vai para 07b_aplicar_uv.py
W = os.path.abspath(a.work); J = lambda *x: os.path.join(W, *x)
def roda(script, *args):
    r = subprocess.run([sys.executable, os.path.join(AQUI, script), "--work", W, *args], capture_output=True, text=True); s = r.stdout + r.stderr
    if r.returncode: print("\n".join(s.splitlines()[-12:])); raise SystemExit(f"FALHOU {script}")
    print("\n".join(l for l in s.splitlines() if l.startswith(("APLICADA", "EXPORT", "AVISO"))))
roda("07b_aplicar_uv.py", "--img", os.path.abspath(a.img), *extra); shutil.rmtree(J("export"), ignore_errors=True); roda("08_exportar.py", "--nome", a.nome)
import bpy
for e, f in (("fbx", bpy.ops.import_scene.fbx), ("glb", bpy.ops.import_scene.gltf)):
    bpy.ops.wm.read_factory_settings(use_empty=True); f(filepath=J("export", f"{a.nome}.{e}")); o = [x for x in bpy.data.objects if x.type == "MESH"]; b = next(n for n in o[0].data.materials[0].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    r = dict(tris=sum(len(q.vertices) - 2 for x in o for q in x.data.polygons), uv=all(x.data.uv_layers for x in o), cor=b.inputs["Base Color"].is_linked, normal=b.inputs["Normal"].is_linked); print("CONFERIDO", e, r)
    if not (r["uv"] and r["cor"] and r["normal"]): raise SystemExit("Arquivo exportado incompleto")
os.makedirs(J("entrega"), exist_ok=True); z = zipfile.ZipFile(J("entrega", a.nome + "_final.zip"), "w", zipfile.ZIP_DEFLATED); [z.write(f, os.path.basename(f)) for f in sorted(glob.glob(J("export", "*")))]; z.close(); print("ENTREGUE", z.filename, "| prévia:", J("export", a.nome + "_previa.png"))
