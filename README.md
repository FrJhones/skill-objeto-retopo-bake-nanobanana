# objeto-retopo-bake-nanobanana

Skill do Claude que transforma a malha pesada de um **objeto** (modelo gerado por IA, scan ou escultura) em um asset leve, com UV, normal map e textura pintada no Google Flow.

Serve para árvores, pedras, móveis, props, construções e peças de cenário. **Não serve para personagens nem corpos humanoides.**

## Como funciona

| Etapa | Quem faz | O que acontece |
|---|---|---|
| 1 | Você | Envia a malha, o estilo de arte e uma imagem de referência |
| 2 | Claude | Simplifica a malha, cria a UV e o normal map e entrega um pacote para o Flow |
| 3 | Você | Gera a textura no Google Flow com o Nano Banana 3 e devolve a imagem |
| 4 | Claude | Aplica a textura, retoca as emendas e entrega os arquivos finais |

Você não precisa saber retopologia, UV ou bake, nem ter o Blender instalado. Essas decisões são da skill.

## O que você precisa

- **Uma conta do Claude** com acesso ao Claude Code.
- **Uma conta do Google** com acesso ao [Google Flow](https://labs.google/flow). Não é preciso chave de API.
- **A malha do objeto** em FBX, OBJ, GLB, STL, PLY ou BLEND.
- **Uma imagem de referência** com as cores e os materiais que você quer. Se a malha foi gerada por IA a partir de uma imagem, use essa mesma imagem.

## Instalação

### Opção 1: Claude Code na nuvem (recomendada)

É a forma em que a skill foi usada até agora.

1. Faça um **fork** deste repositório para a sua conta do GitHub.
2. Abra [claude.ai/code](https://claude.ai/code) e conecte a sua conta do GitHub.
3. Comece uma sessão escolhendo o seu fork. O Claude encontra a skill sozinho.

### Opção 2: Claude Code no seu computador

Os comandos da skill são para Linux. No Windows, use o WSL. Esta opção ainda não foi testada.

```bash
git clone https://github.com/FrJhones/skill-objeto-retopo-bake-nanobanana.git
mkdir -p ~/.claude/skills
cp -r skill-objeto-retopo-bake-nanobanana/.claude/skills/objeto-retopo-bake-nanobanana ~/.claude/skills/
```

Depois disso, a skill fica disponível em todos os seus projetos nesse computador.

Nas duas opções, o Claude instala o que falta no primeiro uso (Python 3.13 e o módulo do Blender). São cerca de 3 GB de disco, e não precisa de placa de vídeo.

## Passo a passo

### 1. Envie o objeto

Anexe a malha e a imagem de referência e escreva o pedido. Um exemplo:

> Quero texturizar este objeto com a skill objeto-retopo-bake-nanobanana.
> Malha: Pedra.fbx
> Estilo de arte: pintado à mão, no estilo da série Arcane
> Referência: a imagem anexada

Diga também, se for o caso:

- **Vários objetos no mesmo arquivo:** "separe cada pedra em um arquivo".
- **Mudança na forma:** "abra a porta e a janela, porque o jogador vai entrar na casa". Peça isso agora: depois que a textura é pintada, mudar a forma obriga a refazer a pintura.
- **Limite de triângulos:** "no máximo 3 mil triângulos". Sem limite, a skill escolhe.

### 2. Receba o pacote do Flow

O Claude entrega um zip com seis arquivos:

| Arquivo | Para que serve |
|---|---|
| `1_mapa_regioes` | Mostra onde fica cada pedaço da superfície. Cada cor é uma região |
| `2_wireframe` | A malha aberta, com as bordas em vermelho |
| `3_relevo` | As partes altas e fundas, para a pintura acompanhar a forma |
| `4_modelo_3d` | O objeto visto de quatro lados |
| `5_referencia_cor` | A sua imagem de referência |
| `prompt.txt` | O texto para colar no Flow |

Objetos grandes, ou com interior, podem vir em mais de um pacote. Cada pacote gera uma imagem.

### 3. Gere a textura no Flow

1. Abra o [Google Flow](https://labs.google/flow) e entre em um projeto.
2. Na caixa de prompt, selecione o modo **Imagem** e o modelo **Nano Banana 3**.
3. Escolha a proporção **1:1**.
4. Anexe as imagens **de 1 a 5, na ordem dos números**. O prompt cita cada uma pelo número.
5. Cole o texto do `prompt.txt` inteiro e gere.
6. Compare o resultado com o `1_mapa_regioes`. Escolha uma variação em que **os pedaços estão no mesmo lugar e com o mesmo contorno**.
7. Baixe na maior resolução disponível, de preferência 2K.

A imagem certa parece um molde de costura pintado, com pedaços soltos sobre fundo preto. Se o Flow desenhar o objeto inteiro, gere de novo.

### 4. Devolva a imagem

Mande a imagem na mesma conversa, **sem recortar, girar ou editar**. O Claude confere o encaixe antes de aplicar. Se os pedaços saíram do lugar, ele recusa a imagem e pede outra variação.

### 5. Receba os arquivos finais

O zip final traz:

- o modelo em **FBX**, **GLB** e **.blend**;
- os mapas de cor (`albedo`), relevo (`normal` e `normal_directx`) e oclusão (`ao`), em 2K;
- uma imagem de prévia.

Se algo incomodar, diga em que parte do objeto está: "a emenda atrás do tronco", "a raiz da direita está clara demais". O Claude retoca sem precisar de outra imagem na maioria dos casos.

## Importar na engine

| Programa | Normal map |
|---|---|
| Unreal Engine | `normal_directx` |
| Blender, Unity, Godot | `normal` |

Importe o mapa de cor como **sRGB** e os outros como dados lineares (sem sRGB). A escala é a do arquivo original, então malhas geradas por IA podem precisar de ajuste de tamanho.

## Dicas para um resultado melhor

- **Mantenha o mesmo estilo:** em uma coleção, anexe no Flow a textura de um objeto pronto como imagem 6 e acrescente no fim do prompt: `Image 6: finished texture of a sibling object. Match only its colors, brush style and brush scale. Ignore its layout.`
- **Use uma referência limpa:** o objeto inteiro, com fundo simples e luz suave.
- **Guarde a pasta de trabalho:** a pintura só encaixa na UV para a qual foi feita. Se for voltar outro dia, peça ao Claude para salvar a pasta de trabalho em um lugar permanente.
- **Uma conversa por objeto** deixa tudo mais fácil de achar depois.

## Problemas comuns

| O que aconteceu | O que fazer |
|---|---|
| O Flow desenhou o objeto em vez dos pedaços | Confira se as 5 imagens estão na ordem e gere de novo |
| O Claude recusou a imagem | Gere outra variação. Não tente corrigir recortando ou esticando |
| As cores do mapa de regiões apareceram na pintura | Acrescente ao prompt: `The label colors of image 1 must not appear in the painting` |
| Há uma linha de cor na emenda | Diga onde está e peça o retoque |
| O relevo parece invertido na Unreal | Troque para o `normal_directx` |
| A textura veio com sombra ou brilho pintado | Gere de novo. A textura deve ter luz uniforme |

## Limites

- Objetos com muitas peças soltas, como um baú com tábuas e rebites, geram pedaços demais para uma imagem só. Nesse caso a skill pode usar outro método, em que você pinta vistas do objeto, com 2 ou 3 imagens. Esse método ainda foi pouco testado.
- Abrir portas, criar interiores e outras mudanças de forma são feitas caso a caso pelo Claude e podem pedir mais idas e voltas.
- O resultado da pintura depende do Flow e varia a cada geração. Os limites de uso são os da sua conta do Google.
- A skill entrega cor, normal e oclusão. Mapas de roughness e metallic não fazem parte do roteiro padrão.

## O que tem no repositório

- [`SKILL.md`](.claude/skills/objeto-retopo-bake-nanobanana/SKILL.md): as instruções que o Claude segue.
- [`references/`](.claude/skills/objeto-retopo-bake-nanobanana/references): o modelo de prompt e as lições aprendidas.
- [`scripts/`](.claude/skills/objeto-retopo-bake-nanobanana/scripts): os programas de retopologia, UV, bake, aplicação e exportação.
