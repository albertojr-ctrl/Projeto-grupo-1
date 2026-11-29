# Como executar o MIRAVEC

Este guia é para quem nunca usou R. Escolha o que você quer fazer:

| Quero... | Precisa instalar | Tempo | Vá para |
|---|---|---|---|
| **Só ver o app e o relatório** | Nada | 1 minuto | Parte 0 |
| **Rodar o pipeline** (gerar tudo a partir das planilhas) | R | 15 min na 1ª vez, 3 min depois | Partes 1 e 2 |
| **Abrir o dashboard no Power BI** | Power BI Desktop (só Windows) | 10 minutos | Parte 3 |
| Ler do banco Neon em vez das planilhas (Engenharia de Dados) | R e o `.env.local` do grupo | 5 minutos | Parte 4 |

> **Os dados da GEVACZ não são públicos.** O pacote completo (`miravec-completo.zip`) traz
> as planilhas e só circula dentro do grupo e com os professores. Não suba no GitHub nem
> compartilhe o link.

---

## Parte 0. Só ver (sem instalar nada)

O app está publicado em <https://pedraocoder.github.io/miravec/>. Abre no
navegador, em qualquer computador ou celular, sem instalar nada.

São seis telas, nas abas do topo: Painel, Mapa de cobertura, Distância e ovos,
Eficácia das EDLs, Cadastro de EDLs e Qualidade dos dados. O mapa precisa de
internet para carregar a biblioteca de gráficos; o resto dos dados já vai
embutido na página.

Quem tiver o repositório em mãos pode abrir os mesmos arquivos direto do disco,
sem servidor:

- **`docs/index.html`**: o app (é a cópia que está publicada).
- **`reports/relatorio-eda.html`**: o relatório de análise exploratória.

---

## Parte 1. Instale o R e monte a pasta (uma vez só)

**Instale o R 4.2 ou mais novo:**

- **Windows:** abra <https://cran.r-project.org/bin/windows/base/>, clique em "Download
  R-4.x.x for Windows", abra o arquivo baixado e clique em **Avançar** em todas as telas.
- **Mac:** abra <https://cran.r-project.org/bin/macosx/>, baixe o `.pkg` do seu processador
  (**arm64** para chip M1 a M4, **x86_64** para Intel) e siga o instalador.

O RStudio é opcional.

**Monte a pasta:** descompacte o `miravec-completo.zip` em qualquer lugar (por exemplo, a
Área de Trabalho). Confira se ficou assim:

```
miravec-main/
├── executar_windows.bat        ← parte 2 (dois cliques)
├── abrir_dashboard.bat         ← parte 3 (dois cliques)
├── miravec_app.html            ← parte 0
├── COMO-EXECUTAR.md            ← este guia
└── data/
    └── raw/
        ├── TOTAL DE EDL POR DS.xlsx
        ├── Georreferenciamento OVT 2026 ATUALIZAÇÃO.xlsx
        ├── PLANILHA GERAL OVT 2026 ... .xlsx
        ├── OVITRAMPAS 2024/            ← 8 planilhas .xls
        ├── OVITRAMPAS 2025/            ← 8 planilhas .xls
        ├── ESTAÇÕES DISSEMINADORAS shapefile/
        └── BASE Distritos sanitários shapefile/
```

Se o Windows criou uma pasta a mais por fora (`miravec-completo\miravec-main\...`), tudo
bem: use a `miravec-main` de dentro.

> Recebeu dois zips separados (`miravec-main.zip`, só o código, e `dados-brutos-miravec.zip`)?
> Descompacte os dois e copie a pasta `data` que está dentro do zip de dados para dentro da
> `miravec-main`, juntando com a que já existe.

---

## Parte 2. Rode o pipeline

### Windows: dois cliques

1. Na pasta `miravec-main`, dê dois cliques em **`executar_windows.bat`**.
2. Se aparecer "O Windows protegeu o computador", clique em **Mais informações** e depois em
   **Executar assim mesmo**.
3. Uma janela preta mostra o progresso. Na primeira vez ela instala os pacotes do R (alguns
   minutos); depois o pipeline leva cerca de 3 minutos.
4. No fim, o app abre sozinho no navegador.

### Mac, Linux ou terminal do Windows

Abra o terminal **dentro da pasta `miravec-main`** e rode:

```bash
Rscript instalar_pacotes.R
Rscript executar_pipeline.R
```

O app fica em `data/processed/miravec_app.html`. No Windows, se aparecer
`'Rscript' não é reconhecido`, use o caminho completo, trocando a versão pela sua:
`"C:\Program Files\R\R-4.4.1\bin\Rscript.exe" executar_pipeline.R`.

### RStudio

1. **File > Open File** e abra `executar_pipeline.R` da pasta `miravec-main`.
2. **Session > Set Working Directory > To Source File Location** (obrigatório).
3. No **Console**, rode uma linha de cada vez:

   ```r
   source("instalar_pacotes.R")
   source("executar_pipeline.R")
   ```

---

## Parte 3. Abra o dashboard no Power BI

1. Instale o **Power BI Desktop** pela Microsoft Store (gratuito, só Windows).
2. Na primeira vez, abra o Power BI e vá em **Arquivo > Opções e configurações > Opções >
   Recursos de visualização prévia**. Se existirem, ligue **"Salvar como projeto do Power BI
   (.pbip)"** e **"Armazenar relatórios usando o formato PBIR"**, e reinicie o Power BI. Nas
   versões mais novas essas opções já vêm ligadas e não aparecem na lista.
3. Feche o Power BI e dê dois cliques em **`abrir_dashboard.bat`**. Ele escreve no projeto o
   caminho da pasta de dados deste computador e abre o `bi\MIRAVEC.pbip`.
4. Se o Power BI mostrar um aviso amarelo de "alterações pendentes", clique em **Aplicar
   alterações**. O dashboard tem 10 páginas, nas abas de baixo.

O pacote completo já traz as tabelas do dashboard, então dá para abrir sem rodar o pipeline.
Se rodar o pipeline, as tabelas são regeneradas e o dashboard pega os números novos em
**Página Inicial > Atualizar**.

Mais detalhes, o que conferir em cada página e o que fazer se um visual vier com erro:
`bi/GUIA-POWERBI.md`.

---

## Parte 4. Ler do banco Neon (opcional)

Sem configurar nada, o pipeline lê as planilhas de `data/raw`. Para ler as leituras de
ovitrampa e as coordenadas do banco Neon, onde o ETL-GEVACZ grava os dados (o que o
professor de Engenharia de Dados pede):

1. Ponha na pasta `miravec-main` o arquivo `.env.local` do grupo (criado pelo `neon deploy`).
   **Nunca mande esse arquivo para fora do grupo nem para o git: ele tem a senha do banco.**
2. Confira a ligação: `Rscript testar_neon.R`. O fim deve ser `Tudo pronto.` Se aparecer
   `[falta] tabela monitoramento`, o banco está vazio e alguém precisa rodar o ETL-GEVACZ
   (veja `integracao/etl-gevacz/README.md`).
3. Rode `Rscript executar_pipeline.R --fonte neon`. O topo do app passa a dizer "lido do Neon".

---

## Confira o resultado do pipeline

Na tela do terminal ou do console, o fim deve ser parecido com isto:

```
Verificacoes
  toda leitura tem identificador de armadilha        passou
  ...
  uma leitura por armadilha, ano e ciclo              passou
  identificador de EDL unico                          passou
...
conclusao: inconclusivo: o intervalo inclui zero; o efeito NAO cresce perto da EDL
app MIRAVEC pronto: data/processed/miravec_app.html
...
Banco: data/processed/miravec.sqlite
concluido em 160 s
log desta execucao: logs/pipeline_20261120_111902.log
```

- Todas as 11 verificações devem dizer **passou**. Se alguma disser
  **FALHOU**, não use o resultado: leia a seção "Se der erro".
- A linha "inconclusivo" sobre a eficácia é o resultado esperado com os
  dados de hoje, não um erro.

O app abre com cinco abas: **Painel**, **Mapa de cobertura**, **Eficácia
das EDLs**, **Cadastro de EDLs** e **Qualidade dos dados**.

A pasta `data/processed` também recebe as tabelas em `.csv`. As mais úteis
para a GEVACZ:

| Arquivo | O que é |
|---|---|
| `pendencias_edl.csv` | Locais de EDL sem coordenada ou sem data de instalação |
| `mapa/prioridade_bairros.csv` | Bairros ordenados por onde instalar primeiro |
| `pontos_edl.csv` | O cadastro unificado de EDLs |
| `auditoria/datas_coleta.csv` | Cada data de coleta que o pipeline corrigiu ou descartou, com o valor original |
| `miravec.sqlite` | Todas as tabelas num banco só. Abre no [DB Browser for SQLite](https://sqlitebrowser.org), gratuito |

Os `.csv` abrem no Excel. Cada execução também grava um registro em
`logs/`, com tudo o que apareceu na tela.

---

## Rodar de novo sem mudar nada

Pelo terminal ou pelo `executar_windows.bat`, se nenhuma planilha e nenhum
arquivo de código mudou desde a última execução, o pipeline mostra:

```
Nem os dados (planilhas e Neon) nem o codigo mudaram desde a ultima execucao.
O app em data/processed/miravec_app.html continua valido.
```

e para. Não é erro: o app que já existe continua certo. Ele confere isso
pela impressão digital (SHA-256) de cada arquivo e, lendo do Neon, das
tabelas que vieram do banco.
Para gerar tudo de novo mesmo assim:

```bash
Rscript executar_pipeline.R --forcar
```

No RStudio o pipeline sempre roda inteiro.

---

## Testes

Os testes conferem as regras de limpeza uma a uma: os formatos de
coordenada, as datas, a correção do ano, o IDO e o efeito da eficácia. No
terminal, dentro de `miravec-main`:

```bash
Rscript tests/rodar_testes.R
```

O fim deve ser `46 verificacoes em 19 testes, todas passaram.`

Para conferir que o Neon tem o mesmo conteúdo das planilhas de origem:

```bash
Rscript tests/comparar_neon_planilhas.R
```

---

## Quando chegarem planilhas novas da GEVACZ

1. Troque os arquivos em `data/raw/` pelos novos. O nome não precisa
   ser idêntico, mas precisa conter as mesmas palavras (por exemplo,
   "TOTAL DE EDL POR DS").
2. Rode a parte 2 de novo.

Todas as telas se atualizam sozinhas. Nenhum número do app é digitado à
mão.

---

## Relatório, notebook e dashboard de BI

Depois da parte 2, as outras camadas do projeto:

| O quê | Como gerar | Resultado |
|---|---|---|
| Relatório de análise (Quarto) | Instale o Quarto (<https://quarto.org/docs/get-started/>) e rode `quarto render reports/relatorio-eda.qmd` | `reports/relatorio-eda.html`, que abre no navegador |
| Notebook em Python | `pip install -r requirements.txt` e depois `jupyter nbconvert --to notebook --execute --inplace notebooks/serie_ovitrampas.ipynb` | O notebook com os gráficos; as figuras em `reports/figuras_python/` |
| Dashboard de BI | Parte 3 deste guia | O dashboard de 10 páginas; para entregar, salve como `bi/MIRAVEC.pbix` e exporte o PDF |
| Projeto do Power BI de novo | `python bi/gerar_pbip.py` (depois de mudar `bi/medidas.dax` ou as páginas) | `bi/MIRAVEC.pbip`, `bi/MIRAVEC.SemanticModel/`, `bi/MIRAVEC.Report/` |
| Conta manual do IPO e do IDO | `python tests/conferencia_manual_indices.py` | `data/processed/conferencia_manual_indices.csv` |

O relatório e o notebook já vêm prontos no zip; só precisa gerar de novo se as
planilhas mudarem.

---

## Conferência com Python (opcional)

O projeto tem uma segunda versão da lógica, escrita em Python, para
conferir se o R está certo. Precisa do Python 3 instalado. No terminal,
dentro de `miravec-main`:

```bash
pip install -r requirements.txt
python referencia/python/constroi_base.py
python referencia/python/analise_cobertura.py
python referencia/python/analise_eficacia.py
Rscript tests/comparar_py_r.R
```

A última linha deve dizer `As duas implementacoes concordam.` Depois rode
`Rscript executar_pipeline.R --forcar` e a aba **Qualidade dos dados**
passa a mostrar a conferência e os testes com a data de hoje.

---

## Se der erro

| Mensagem | O que fazer |
|---|---|
| `O R nao foi encontrado neste computador` | Faça a parte 1. Se já instalou, reinicie o computador e tente de novo. |
| `As planilhas da GEVACZ nao estao em data\raw\` | Veja a parte 1: os `.xlsx` precisam estar direto em `miravec-main/data/raw`, não numa subpasta. |
| `Nenhum arquivo em data/raw casa com o padrao: ...` | Falta uma planilha, ou ela foi renomeada. A mensagem diz qual. A lista completa está em `data/raw/README.md`. |
| `Este projeto precisa do R 4.2 ou mais novo` | Instale a versão nova do R (parte 1). Pode desinstalar a antiga antes. |
| `Nao foi possivel instalar: sf` | No Windows e no Mac, confira a internet e tente de novo. No Linux, instale antes as bibliotecas do sistema: `sudo apt install libgdal-dev libgeos-dev libproj-dev libudunits2-dev`. |
| `cannot open file 'R/utils.R'` (no RStudio) | Faltou o passo **Set Working Directory** do RStudio (parte 2). |
| `Pasta de shapefiles de EDL nao encontrada` | É um aviso. O pipeline termina, mas cerca de 155 locais de EDL ficam sem coordenada. Confira se a pasta `ESTAÇÕES DISSEMINADORAS shapefile` está em `data/raw`. |
| Uma verificação diz **FALHOU** | A planilha nova tem um problema que o pipeline não sabe tratar. Não use o app gerado e mostre a mensagem para quem cuida do código. |
| O mapa aparece em branco | Falta internet para carregar a biblioteca do mapa. As outras abas funcionam. |
| A aba Qualidade diz "rode tests/comparar_py_r.R" | É normal enquanto a conferência com Python não foi feita. Veja a seção anterior. |
| `Nem os dados (planilhas e Neon) nem o codigo mudaram` | Não é erro. Veja "Rodar de novo sem mudar nada". |
| `AVISO: Neon indisponivel (...)` | O pipeline não conseguiu ler o banco e usou as planilhas. Rode `Rscript testar_neon.R` para ver o motivo. Sem internet, é o esperado. |
| `DATABASE_URL nao encontrada` | Falta o `.env.local` na pasta `miravec-main` (parte 4). |
| `Nao foi possivel conectar ao Neon` | Confira a internet. No Free plan do Neon, o banco pode ter passado da cota do mês (erro 53000). |
| `Nenhuma planilha de anos anteriores em data/raw/OVITRAMPAS <ano>/` | É um aviso. O pipeline roda só com 2026. Confira se as pastas `OVITRAMPAS 2024` e `OVITRAMPAS 2025` estão em `data/raw`. |
| `Nao achei as tabelas do dashboard` (abrir_dashboard.bat) | Falta a pasta `data/processed/bi`. Rode a parte 2 antes. |
| O Windows pergunta com que programa abrir o `.pbip` | O Power BI Desktop não está instalado, ou é uma versão antiga. Instale ou atualize pela Microsoft Store. |
| O Power BI diz que não acha um arquivo `.csv` | Rode o `abrir_dashboard.bat` de novo: ele corrige o caminho. Se mudou a pasta de lugar, é isso. |

Se nada disso resolver, mande um print da tela inteira para o grupo.
