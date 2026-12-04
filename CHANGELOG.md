# Changelog

## 1.0.0 (04/12/2026)

Primeira versão que funciona.

### Novo

- Mundo de cordilheiras para Minecraft 1.21.1 (NeoForge): continentes grandes, mares fundos, ilhas e cadeias de
  ilhas, serras compridas com trechos altos e passos, maciços separados por vales.
- Relevo esculpido: ravinas que se ramificam descendo as encostas, cristas e esporões, picos serrilhados e arestas no
  alto, vales em U onde o clima teve geleira e em V no resto, rios que cavam vale até o mar, cânions com paredes em
  degraus no clima seco, platôs e mesetas em degraus.
- Superfície pela altitude e pela inclinação: linha de neve por bioma (que não gruda em parede), rocha com faixas nas
  paredes, cascalho no pé das encostas, grama só no plano. A neve que cai (camada de neve, água congelada) começa na
  mesma linha.
- 17 biomas novos com nome em português e em inglês, cores próprias, só blocos e árvores vanilla. Embaixo e no plano
  continuam os biomas vanilla.
- Estruturas vanilla, do YUNG's e do Repurposed Structures entram pelos biomas novos (herdam as tags do bioma vanilla
  parecido). Cavernas vanilla continuam, mas somem perto dos cumes para não furar os picos.
- Mundo mais alto: 384, 512, 640 (padrão) ou 768 blocos de altura, escolhido na config. As montanhas se ajustam.
- Config (`orogeny-common.toml`): substituir o tipo de mundo Padrão ou aparecer como tipo separado, altura do mundo,
  tamanho das montanhas, quantidade de cordilheiras.
- Mundo que já existe nunca muda de gerador: cada altura tem tipo de dimensão e configuração próprios.
