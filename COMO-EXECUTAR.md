# Como executar o MIRAVEC

Este guia é para quem nunca rodou um projeto em Python. Escolha o que você quer fazer:

| Quero... | Precisa instalar | Tempo | Vá para |
|---|---|---|---|
| **Entrar no app com login** (gestor, gerente de distrito, agente de campo): o produto | Python 3.10+ | 5 minutos | Partes 1 e 4 |
| Ver a página web e o relatório | Nada | 1 minuto | Parte 0 |
| Gerar tudo de novo a partir dos dados | Python 3.10+ | 5 min na 1ª vez, menos de 1 min depois | Partes 1 e 2 |
| Ler do banco Neon em vez das planilhas (Engenharia de Dados) | Python e o `.env.local` do grupo | 5 minutos | Parte 3 |

Tudo é em Python, menos o relatório Quarto, que é em R e já vem pronto no zip.

> **Os dados da GEVACZ não são públicos.** O pacote completo (`miravec-completo.zip`) traz
> as planilhas e só circula dentro do grupo e com os professores. Não suba no GitHub nem
> compartilhe o link.

---

## Parte 0. Ver a página web e o relatório (sem instalar nada)

1. Descompacte o `miravec-completo.zip` (botão direito > **Extrair tudo**).
2. Abra a pasta `miravec-main` e dê dois cliques em:
   - **`miravec_app.html`**: a página com o mapa de cobertura, a eficácia, o cadastro de EDLs e
     a qualidade dos dados. O mapa precisa de internet.
   - **`reports/relatorio-eda.html`**: o relatório de análise.

---

## Parte 1. Instale o Python e monte a pasta (uma vez só)

**Instale o Python 3.10 ou mais novo:** abra <https://www.python.org/downloads/>, baixe e
instale. **No Windows, marque "Add python.exe to PATH" na primeira tela do instalador.**

**Monte a pasta:** descompacte o `miravec-completo.zip` em qualquer lugar. Confira:

```
miravec-main/
├── executar_windows.bat        ← parte 2 (dois cliques)
├── abrir_app.bat               ← parte 4 (dois cliques): o app com login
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

Se o Windows criou uma pasta a mais por fora (`miravec-completo\miravec-main\...`), use a
`miravec-main` de dentro.

---

## Parte 2. Rode o pipeline

"Rodar o pipeline" é pegar os dados da GEVACZ, limpar, calcular os índices, cruzar com casos,
chuva e população, e gravar o banco que o app lê.

1. Na pasta `miravec-main`, dê dois cliques em **`executar_windows.bat`**.
2. Se aparecer "O Windows protegeu o computador", clique em **Mais informações** e depois em
   **Executar assim mesmo**.
3. Ele faz três passos: instala o que falta (só demora na primeira vez), baixa casos de dengue,
   chuva e população (precisa de internet; se falhar, segue sem eles) e roda o pipeline.
4. No fim, a página web abre no navegador, e o app (parte 4) já lê os números novos.

**Mac, Linux ou terminal**, dentro de `miravec-main`:

```bash
pip install -r requirements.txt
python -m pipeline.extracao.externas      # casos, chuva e população (precisa de internet)
python -m pipeline
```

### Confira o resultado

O fim da tela deve ser parecido com isto:

```
Verificações
         toda leitura tem identificador de armadilha    passou
         ...
                          identificador de EDL unico    passou
...
[13:20:39] conclusão: inconclusivo: o intervalo inclui zero; o efeito NÃO cresce perto da EDL
...
concluído em 11.2 s
log desta execução: logs/pipeline_20261128_132024.log
```

- As 11 verificações devem dizer **passou**. Se alguma disser **FALHOU**, não use o resultado:
  veja "Se der erro".
- "inconclusivo" sobre a eficácia é o resultado esperado com os dados de hoje, não um erro.

### Rodar de novo sem mudar nada

Se nenhum dado e nenhum arquivo de código mudou desde a última execução, o pipeline diz
"Nem os dados nem o código mudaram..." e para. Não é erro. Para gerar tudo mesmo assim:
`python -m pipeline --forcar`.

### Quando chegarem planilhas novas da GEVACZ

Troque os arquivos em `data/raw/` (o nome precisa conter as mesmas palavras, por exemplo
"TOTAL DE EDL POR DS") e rode a parte 2 de novo. Nenhum número é digitado à mão.

---

## Parte 3. Ler tudo do banco Neon (Engenharia de Dados)

Sem `.env.local`, o pipeline lê as planilhas de `data/raw`. Com ele, lê **tudo** do banco Neon:
as leituras e as armadilhas que o ETL-GEVACZ grava, o cadastro de EDL e os shapefiles que este
projeto grava (passo 3) e as respostas das APIs externas (passo 4).

1. Ponha na pasta `miravec-main` o arquivo `.env.local` do grupo (criado pelo `neon deploy`).
   **Nunca mande esse arquivo para fora do grupo nem para o git: ele tem a senha do banco.**
2. Confira a ligação: `python -m pipeline.extracao.neon testar`. Ele lista as tabelas e
   quantas linhas cada uma tem.
   - `monitoramento` ou `cadastro` não existe: alguém precisa rodar o ETL-GEVACZ
     (`integracao/etl-gevacz/README.md`).
   - `miravec_planilha_edl` não existe: falta o passo 3.
3. **Uma vez só** (e de novo quando a GEVACZ mandar um cadastro de EDL ou shapefile novo), com
   as planilhas em `data/raw`: `python -m pipeline.extracao.neon carregar`. Grava no Neon o
   cadastro de EDL célula a célula e os shapefiles, sem limpeza, e confere a ida e a volta.
4. `python -m pipeline.extracao.externas --neon`: baixa as fontes externas e grava as
   respostas também no Neon (`executar_windows.bat` já faz isso quando há `.env.local`).
5. `python -m pipeline` (ou `--fonte neon`). O log diz `1 extração: Neon, ...`. A partir daqui
   a pasta `data/raw` nem precisa existir.

Se o banco falhar, o pipeline **para** e diz por quê; ele nunca troca para as planilhas
sozinho. Para rodar sem o banco de propósito: `python -m pipeline --fonte planilhas`.

Para conferir que o Neon tem o mesmo conteúdo das planilhas de origem:
`python tests/comparar_neon_planilhas.py`.

---

## Parte 4. App com login e perfis de usuário

O app (`app/miravec_app.py`) é o produto: cada pessoa entra com o seu e-mail e senha e vê só
o seu perfil, no seu recorte. Por dentro: `docs/app.md`.

| Perfil | Vê | Páginas |
|---|---|---|
| Gestor da GEVACZ | O Recife inteiro | Visão geral, Mapa, Onde instalar, Contexto, Conferir na origem, **Usuários** |
| Gerente de distrito | Só o seu DS | Visão geral, Mapa, Onde instalar, Contexto, Conferir na origem |
| Agente de campo | Só os seus bairros | Minha área, Mapa, Conferir na origem |

**Windows:** rode a parte 2 antes e dê dois cliques em **`abrir_app.bat`**. Na primeira vez
ele cria três contas de demonstração e mostra a senha provisória:

| Perfil | E-mail |
|---|---|
| Gestor | `gestor@miravec.demo` |
| Gerente do DS VI | `gerente.ds6@miravec.demo` |
| Agente de Boa Viagem | `agente.boaviagem@miravec.demo` |

Cada conta troca a senha no primeiro acesso. **Mac, Linux ou terminal:**

```bash
python app/criar_usuarios.py --demo                     # ou: --gestor email@x.gov.br "Nome"
streamlit run app/miravec_app.py
```

**Onde ficam os usuários:** com o `.env.local`, no **Neon** (valem em qualquer computador);
sem ele, em `data/app/miravec_app.sqlite` (bom para demonstrar sem internet). Esse arquivo tem
os hashes das senhas e nunca vai para o git nem para o zip.

**Segurança:** senha só como hash bcrypt; 5 senhas erradas bloqueiam o e-mail por 15 minutos;
a mesma mensagem para e-mail inexistente e senha errada; sessão encerrada depois de 30 minutos
sem uso; o recorte é aplicado no servidor. Recarregar a página pede o login de novo.

A página **Contexto** fica vazia até as fontes externas serem baixadas (parte 2, passo 3). O
fundo de ruas do **Mapa** precisa de internet; sem ele, o contorno dos bairros aparece igual.

---

## Testes, relatório e notebook

| O quê | Comando | Resultado |
|---|---|---|
| Testes (regras, leitores das APIs, app) | `python -m pytest -q` | `57 passed, 1 skipped` (o pulado precisa de um Postgres de teste) |
| Conta manual do IPO e do IDO | `python tests/conferencia_manual_indices.py` | `5 de 5 recortes iguais` |
| Relatório (Quarto, em R) | Instale o R e o Quarto (<https://quarto.org/docs/get-started/>); `quarto render reports/relatorio-eda.qmd` | `reports/relatorio-eda.html` |
| Notebook | `jupyter nbconvert --to notebook --execute --inplace notebooks/serie_ovitrampas.ipynb` | gráficos em `reports/figuras_python/` |

O relatório usa os pacotes de R dplyr, tidyr, ggplot2, readr, scales, patchwork e sf
(`install.packages(c("dplyr","tidyr","ggplot2","readr","scales","patchwork","sf","knitr","rmarkdown"))`).
Ele já vem pronto no zip; só precisa gerar de novo se os dados mudarem.

As tabelas mais úteis para a GEVACZ, em `data/processed/` (abrem no Excel):

| Arquivo | O que é |
|---|---|
| `mapa/prioridade_bairros.csv` | Bairros ordenados por onde instalar primeiro |
| `pendencias_leituras.csv` | Leituras para conferir na planilha de origem, com o motivo |
| `pendencias_edl.csv` | Locais de EDL sem coordenada ou sem data de instalação |
| `pontos_edl.csv` | O cadastro unificado de EDLs |
| `auditoria/` | Cada valor que o pipeline corrigiu ou descartou, com o original |
| `miravec.sqlite` | Todas as tabelas num banco só ([DB Browser for SQLite](https://sqlitebrowser.org)) |

---

## Se der erro

| Mensagem | O que fazer |
|---|---|
| `O Python nao foi encontrado` | Faça a parte 1, marcando "Add python.exe to PATH". Reinicie o computador e tente de novo. |
| `As planilhas da GEVACZ nao estao em data\raw\` | Os `.xlsx` precisam estar direto em `miravec-main/data/raw`, não numa subpasta. |
| `Nenhum arquivo em data/raw casa com '...'` | Falta uma planilha, ou ela foi renomeada. A lista está em `data/raw/README.md`. |
| `No module named ...` | Rode `pip install -r requirements.txt` na pasta `miravec-main`. |
| `AVISO infodengue: não baixou ...` | Sem internet ou a API fora do ar. O pipeline roda sem essa fonte; tente de novo mais tarde. |
| `AVISO inmet: ... 401` ou `403` | A API do INMET pediu token. Peça um ao INMET e defina `INMET_TOKEN`, ou baixe o CSV anual da estação A301 no portal do INMET e ponha em `data/raw/externas/inmet/`. |
| Uma verificação diz **FALHOU** | A planilha nova tem um problema que o pipeline não sabe tratar. Não use o resultado e mostre a mensagem para quem cuida do código. |
| `Nem os dados nem o código mudaram` | Não é erro. Veja "Rodar de novo sem mudar nada". |
| `Não foi possível ler do Neon: ...` | O banco falhou. `python -m pipeline.extracao.neon testar` mostra o motivo. Sem internet: `--fonte planilhas`. |
| `O Neon tem as leituras do ETL, mas não o cadastro de EDL` | Rode uma vez `python -m pipeline.extracao.neon carregar` (parte 3, passo 3). |
| `DATABASE_URL não encontrada` | Falta o `.env.local` na pasta `miravec-main` (parte 3). |
| `Não foi possível conectar ao Neon` | Confira a internet. No plano gratuito do Neon, o banco pode ter passado da cota do mês (erro 53000). |
| A página Contexto do app está vazia | Faltam as fontes externas: `python -m pipeline.extracao.externas` e depois `python -m pipeline --forcar`. |

Se nada disso resolver, mande um print da tela inteira para o grupo.
