# Orogeny

Mod de geração de terreno para Minecraft 1.21.1 (NeoForge). Troca o mundo normal por um mundo de cordilheiras:
continentes grandes, mares fundos, ilhas, serras que se veem de longe (feito pensando no Distant Horizons) e um mundo
mais alto que o vanilla. A ideia é substituir a dupla Terralith + Tectonic num modpack.

Quase tudo é dado (density functions, biomas, regras de superfície em JSON gerados por script Python); o Java é
pouco e serve só para o que o formato de dados do jogo não tem: o filtro de erosão, a condição de inclinação da
superfície, as faixas de rocha e duas peças de cache. Isso deixa a versão Fabric (1.21.11) para depois sem reescrever
o mundo.

## O que tem no mundo

- **Montanhas de verdade.** Cordilheiras longas com trechos altos e passos mais baixos, maciços separados por vales,
  cristas e esporões que descem em leque, ravinas que se ramificam encosta abaixo, picos serrilhados no alto. Onde o
  clima "teve geleira" os vales são em U (fundo chato, paredão dos lados, com saliências de rocha); no resto, em V.
- **Rios** que descem das montanhas cavando vale até o mar. Em clima seco e quente, viram cânion com paredes em
  degraus. Ainda em clima seco, fora das serras: platôs e mesetas em degraus.
- **Superfície que segue o relevo.** Neve acima de uma linha de neve que varia por bioma (e não gruda em parede
  íngreme), rocha nua com faixas (andesito, tufo, calcita, granito, conforme o bioma) nas paredes, cascalho e pedra
  solta no pé das encostas, grama só onde é plano, cascalho e argila no fundo de lago e rio.
- **17 biomas novos**, escolhidos pela altitude, pela forma do terreno (crista, encosta, vale) e pelo clima:
  Geleira de Cume, Picos Serrilhados, Tundra Alpina, Prado Alpino, Encostas de Cascalho, Estepe de Altitude, Floresta
  Subalpina, Floresta Montana, Floresta Nebular, Charneca de Altitude, Matagal de Altitude, Vale Glacial, Vale Alto,
  Contrafortes, Cânion, Costa de Fiorde, Ilha Vulcânica. Embaixo e no plano continuam os biomas vanilla (com os
  nomes e cores de sempre), então outros mods que procuram bioma vanilla seguem achando.
- Só blocos e árvores vanilla. Cavernas vanilla (queijo, espaguete, noodle, aquíferos, veios de minério, deep dark,
  cavernas exuberantes e de espeleotemas) ficam como são.
- Estruturas vanilla, do YUNG's e do Repurposed Structures entram pelas tags de bioma: cada bioma novo herda as
  tags do bioma vanilla parecido com ele (a Floresta Montana pega o que a floresta pega, por exemplo).

## Como usar

Coloque o jar na pasta `mods`. Por padrão a Orogeny **vira o tipo de mundo "Padrão"**: criar mundo novo já sai
Orogeny. Mundo que já existe continua com o gerador com que foi criado (a Orogeny tem tipo de dimensão e noise
settings próprios, com nome dela, então não encosta em mundo salvo).

### Configuração

Arquivo `config\orogeny-common.toml` (aparece depois da primeira vez que o jogo abre com o mod):

| Opção | Padrão | O que faz |
|---|---|---|
| `replaceOverworld` | `true` | `true`: o tipo "Padrão" vira Orogeny. `false`: o Padrão continua vanilla e a Orogeny aparece em "Tipo de mundo" na hora de criar. Precisa reiniciar o jogo. |
| `worldHeight` | `640` | Altura do mundo novo, contando de y = -64: 384 (igual ao vanilla, topo em 319), 512 (topo 447), 640 (topo 575) ou 768 (topo 703). As montanhas se ajustam à altura. Vale só para mundo criado depois. |
| `mountainScale` | `1.0` | Quanto as montanhas sobem acima do terreno em volta, de 0.5 a 1.5. |
| `rangeFrequency` | `1.0` | Quantas cordilheiras aparecem, de 0.5 (metade) a 2.0 (o dobro). |

Mudar `mountainScale` ou `rangeFrequency` num mundo que já existe deixa um degrau onde os chunks novos encostam nos
velhos. O melhor é decidir antes de criar o mundo.

## Desempenho

Medido com servidor sem janela, mesma seed, os três com C2ME, gerando 64 × 64 chunks completos (4096) depois de
aquecer. Mundo da Orogeny com 640 de altura; vanilla e Terralith + Tectonic com 384.

| Quadrado | Orogeny | Terralith + Tectonic | Vanilla |
|---|---|---|---|
| Origem do mundo (terreno misto) | 29,0 chunks/s | 29,7 (quase todo mar) | 44,0 |
| Serra mais alta de cada mundo | 15,9 (chão mediano em y 301, pico 500) | 15,8 (chão mediano em y 206, pico 308) | |

Na prática a Orogeny gera tão rápido quanto a dupla, com montanhas bem mais altas. Contra o vanilla puro é mais lenta,
como a dupla. Imagens lado a lado (altura, biomas, blocos, perfis, perspectiva) em `docs\eval`.

## Para quem mexe no mod

```powershell
python tools\gen_worldgen.py     # regera todos os JSON de worldgen a partir de tools\worldgen\*.py
.\gradlew.bat build              # jar em build\libs
python tools\eval.py prepare     # monta as três pastas de avaliação (mesma seed)
python tools\eval.py run orogeny # servidor sem janela gera e mede; depois vanilla e duo
python tools\eval.py render      # imagens lado a lado e números em docs\eval
```

A comparação precisa de uma instância do Minecraft (de qualquer launcher) com C2ME, Terralith, Tectonic e
Lithostitched instalados: o `eval.py` copia os jars de lá, só lendo. O caminho da pasta `minecraft` dela vai em
`tools\instance.local.txt` (fora do git) ou na variável `OROGENY_INSTANCE`.

Detalhes da arquitetura, das armadilhas e de como avaliar estão no `CLAUDE.md`.

## Licença

MIT. Nada foi copiado de ninguém; código e dados são escritos do zero.

- **Tectonic** (MIT): lido para entender a técnica (relevo por campo de altura, inclinação na superfície).
- **Terralith**: o jar diz "MIT", mas o `license.txt` dentro dele é a licença da Stardust Labs, que proíbe copiar o
  código e proíbe usar o código deles para configurar ou alimentar sistemas de IA. Por isso o conteúdo do Terralith
  **não foi lido**; ele só roda, sem modificação, no servidor de comparação (`tools\eval.py`), como qualquer jogador
  rodaria.
