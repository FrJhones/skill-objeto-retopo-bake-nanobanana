"""Envia a folha ao Nano Banana 3 (gemini-nano-banana-3) com edição por máscara e salva ia/loteN_<mapa>_ia.png.
Chave: variável GEMINI_API_KEY, ou segredo de rede do ambiente (aí nenhum valor aparece aqui). Só existe no plano pago da API.
Sem API: abra o Gemini, envie _base.png + referências + o texto de _prompt.txt e salve o resultado como ia/loteN_<mapa>_ia.png."""
import argparse, base64, io, os, sys
from PIL import Image
p = argparse.ArgumentParser(description=__doc__); p.add_argument("--work", required=True); p.add_argument("--lote", type=int, default=1); p.add_argument("--mapa", default="albedo"); p.add_argument("--ref", nargs="*", default=[], help="imagens de referência de material/estilo (até 12)")
p.add_argument("--modelo", default="gemini-nano-banana-3"); p.add_argument("--tamanho", default="2K", choices=["1K", "2K", "4K"]); p.add_argument("--sem-mascara", action="store_true"); a = p.parse_args()
d = os.path.join(a.work, "ia"); n = f"lote{a.lote}_{a.mapa}"; base = os.path.join(d, n + "_base.png"); mask = os.path.join(d, n + "_mask.png"); prompt = open(os.path.join(d, n + "_prompt.txt")).read()
from google import genai
def img(path, tipo=None):
    b = io.BytesIO(); im = Image.open(path); im.convert("L" if tipo == "mask" else "RGB").save(b, "PNG"); r = dict(type="image", mime_type="image/png", data=base64.b64encode(b.getvalue()).decode())
    if tipo: r["annotations"] = [dict(type="image_metadata", reference_type=tipo)]
    return r
itens = [img(base, None if a.sem_mascara else "base_image")] + ([] if a.sem_mascara else [img(mask, "mask")]) + [img(r) for r in a.ref[:12]]
if a.ref: prompt += "\nThe extra images are material/style references only: copy their colors, texture and finish, never their shapes."
cl = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or "definida-no-segredo-de-rede", http_options=dict(api_version="v1beta", timeout=300_000))
try: r = cl.interactions.create(model=a.modelo, input=[dict(type="text", text=prompt)] + itens, response_format=dict(type="image", mime_type="image/png", aspect_ratio="1:1", image_size=a.tamanho))
except Exception as e: sys.exit(f"Falha na API: {type(e).__name__}: {str(e)[:600]}")
o = getattr(r, "output_image", None)
if not o or not o.data: sys.exit("A API não devolveu imagem: " + str(getattr(r, "output_text", ""))[:600])
raw = o.data if isinstance(o.data, (bytes, bytearray)) and not o.data[:4].isalnum() else base64.b64decode(o.data)
im = Image.open(io.BytesIO(raw)).convert("RGB"); im.save(os.path.join(d, n + "_ia.png")); print("OK", n, im.size)
