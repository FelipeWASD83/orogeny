# CLAUDE.md: orogeny

Mod de geração de terreno para Minecraft 1.21.1 (NeoForge 21.1.252), criado em 04/12/2026 para substituir a dupla
Terralith + Tectonic num modpack: um mundo de cordilheiras, montanhas em escala de serra vistas de longe e com muito
detalhe de perto. Código e comentários em inglês; README, CHANGELOG e commits em português. O `README.md` explica o mod
para quem joga.

## Regras deste projeto

- **Não abrir o Minecraft** (nem `runClient`, nem launcher). Mundo se gera sem janela, pelos servidores de avaliação
  (`runEval*`). O EULA é aceito sozinho no ambiente de dev do NeoForge (nenhum `eula.txt` é escrito à mão); se algum dia
  um servidor pedir EULA, perguntar antes.
- **Instalar numa instância de verdade é com o dono dela**: mostrar o que mudaria (tirar Terralith e Tectonic, pôr o
  jar) e esperar. **Nunca mexer em mundo salvo.** A instância de comparação só é lida: o `tools\eval.py` copia de lá o
  C2ME, o Terralith, o Tectonic, o Lithostitched e as configs deles. O caminho dela fica em
  `tools\instance.local.txt` (fora do git) ou na variável `OROGENY_INSTANCE`.
- **Nada copiado** do Terralith nem do Tectonic. O Tectonic é MIT e foi lido para entender a técnica. O Terralith
  tem a licença da Stardust Labs (o `license.txt` dentro do jar, apesar do "MIT" no `mods.toml`), que proíbe copiar e
  proíbe usar o código deles com IA: **não ler o conteúdo do Terralith**, só a licença.
- Fabric 1.21.11 vem depois: manter o mundo em dados e o Java no mínimo.
- Repositório público: nada pessoal entra (caminho de máquina, nome de instância, hardware).

## Como funciona

Tudo de worldgen é **gerado** por `python tools\gen_worldgen.py` a partir de `tools\worldgen\`:

- `df.py`: construtores de density function e o `Pack`, que junta os arquivos. Todo `p.define` embrulha o conteúdo
  em `orogeny:shared` (ver armadilhas).
- `terrain.py`: o relevo. Campo de altura `H(x,z)` e densidade `(H - y)/12 + saliências`. Em ordem: base pelos
  continentes, cordilheiras (faixa × soerguimento × maciços em sino), morros, ilhas, teto suave, rios cavados no
  envelope, **filtro de erosão** (ravinas ramificadas descendo cada encosta, perfil em U onde é glacial), picos
  serrilhados, terraços em clima árido, teto final. Também os parâmetros de bioma (temperatura cai com a altitude,
  "weirdness" vira a forma do terreno: crista, encosta, vale).
- `biomes.py`: os 17 biomas (clima, cores, vegetação, rocha, neve, tags) e a tabela de parâmetros (623 entradas).
- `surface.py`: regras de superfície (neve, rocha com faixas `orogeny:strata`, cascalho no pé, solo no plano). A regra
  vanilla roda depois como reserva.
- `sim.py`: avalia as mesmas density functions em numpy, para mexer no relevo sem abrir servidor (`tools\preview.py`).
- `tools\vanilla_ref\`: biomas, tags, roteador e regra de superfície vanilla, extraídos do próprio jogo
  (`tools\extract_vanilla_ref.py`).

Java (`src/main/java/dev/orogeny`): `Erosion` (filtro de ravinas), `SlopeCondition` (inclinação para a superfície,
resolve H de uma amostra da densidade inicial, que é linear em y), `StrataRule` (faixas de rocha), `ColumnCache` e
`Shared` (desempenho), `ConfigValue`/`ConfigNoise` (lêem `orogeny-common.toml`), `OrogenyConfig`, e o `Orogeny` que
registra tudo e liga os pacotes `preset_<altura>` / `replace_<altura>` conforme a config. Um mixin só,
`NoiseBasedAquiferMixin`: pula a busca do aquífero vanilla no ar bem acima do chão (o porquê de dar sempre ar está no
comentário do mixin; conferido bloco a bloco contra a geração sem ele, `-PnoAquiferShortcut=true`).

Cada altura (384, 512, 640, 768) tem dimension type e noise settings próprios (`orogeny:overworld_<h>`), então mundo
salvo nunca muda de gerador.

## Armadilhas

- **Expansão exponencial da árvore de DFs.** O `mapAll` do jogo percorre o grafo como árvore; sem o nó
  `orogeny:shared` (memo por visitor) virou 1,4 milhão de nós e estourou memória. Não tirar o embrulho do `define`.
- `y_clamped_gradient` só aceita y em [-4064, 4062]: `Y_RANGE = 4000` no `df.py`.
- A ordem de features por passo tem que ser global entre todos os biomas: o `gen_worldgen.py` monta a ordem a partir
  dos vanilla e encaixa as nossas depois de âncoras. Feature vanilla nova numa lista vai para o fim.
- `SlopeCondition` depende de `initial_density = 0.390625 + (H - y)/12`. Mudou o K ou a fórmula, muda os dois.
- `SurfaceRules$SurfaceRule` é protegida: linha no `accesstransformer.cfg`.
- Regra de superfície que testa bioma bloco a bloco custa caro (o jogo resolve o bioma por bloco): nos paredões, testar
  primeiro profundidade e inclinação e o bioma por último. Foi 12% do tempo antes de inverter.
- O `ColumnCache` é uma tabela por thread compartilhada por todas as instâncias (chave instância + x + z). O jogo copia
  a árvore de funções a cada chunk; cache por instância viraria lixo por chunk.
- As cavernas vanilla somem acima de `SEA + 0.45 a 0.75 × pico`: sem isso o queijo e o espaguete furam os cumes.
- O peso das células do `Erosion` tem que zerar no raio que a janela 4×4 cobre (1,5 célula, por causa do jitter de meia
  célula). Gaussiana cortada ali deixava degrau de 1 a 2 blocos em toda borda de célula: retângulos de borda reta no
  relevo, a cada 220 blocos. Mexeu na janela ou no jitter, refazer o peso (e o `sim.py` junto).
- Lago de água (`minecraft:lake`) confere congelamento com `getBiome` em origem + 0..15, e o zoom de bioma olha um quart
  além: com a origem em qualquer ponto do chunk isso alcança dois chunks e derruba o passo de features ("Requested chunk
  unavailable"). O `tarn` tem `random_offset` de -8 antes do heightmap; lago novo de água, o mesmo.
- A temperatura dos biomas de montanha sai do `snow` deles (`biome_temperature` no `gen_worldgen.py`), para a camada de
  neve vanilla começar na mesma linha de neve da superfície (no mundo de 640).

## Desempenho (como medir)

`python tools\eval.py run orogeny --profile` grava um JFR em `runs\eval\orogeny\eval.jfr`; `jfr view hot-methods` ou
agregar as pilhas (`jfr print --events jdk.ExecutionSample`) por etapa (doFill, Aquifer, buildSurface, Erosion).

## Avaliação

```powershell
python tools\eval.py prepare --detail <cx> <cz>   # mesma seed (20261204) e mesmo quadrado para os três
python tools\eval.py run orogeny                  # e vanilla, duo; um de cada vez (mesma porta)
python tools\eval.py render                       # docs\eval: altura, biomas, blocos, perfis, perspectiva, números
```

Os três rodam com C2ME, para a comparação de tempo ser justa. `runs\` fica fora do git.

## Versão

`mod_version` no `gradle.properties` e o topo do `CHANGELOG.md` andam juntos.
