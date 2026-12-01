# Correção no ETL-GEVACZ: guardar o texto da coordenada

O ETL-GEVACZ converte `latitude` e `longitude` do cadastro para número com
um *cast* para `double`. As planilhas da GEVACZ têm coordenadas em sete
formatos (`8. 0194858`, `-8067246`, `8º4'52.59"S`...); os que não são um
decimal simples viram nulo. No cadastro de 2026 isso apaga a coordenada de
**256 armadilhas**.

A correção guarda o valor original em duas colunas novas,
`latitude_texto` e `longitude_texto`, antes da conversão. As colunas
`latitude` e `longitude` continuam como estão: nada que já usa o Neon muda.
O pipeline MIRAVEC detecta as colunas novas e converte o texto com o seu
conversor de coordenadas (`ler_coordenada()` em `pipeline/util.py`).

## Como aplicar

1. No repositório do ETL-GEVACZ, troque `src/transform.py` por
   `transform.py` desta pasta. A diferença é de seis linhas, no bloco
   `if tabela == "cadastro":` (veja `transform_coordenada_texto.patch`).
2. No Colab do ETL, confira que o Secret `DATABASE_URL` é a mesma URL do
   `.env.local` do MIRAVEC (o mesmo projeto Neon).
3. Rode o notebook inteiro. O ETL recria as tabelas `cadastro` e
   `monitoramento` no Neon.
4. Na pasta do MIRAVEC: `python -m pipeline.extracao.neon testar`. Deve aparecer
   `cadastro com latitude_texto e longitude_texto (coordenadas completas)`.

## Conferência

`python tests/comparar_neon_planilhas.py` compara o que veio do Neon com as
planilhas de origem. Com a correção aplicada: 152.512 de 152.513 leituras
iguais e 2.658 de 2.658 coordenadas iguais.

A leitura que difere é a da armadilha JOR8049, ciclo 1 de 2024: a planilha
diz 30 ovos e o CSV que alimenta o ETL traz `1900-01-30`, porque o 30 foi
lido como data. Vale corrigir na geração do `monitoramento.csv`.

## Outros defeitos do ETL achados na conferência (21/11/2026)

Nenhum deles exige mudar o ETL para o MIRAVEC funcionar: a extração em `pipeline/extracao/neon.py`
compensa o primeiro, e os outros dois são uma leitura cada. Vale corrigir no ETL quando der.

| Defeito | Leituras | Como o MIRAVEC lida |
|---|---|---|
| `bairro` e `bairro_area` vazios nas abas SÃO JOSÉ, V. BRASILIT, IBURA 2 e IBURA 3 das planilhas de 2024 e 2025 | 5.986 | Usa o nome da aba, a mesma regra do leitor das planilhas (`DECISOES-DE-LIMPEZA.md`, item 33) |
| Contagem de JOR8049, ciclo 1 de 2024, gravada vazia | 1 | Fica sem contagem quando a fonte é o Neon |
| Data de digitação de CAM3013, ciclo 9 de 2026, gravada vazia | 1 | Fica sem data de digitação quando a fonte é o Neon |

O cadastro de EDL e os shapefiles não passam pelo ETL: vão para o Neon por
`python -m pipeline.extracao.neon carregar`.
