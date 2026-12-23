---
name: objeto-retopo-bake-nanobanana
description: Transforma a malha densa de um OBJETO (árvore, prop, móvel, arma, pedra, veículo, scan ou malha gerada por IA) em um asset leve e texturizado - retopologia, UV, bake de normal map e AO da malha densa para a simplificada e textura PBR pintada com Nano Banana 3 (Gemini). Use sempre que o usuário enviar FBX/OBJ/GLB/STL/PLY/BLEND de um objeto e pedir retopologia, reduzir polígonos, low poly, high to low, bake de normal, criar UV ou texturizar com nanobanana/IA, separar objetos de um arquivo, ou abrir/espalhar galhos de uma árvore achatada, mesmo que não cite "skill". Não é para personagens ou corpos humanoides.
compatibility: Linux com Python 3.13 (bpy 5.x via pip), ~3 GB de disco, sem GPU. A pintura é feita pelo usuário no Google Flow/app Gemini, ou pela API paga se ele pedir.
---

# Objeto denso → retopologia → UV → bake → textura com Nano Banana 3

## Roteiro (siga sempre, sem parar para perguntas técnicas)
| | Quem | O quê |
|---|---|---|
| 1 | Usuário | envia a malha, o estilo de arte e uma imagem de referência |
| 2 | Claude | entrega o pacote do Flow (guias + referência + prompt), com retopologia, UV e normal já prontas |
| 3 | Usuário | gera a imagem no Google Flow com o Nano Banana 3 e manda de volta |
| 4 | Claude | aplica a textura, retoca e entrega FBX, GLB, .blend e mapas, com prints |

**Pergunte só o que falta da etapa 1** (malha, estilo ou referência), numa mensagem só. Enquanto espera, adiante a geometria, que não depende de estilo nem de referência.
Não pergunte sobre triângulos, UV, resolução, modo de pintura, roughness ou formato: decida pelas regras abaixo, diga a escolha em uma linha e siga.
Vários objetos num arquivo: separe com `00_separar.py` e faça um pacote por objeto. Se o usuário pedir mudança de forma (galhos, peças), faça antes da etapa 2.

### Etapa 2: da malha ao pacote
```bash
$PY scripts/pacote.py --work $W --nome Bau --src malha.fbx        # abra scan.png
$PY scripts/pacote.py --work $W --nome Bau --tipo rigido --material madeira=00-14 ferro=15-22   # ~1 a 5 min; rode em segundo plano se a malha for grande
$PY scripts/pacote.py --work $W --nome Bau --prompt prompt.txt --ref referencia.jpg
```
- `--tipo organico` para forma contínua (árvore, pedra, osso); `rigido` para peça fabricada. Triângulos: automático (4 mil + 100 por peça, até 12 mil); passe `--tris` se o usuário disser o uso.
- Regiões do mapa: objeto de várias peças usa `--material nome=números` (os números das peças em `scan.png`/`scan.json`; toda peça precisa de um material).
  Peça única usa corpo / apêndices / base, com `--base .09` se o pé tiver material próprio. `guias/guias.json` diz que cor virou cada região.
- Abra `bake.png`, o mapa de regiões e o modelo 3D antes de entregar. Se algo falhar nos critérios de aceite, corrija com os scripts avulsos e refaça.
- Prompt: copie `references/prompt_uv.txt`, preencha `[SUBJECT]`, `[REGIONS]` e `[STYLE]` em inglês. Tire materiais e cores (em hex) olhando a imagem de referência, uma linha por cor de região.
- Mensagem ao usuário: anexe o zip e diga só isto: anexar as imagens 1 a 5 na ordem, colar o prompt, gerar em 1:1 na maior resolução, escolher a variação em que as ilhas não
  saíram do lugar e mandar a imagem sem recortar. Em conjuntos, sugira anexar a textura do primeiro objeto como imagem 6, só para cor e pincelada.

### Etapa 4: da pintura à entrega
```bash
$PY scripts/finalizar.py --work $W --nome Bau --img pintura.jpg [--retoque --base .05]
```
- Recusada (`encaixe` < 0,93): peça outra variação e diga o porquê em uma linha. Depois de duas recusas, passe para o modo de vistas.
- Abra a prévia e olhe de perto as emendas, as pontas e a base. Retoque sem pedir licença: `--retoque` se há material claro sobre escuro, `--lascas`, `--claro-ate`, `--costura`.
- Entregue `entrega/<nome>_final.zip` e a prévia. Diga o que foi retocado e o que ainda se vê de perto. Unreal usa `normal_directx`.
- Guarde a pasta `--work` num lugar que sobreviva à sessão: entre as etapas 2 e 4 podem passar dias, e a pintura só serve para aquela UV.

## Modos de pintar
- **Direto na UV** (padrão, é o do roteiro): uma imagem por objeto. Só funciona com ilhas grandes. A IA não sabe quais ilhas se tocam, então pode haver diferença de tom nas costuras.
- **Vistas** (reserva): a IA pinta renders do objeto e os scripts projetam na UV. Sem problema de costura, mas exige 2 a 3 rodadas. Use se restarem mais de ~70 ilhas
  no guia ou se a pintura na UV voltar desalinhada duas vezes.

## Preparação
```bash
bash scripts/install_env.sh            # cria .venv-obj
PY=$PWD/.venv-obj/bin/python; W=$PWD/work/objeto     # uma pasta --work por objeto
```
## Scripts avulsos (para corrigir ou refazer um passo)
Rode um por vez e **abra a imagem que ela gera** antes de seguir. Os números não mostram tudo.

| Etapa | Comando | Confira |
|---|---|---|
| Separar (se houver vários objetos) | `$PY scripts/00_separar.py --src a.fbx --saida pasta --nomes x y` | um FBX por objeto |
| 1. Diagnóstico | `$PY scripts/01_scan.py --work $W --src obj.fbx` | `scan.png` (cores = componentes), `scan.json` |
| Galhos achatados (opcional) | `$PY scripts/00_galhos.py --work $W --seed 1` | ver abaixo |
| 2. Retopologia | `$PY scripts/02_retopo.py --work $W --tris 5000` | `retopo.png`, `retopo.json` |
| 3. UV | `$PY scripts/03_uv.py --work $W` (`--sem-vivas` se orgânico) | `uv.png` |
| 4. Bake | `$PY scripts/04_bake.py --work $W --res 2048` | `bake.png`: densa × sem normal × com normal |
| 5b. Guias de UV (modo direto) | `$PY scripts/05b_guias_uv.py --work $W --nome Barril` (`--base .09` separa raízes/pés) | `guias/`: 4 imagens |
| 7b. Aplicar a pintura da UV | `$PY scripts/07b_aplicar_uv.py --work $W --img pintura.png` | `aplicar_albedo.json`, depois a etapa 8 |
| 5. Folha de vistas | `$PY scripts/05_vistas.py --work $W --lote 1 --descricao "..." --estilo "..."` | `ia/lote1_albedo_base.png` |
| 6. Pintura | usuário no Flow com `_base.png` + `_prompt.txt` (ou `06_nanobanana.py`, via API) | `ia/lote1_albedo_ia.png` |
| 7. Projeção | `$PY scripts/07_projetar.py --work $W` | `projecao_albedo.json` |
| 8. Exportar | `$PY scripts/08_exportar.py --work $W --nome Barril` | `export/`: FBX, GLB, .blend, mapas, prévia |

Repita 5-6-7 com `--lote 2` e `--lote 3`: cada lote escolhe as vistas que mais cobrem o que falta. Pare com `coberto_pct` ≥ 97.
Depois, se o objeto tiver materiais diferentes, repita com `--mapa roughness` (e `metallic` se houver metal), nos mesmos lotes.

## Decisões
- **Orçamento de triângulos**: referência: prop pequeno 500-2.000, médio 2.000-6.000,
  peça principal ou forma muito ramificada 6.000-15.000. `--peso 02=1.5` dá mais malha a um componente.
- **Método de retopologia**: o script testa três por componente e mede o desvio contra a malha densa.
  `revolucao` refaz sólidos de torno com loops perfeitos; `instant` gera quads que seguem a forma; `decimado` preserva cantos vivos
  e pontas finas, com topologia menos limpa. Force com `--metodo 03=decimado`, refaça só um com `--so 03`.
- **Costuras**: objetos de fabricação usam aresta viva = costura (evita gradiente ruim na normal). Orgânicos usam `--sem-vivas`.
- **Descrição e estilo**: escreva em inglês, concreto: materiais, cores, desgaste, acabamento. Imagens de referência vão em `--ref`. Exemplos em `references/prompts.md`.

## Modo direto na UV
1. `03_uv.py --por-partes --margem .005 --estica 2.6 --var .9 --fundir-seg 60` (mais `--sem-vivas` se orgânico): corta entre corpo e apêndices, deixa as ilhas em pé
   no sentido do crescimento. Se sobrarem muitas ilhas, tente `--estica 3.5 --var 1.2` e compare `uv.png`. Rode o bake de novo depois de mexer na UV.
2. `05b_guias_uv.py`: ilhas minúsculas ficam fora do guia de propósito (a IA as erraria) e são completadas pela cor dos vizinhos em 3D.
3. Entregue as 4 imagens, a referência de cor como 5ª e o prompt de `references/prompt_uv.txt` com `[SUBJECT]`, `[REGIONS]` e `[STYLE]` preenchidos. Peça 1:1, na maior resolução.
4. `07b_aplicar_uv.py` corrige deslocamento e escala, recusa se as ilhas não batem (`encaixe` < 0,93) e suaviza o tom nas costuras (`--costura` = alcance em pixels).
   Objeto com material claro sobre escuro (casca/madeira, tinta/metal): some `--retoque`. Ele desmancha em lascas o corte seco nas costuras, tira o claro das
   pontas e do chão (`--claro-ate`, `--base`) e iguala o tom do escuro. Se aparecerem manchas tipo camuflagem, diminua `--lascas`.
   Compare `tex/albedo_original.png` com `tex/albedo.png` no modelo. Costura ainda visível: aumente o alcance ou repinte a região pelo modo de vistas.

## Galhos achatados
`00_galhos.py` serve quando a copa está num plano só. Ele gira cada galho em torno do galho-pai, sem mudar comprimento ou espessura.
Rode 4 seeds em pastas diferentes (copie `high.blend` e `scan.json`), compare os renders e fique com a melhor: copa cheia nos quatro
lados, `autointerseccoes_depois` baixo, `estiramento_p1_p99` perto de 1 (0,9-1,15). Copa pendendo para um lado: aumente
`--ang 60 150 --ang-principal 65`. Muitas fusões de galhos: mude `--bin`. Galho enrugado: aumente `--suave`.

## Modo de vistas: Flow/app Gemini (padrão) ou API
**Padrão: o usuário gera a imagem** no Google Flow ou no app Gemini com o Nano Banana 3. A cada lote, entregue `ia/loteN_<mapa>_base.png` e o texto de
`_prompt.txt` (cole o prompt na mensagem, com o bloco de cores fácil de editar). Peça: formato 1:1, 2K, sem recortar, e que escolha a variação que
não mudou a silhueta. Salve o retorno como `ia/loteN_<mapa>_ia.png` e rode a etapa 7. O lote 2 só pode ser montado depois de projetar o 1.
Em vários objetos do mesmo conjunto, anexe o resultado do primeiro como referência de cor do segundo.
Sem máscara, a figura pode voltar deslocada ou em outra escala: `07_projetar.py` realinha cada vista pela silhueta (campo `ajuste`).

**API, só se o usuário pedir:** `06_nanobanana.py` lê `GEMINI_API_KEY` ou usa um segredo de rede, e envia também a máscara. Nunca peça a chave no chat.
É paga (modelo `gemini-nano-banana-3`): confira o preço atual e avise antes. Se o ID for recusado, veja a documentação do Google e passe `--modelo`.

## Critérios de aceite
- Retopologia: `p95_pct` ≤ 1, sem arestas abertas novas, silhueta igual à densa em `bake.png`.
- UV: 0 invertidas, `pior_p90` ≲ 2 nas ilhas grandes. `sobreposicao_px` conta também arredondamento em triângulos minúsculos: olhe `uv.png`.
- Bake: `com_normal` bem menor que `sem_normal`; `texels_sem_acerto_pct` < 1.
- Projeção: `silhueta` ≥ 0,95 por vista. Vista descartada = a IA mexeu na forma: gere de novo. `--forcar` só em último caso.
- Prévia: gire o objeto e procure costura de cor, sombra pintada no albedo e detalhe duplicado.

Relate com números e diga o que não foi verificado. Problemas conhecidos e soluções: `references/licoes.md`.
