# Lições e armadilhas

## Ambiente
- bpy 5.3 exige Python 3.13. Renderize com Cycles em CPU: Eevee e Workbench precisam de tela.
- Meça tempos: numa máquina de 4 núcleos, com objeto de 35 mil triângulos, UV leva ~50 s e bake 2K ~40 s.

## Malha de entrada
- STL e glTF chegam com vértices duplicados: `01_scan.py` solda. "Sopa de triângulos" (milhares de pedaços) precisa de um remesh por voxel antes.
- `00_galhos.py` espera um único componente conexo por árvore, com o tronco para cima (+Z).

## Deformação de galhos
- Suavizar o DESLOCAMENTO enruga trechos que só giraram (em malha irregular o laplaciano de uma rotação não é zero). Suavize a transformação.
- Girar em torno do eixo do pai torce o galho; use a menor rotação que leva à nova direção.
- Rotações de bifurcações próximas se acumulam: suavize ao longo do esqueleto e deixe raminhos seguirem o pai.
- Só una nós do esqueleto do mesmo nível de distância; unir níveis diferentes desmonta a árvore.

## Retopologia
- Instant Meshes com pouco orçamento abre buracos em galhos e pontas finas. O script rejeita o candidato com arestas abertas.
- Triangule antes do bake e exporte a mesma triangulação, senão a normal mostra "X" nos quads.

## UV
- Unwrap por script precisa do modo de seleção FACE: em modo vértice faces vizinhas entram e são sobrescritas.
- Forma ramificada fechada: costuras precisam alcançar cada ponta. Depois a fusão gulosa reduz as ilhas (378 → 139 num teste).

## Bake
- Asse cada par densa/simplificada sozinho: peças encostadas sujam a normal uma da outra.
- Faça o padding depois, fora do Blender: a margem do segundo objeto invade ilhas do primeiro.
- Normal OpenGL (Blender, Unity, Godot) e DirectX (Unreal) diferem no canal verde: os dois são exportados.

## Textura
- Máscara: PNG sem perdas, mesmo tamanho da base, branco = editável. Base entre 512 px e 2K.
- A IA tende a pintar luz e sombra. O prompt pede albedo plano; se vier sombreado, gere de novo ou corrija com novo prompt.
- 4K é provavelmente ampliação do modelo, não detalhe novo. Para mais detalhe real, use mais lotes com `--celula 1024` e partes separadas.
