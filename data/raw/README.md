# dados/brutos

As planilhas da GEVACZ **não são versionadas**. Coloque-as aqui antes de
executar o pipeline.

## Arquivos esperados

| Arquivo | Padrão de busca | Conteúdo |
|---|---|---|
| Planilha geral de ovitrampas 2026 | `PLANILHA.*GERAL.*OVT.*\.xlsx` | 31.455 leituras, 12 ciclos |
| Georreferenciamento OVT 2026 | `GEORREFERENCIAMENTO.*OVT.*\.xlsx` | 2.871 armadilhas, 8 abas |
| Total de EDL por DS | `TOTAL.*EDL.*POR.*DS.*\.xlsx` | 379 locais ativos, 1.430 EDLs |

As leituras de 2024 e 2025 ficam em uma pasta por ano, com o nome exato
`OVITRAMPAS <ano>`. Dentro dela, uma planilha por distrito,
`Planilha OVT DS-I.xls` a `Planilha OVT DS-VIII.xls`:

| Pasta | Conteúdo |
|---|---|
| `OVITRAMPAS 2024/` | 60.344 leituras, 24 ciclos |
| `OVITRAMPAS 2025/` | 60.714 leituras, 24 ciclos |

Sem essas pastas o pipeline roda só com 2026 e avisa. O arquivo
`CONSOLIDADOS DISTRITOS.xlsx`, se vier junto, é ignorado: ele resume as
mesmas planilhas.

E duas pastas de shapefile, com o nome exato abaixo:

| Pasta | Conteúdo | Para quê |
|---|---|---|
| `ESTAÇÕES DISSEMINADORAS shapefile/` | um shapefile de estações por distrito | completar a coordenada da EDL que falta no cadastro |
| `BASE Distritos sanitários shapefile/` | `DSI.shp` a `DSVIII.shp`, polígonos dos bairros | fundo do mapa e limite do município |

Sem a primeira, o pipeline roda e avisa, mas 155 locais de EDL ficam sem
coordenada. Sem a segunda, o mapa não é gerado.

O pipeline localiza cada arquivo pelo padrão, não pelo nome exato: os
nomes originais têm acentos e espaçamento irregular, e mudam entre
versões. Não é preciso renomear nada.

## Se houver cópias duplicadas

O acervo entregue pela GEVACZ contém cópias do mesmo arquivo com tamanhos
diferentes. Quando mais de um arquivo casa com o padrão, o pipeline usa o
primeiro e emite aviso. Deixe aqui apenas a versão vigente.

## Fontes externas (`externas/`)

`PYTHONPATH=src python -m pipeline.extracao.externas` cria a pasta `externas/` com as respostas brutas do
InfoDengue, do Open-Meteo, do IBGE e do INMET, e um `manifesto.csv` com a URL, a data e o
SHA-256 de cada uma. O pipeline lê daqui (ou do Neon, com `--fonte neon`), nunca da API.
O CSV anual da estação A301 baixado do portal do INMET pode ser posto em `externas/inmet/`.
