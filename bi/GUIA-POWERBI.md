# Dashboard de BI do MIRAVEC: como montar no Power BI

Este guia monta o dashboard do épico "Dashboard de BI" do backlog: **modelo estrela com tabela
calendário marcada, medidas DAX explícitas, `DIVIDE` em todas as razões, uma medida de
inteligência temporal, uma mensagem por página e notação IBCS**.

O pipeline em R já gera as tabelas do modelo, e **o projeto do Power BI já vem pronto** em
`bi/MIRAVEC.pbip` (seção 0). Os passos 2 a 4 ficam como rota manual, caso o projeto não abra.

> **Antes de começar:** confirme com o professor Victor que o Power BI é a ferramenta aceita
> (tarefa "Confirmar ferramenta de BI aceita" do backlog). As medidas usam DAX, que também
> roda no Excel (Power Pivot) e no Analysis Services.

---

## 0. Caminho rápido: abrir o projeto pronto (cerca de 10 minutos)

O projeto está no formato **PBIP** (projeto do Power BI em texto): o modelo em TMDL, em
`bi/MIRAVEC.SemanticModel/`, e o relatório em PBIR, em `bi/MIRAVEC.Report/`. Ele já traz as
8 tabelas, as 6 relações, a tabela calendário marcada, as 63 medidas e as 10 páginas com os
56 visuais. Tudo é gerado por `python bi/gerar_pbip.py` a partir de `bi/medidas.dax`.

1. Instale o **Power BI Desktop** (Windows, Microsoft Store, gratuito).
2. Em **Arquivo > Opções e configurações > Opções > Recursos de visualização prévia**, ligue
   **"Salvar como projeto do Power BI (.pbip)"** e **"Armazenar relatórios usando o formato
   PBIR"**. Feche e abra o Power BI de novo.
3. Rode o pipeline (`Rscript executar_pipeline.R`), para existir `data/processed/bi/`.
4. Abra `bi/MIRAVEC.pbip` (duplo clique). Se o Power BI avisar que não acha os arquivos, é o
   passo seguinte.
5. **Página Inicial > Transformar dados > Editar parâmetros > PastaDados**: cole o caminho
   completo da pasta `data\processed\bi` no seu computador (por exemplo
   `C:\Users\voce\miravec-main\data\processed\bi`, sem barra no fim). **OK > Aplicar
   alterações**. O Power BI carrega as 8 tabelas.
6. **As páginas abrem vazias na primeira vez** ("(Em branco)" nos cartões): o projeto guarda o
   desenho, não os dados. Clique em **Atualizar agora** na faixa cinza do topo, ou em
   **Página Inicial > Atualizar**, e salve.
7. Confira os números da seção 5. Depois, **Arquivo > Salvar** (continua `.pbip`) e, para
   entregar, **Arquivo > Salvar como > MIRAVEC.pbix** e **Exportar > PDF**.

Cada visualização do projeto tem a sua versão no Power BI, com o mesmo título-conclusão,
a mesma paleta e a ficha (tarefa analítica, marca e canal, interação justificada) no rodapé de
cada página, como pedem os itens do backlog "Estruturar uma mensagem por página", "Adotar
títulos que enunciam a conclusão", "Declarar tarefa analítica, marca e canal de cada gráfico",
"Garantir redundância de codificação" e "Aplicar notação IBCS e interatividade útil".

| Página | Pergunta | Visualização de origem | No Power BI |
|---|---|---|---|
| 1. Situação | O IDO deste mês está melhor ou pior que no mesmo mês do ano passado? | Painel do app (cartões e IDO por mês) | Cartões do mês; colunas AC × PY no padrão IBCS; variação em azul (queda) e laranja (alta) |
| 2. Sazonalidade | O IDO muda com a estação ou com o ano? | Relatório, gráfico 2; notebook, gráfico 2 | IDO por mês, um traço por ano; IDO por ciclo, um traço por ano |
| 3. IPO | O IPO serve para comparar? | Relatório, gráfico 1; notebook, gráfico 3 | IPO mensal com eixo de 85% a 100%; IPO por ciclo e ano |
| 4. Distritos e meses | Onde e quando a infestação de 2026 foi maior? | Notebook, gráfico 4 (mapa de calor em seaborn) | Matriz distrito × mês com fundo na rampa laranja e o valor escrito |
| 5. Ovos por palheta | Quantos ovos tem uma palheta positiva típica? | Notebook, gráfico 5 (distribuição) | Colunas por faixa de ovos, em % das positivas de cada ano |
| 6. Mapa de cobertura | Onde há muito ovo e nenhuma EDL por perto? | Relatório, gráfico 4; mapa do app; ranking "Onde instalar primeiro" | Dispersão longitude × latitude com a faixa do IDO em quartis e as EDLs em azul; cartões; ranking |
| 7. Bairros | Os bairros mais infestados são os menos cobertos? | Relatório, gráfico 5 (multivariado); tabela de bairros do app | Dispersão % coberta × IDO, tamanho = armadilhas, cor = distrito; tabela |
| 8. Distância à EDL | Perto da EDL, o índice é diferente? | Relatório, gráfico 3 | IPO e IDO por faixa de distância (2026) |
| 9. Eficácia | As EDLs reduziram os ovos perto delas? | Relatório, gráfico 6; tela Eficácia do app | Efeito por data de instalação; tabela do efeito por raio com o intervalo |
| 10. Atraso | Quanto tempo a ficha leva até a digitação? | Relatório, gráfico 7; atraso do Painel do app | Caixa (quartis) por distrito com a linha de um ciclo; cartões |

**O que muda em relação ao original, e por quê:**

- **Mapa:** o visual de mapa do Power BI depende do Bing ou do Azure Maps, desligados em
  muitas contas e sem internet. A dispersão usa a coordenada de cada ovitrampa e funciona
  sempre. O relatório pinta o bairro; o Power BI pinta a ovitrampa, como o mapa do app.
- **Boxplot do atraso:** o Power BI não tem boxplot nativo; a caixa é desenhada com três
  colunas empilhadas (base invisível até o 1º quartil, 1º quartil à mediana, mediana ao 3º).
  Ficam sem os bigodes.
- **Intervalos de confiança** do gráfico 3 (bootstrap): ficam no relatório Quarto; o Power BI
  mostra só a estimativa.
- **Distribuição dos ovos:** o notebook usa densidade em escala log; o Power BI usa faixas
  crescentes de ovos, o equivalente em colunas.
- **Qualidade dos dados** (tela do app): é uma lista de etapas, não um gráfico; continua no app.

Por que dispersão e não o visual de mapa: o mapa do Power BI depende do Bing ou do Azure Maps,
que vêm desligados em muitas contas da faculdade e não funcionam sem internet. A dispersão usa
a coordenada de cada ovitrampa e funciona sempre. Quem tiver o Azure Maps ligado pode trocar o
visual (tipo **Mapa do Azure**, latitude e longitude de `dim_armadilha`, legenda `cobertura`).

**O que ainda não foi conferido:** o projeto foi escrito e validado fora do Power BI. Todo JSON
do relatório passa no schema oficial da Microsoft (`tests/web/validar_pbir.js`, resultado em
`tests/web/validacao_pbir.txt`) e todo campo usado num visual existe no modelo (conferido pelo
gerador), mas ninguém abriu no Power BI Desktop ainda. Se algum visual vier com erro, apague
só ele e refaça pela tabela acima; o modelo e as medidas continuam valendo. Se o projeto
inteiro não abrir, siga os passos 2 a 4 (rota manual).

**Ao mexer no Power BI:** se você editar o relatório no Desktop e salvar, o `.pbip` passa a ser
a versão de referência; não rode `gerar_pbip.py` de novo, ou as suas edições são
sobrescritas.

## 1. Gere as tabelas

Na pasta do projeto: `Rscript executar_pipeline.R`. Ele grava em `data/processed/bi/`:

| Tabela | Linhas | Grão | Papel |
|---|---|---|---|
| `fato_leituras.csv` | 144.177 | armadilha × ciclo com data de coleta | Fato: ovos, examinada, positiva, dias até a digitação |
| `dim_calendario.csv` | 1.096 | dia, de 01/01/2024 a 31/12/2026 | Dimensão de tempo; vira a tabela de datas |
| `dim_armadilha.csv` | 3.149 | armadilha | Bairro, distrito, coordenada, distância à EDL, cobertura |
| `dim_distrito.csv` | 8 | distrito sanitário | Nome e ordem dos distritos |
| `dim_edl.csv` | 385 | local de EDL | Quantidade, data de instalação, status, coordenada |
| `eficacia_coortes.csv` | 18 | data de instalação | Efeito do DiD por coorte (já agregado, sem relação) |
| `eficacia_sensibilidade.csv` | 3 | raio testado | Efeito e intervalo de confiança a 250, 350 e 500 m (sem relação) |

`dim_calendario` traz `janela_mapa` ("sim" nos últimos 90 dias de coleta, a janela do mapa do
app) e `dim_armadilha` traz `no_recife` ("não" para as 10 coordenadas fora do município).

As 8.336 leituras sem data de coleta (fechado, extraviada, sem data digitada) ficam fora do
fato, porque não se ligam a nenhum dia do calendário. Elas continuam em `leituras_tidy.csv`.

## 2. Importe

1. Power BI Desktop > **Obter dados > Texto/CSV**. Importe os cinco arquivos.
2. Em cada um, confira **Origem do arquivo: 65001 (Unicode UTF-8)** e **Delimitador: vírgula**
   (sem isso os acentos quebram).
3. Clique em **Transformar dados** e confira os tipos: `data_coleta`, `data` e
   `data_instalacao` como **Data**; `n_ovos`, `ovos_positiva`, `dias_ate_digitacao`, `lat`,
   `lon`, `dist_edl_m` como **Número decimal**; `examinada`, `positiva`, `qt_edl`, `ano`,
   `ciclo`, `mes` como **Número inteiro**. **Fechar e aplicar**.

## 3. Monte o modelo estrela

Em **Exibição de modelo**, crie as relações (todas **um para muitos**, filtro **único**):

| De (lado 1) | Para (lado muitos) | Ativa? |
|---|---|---|
| `dim_calendario[data]` | `fato_leituras[data_coleta]` | sim |
| `dim_armadilha[id_ovt]` | `fato_leituras[id_ovt]` | sim |
| `dim_distrito[ds]` | `dim_armadilha[ds]` | sim |
| `dim_distrito[ds]` | `dim_edl[ds]` | sim |
| `dim_calendario[data]` | `dim_edl[data_instalacao]` | **não** (desmarque "Tornar esta relação ativa") |

```
                 dim_distrito
                 /          \
       dim_armadilha       dim_edl
             |                ┊ (inativa)
       fato_leituras ── dim_calendario
```

**Marque a tabela calendário:** selecione `dim_calendario` > **Ferramentas de tabela > Marcar
como tabela de datas** > coluna `data`. Sem isso as medidas de inteligência temporal não
funcionam.

Em `dim_calendario`, selecione `nome_mes` e `mes_abrev` > **Classificar por coluna > mes**
(para os meses saírem em ordem de calendário, não alfabética).

Oculte do relatório (botão direito > Ocultar) as colunas de chave do fato (`id_ovt`,
`data_coleta`, `ds`), para ninguém filtrar pelo fato em vez da dimensão.

## 4. Crie as medidas

1. **Página Inicial > Inserir dados**, nomeie a tabela `_Medidas` e clique em OK.
2. Para cada medida de `bi/medidas.dax`: selecione `_Medidas` > **Nova medida** > cole.
3. Formate: `IPO` e `% ...` como porcentagem ou número com 1 casa; `IDO` com 0 casas;
   contagens com separador de milhar.

Nenhuma coluna numérica do fato é usada direto num visual: sempre a medida (épico 6,
"medidas explícitas").

## 5. Confira os números

Antes de desenhar, ponha as medidas num visual de **Tabela** e compare com estes valores,
calculados pelo pipeline a partir das mesmas tabelas:

| Recorte (filtro) | Leituras | Examinadas | Positivas | IPO | IDO |
|---|---|---|---|---|---|
| ano = 2024 | 54.467 | 54.452 | 53.833 | 98,9 | 201 |
| ano = 2025 | 56.786 | 56.784 | 56.026 | 98,7 | 237 |
| ano = 2026 | 32.924 | 31.922 | 31.371 | 98,3 | 201 |
| ano_mes = 2026-06 | 5.417 | 5.305 | 5.211 | 98,2 | 220 |
| ano_mes = 2025-06 | 2.822 | 2.821 | 2.803 | 99,4 | 279 |

Com o filtro em junho de 2026: `IDO ano anterior` = 279 e `Variação IDO vs ano anterior` =
−21%. Com o filtro em 2026: `IDO ano anterior` = 260 e variação de −23% (o ano anterior vai só
até o dia equivalente à última coleta, 15/07). Sem filtro: `% Armadilhas cobertas` = 84%,
`EDLs ativas` = 1.430, `Atraso mediano (dias)` = 15, `% Digitadas depois de um ciclo` = 47%.

Títulos de cada página, sem filtro de distrito (execução de 20/11/2026):

| Página | O título deve dizer |
|---|---|
| 1. Situação | "O IDO está 21% abaixo do mesmo período do ano anterior (220 contra 279)" |
| 2. Sazonalidade | "Em 2024 e 2025, o IDO do primeiro semestre ficou acima do segundo" (208 × 193; 255 × 221) |
| 3. IPO | "Em 31 meses, o IPO da cidade ficou sempre entre 96,9% e 99,4%" |
| 4. Distritos e meses | "DS VIII teve o IDO mais alto de 2026: 325 em mar" |
| 5. Ovos por palheta | "Metade das palhetas positivas tem até 144 ovos; só 1,8% passam de 1.000" |
| 6. Mapa | "Os 14 bairros de IDO mais alto estão em 7 dos 8 distritos"; ranking: 92 pontos quentes sem EDL, Boa Viagem à frente (23) |
| 7. Bairros | "só 1 dos 68 bairros têm IDO acima da mediana e menos da metade das armadilhas cobertas" |
| 8. Distância à EDL | "Perto da EDL o IDO não é menor: 207 até 250 m contra 159 a mais de 1 km" |
| 9. Eficácia | "O IDO caiu mais perto da EDL em 10 das 18 datas de instalação, mas o efeito a 500 m (−5,5%) ainda inclui o zero" |
| 10. Atraso | "Em 4 dos 8 distritos, a digitação leva mais de um ciclo" |

Se algum número não bater, o problema está na importação (tipo de coluna) ou numa relação.

## 6. Páginas: uma mensagem por página

As 10 páginas, a visualização de origem de cada uma e o título estão na seção 0; os valores
que cada título deve mostrar, na seção 5. Os títulos são medidas (`Título página ...` em
`_Medidas`), ligadas em **Formatar visual > Título > fx > Valor do campo**, e mudam com o
filtro. Na rota manual, monte as páginas pela tabela da seção 0 e use a ficha do rodapé de cada
página para escolher o visual.

## 7. Notação IBCS

Seguimos o IBCS (International Business Communication Standards) com uma adaptação de cor:

| Regra IBCS | Como aplicar aqui |
|---|---|
| **Cenários por preenchimento**: realizado (AC) sólido escuro; ano anterior (PY) cinza claro | Página 1: IDO realizado em cinza-escuro sólido e IDO do ano anterior em cinza claro, lado a lado em cada mês |
| **Variação** como barra separada, a partir do zero | Página 1: colunas da variação mês a mês ao lado do gráfico AC × PY |
| **Cor da variação**: o IBCS usa verde (bom) e vermelho (ruim) | **Adaptado:** azul (#2A78D6) para queda do IDO, que é bom, e laranja (#C04C1B) para alta. Verde e vermelho são indistinguíveis para daltônicos (épico de acessibilidade). A mesma paleta do app |
| **Eixo de tempo horizontal, categorias verticais** | Meses no eixo x; bairros e distritos em barras horizontais |
| **Título com a mensagem; unidade e período no subtítulo** | "IDO (ovos por armadilha positiva), jan a jun/2026" |
| **Escala única** entre gráficos comparáveis | Fixe o eixo do IDO em 0 a 350 em todas as páginas |
| **Sem efeitos**: sem 3D, sombra, gradiente ou pizza | Desligue sombra e borda dos visuais |

## 8. Interatividade, justificada por escrito

O backlog pede que cada interação diga o que acrescenta ao gráfico estático:

| Interação | O que ela responde que o estático não responde |
|---|---|
| **Segmentação por distrito** (todas as páginas, menos Distritos e meses e Eficácia) | O gerente de cada DS vê a situação do seu território sem outro relatório |
| **Mês dos cartões e ano dos gráficos** (página 1) | Comparar qualquer mês com o mesmo mês do ano anterior; o título dinâmico acompanha. O mês não filtra os gráficos, para a série continuar inteira |
| **Clicar num bairro do ranking** (página 6) destaca os seus pontos no mapa | Passar de "qual bairro" para "onde dentro do bairro" falta EDL |
| **Clicar num bairro na dispersão** (página 7) filtra a tabela | Ver a base do IDO daquele bairro |
| **Dica de ferramenta** com examinadas e positivas | Mostra a base de cada IDO: um IDO alto com 5 armadilhas pesa menos que com 50 |

Interações que **não** usar: drill-down automático por hierarquia de data (confunde ciclo
com mês) e filtro na página 9 (filtrar uma coorte isolada sustentaria uma conclusão que o método não sustenta). A justificativa de cada página também está no rodapé dela.

## 9. Entrega

Salve como `bi/MIRAVEC.pbix` e exporte as quatro páginas em PDF (`bi/MIRAVEC.pdf`). Se o
`.pbix` passar de 25 MB, suba no OneDrive e ponha o link no README.
