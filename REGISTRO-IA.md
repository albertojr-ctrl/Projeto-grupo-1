# Registro de uso de IA

Exigência da disciplina de Análise e Visualização de Dados. Cada entrada
diz o que foi gerado com apoio de IA, com qual ferramenta, e **como o
resultado foi verificado** — a verificação é a parte que importa.

Ferramenta usada: Claude (Anthropic).

---

## 2026-10-27 — Perfilamento das bases

**O que:** scripts em Python para ler as planilhas da GEVACZ e levantar
estrutura, volumes, tipos e anomalias.

**Verificação:** todos os números do perfilamento foram conferidos contra
a leitura direta dos arquivos. Três erros foram encontrados e corrigidos
durante o processo:

1. A primeira versão do parser de coordenadas assumia escala fixa e
   derrubava DS 3 e DS 5. Detectado porque os dois distritos retornaram
   zero coordenadas válidas, o que era implausível.
2. A segunda versão não tratava sinal invertido e derrubava DS 7 e DS 8.
   Detectado pelo mesmo sintoma.
3. A terceira não tratava graus-minutos-segundos e derrubava DS 6.

O padrão de verificação adotado a partir daí: **resultado zero em um
distrito inteiro é tratado como suspeita de bug, não como achado**, até
inspeção manual do arquivo.

---

## 2026-10-27 — Dicionário de dados

**O que:** redação do documento a partir do perfilamento.

**Verificação:** cada número citado no dicionário foi extraído por script,
não digitado à mão. Os domínios de `OBS` e as fórmulas de IPO e IDO foram
conferidos contra o material de treinamento da própria GEVACZ.

---

## 2026-10-27 — Cruzamento espacial

**O que:** implementação em Python do cálculo de distância e da
classificação de cobertura.

**Verificação:** a execução revelou um sexto formato de coordenada que o
dicionário não havia catalogado (`8. 0194858`, no DS II). Isso foi
detectado porque o distrito aparecia com zero armadilhas georreferenciadas
apesar de ter 420 linhas na aba de georreferenciamento — novamente o
padrão "zero é suspeito".

Também foi testada a hipótese de que a cobertura aparente seria artefato
da completude das coordenadas. A correlação medida, r = 0,78, confirmou a
suspeita e levou à criação do terceiro estado de cobertura.

---

## 2026-11-06 — Pipeline em R

**O que:** tradução para R/tidyverse da lógica validada em Python, mais a
estrutura do repositório.

**Verificação:** o pipeline foi executado sobre as bases reais e sua saída
comparada com a da implementação em Python, por `tests/comparar_py_r.R`.
Resultado da comparação:

| Métrica | R | Python |
|---|---|---|
| Armadilhas georreferenciadas | 2.653 | 2.653 |
| Distância mediana até a EDL | 471 m | 471 m |
| Cobertas a 500 m | 1.418 | 1.418 |
| Distância máxima | 11.379 m | 11.379 m |

**Três defeitos foram encontrados pela comparação, não pela leitura do
código:**

1. `DT_ENVIO_DS` vinha vazia em R e preenchida em Python. Causa: o
   `readxl` infere tipo pelas primeiras 1.000 linhas e a primeira célula
   preenchida é a 17.767. Perda silenciosa de 13.687 valores.
2. `as.Date` com `tryFormats` interrompia a execução em vez de devolver
   `NA` quando nenhum formato casava.
3. O diagnóstico do ganho da normalização da chave media uma simulação do
   identificador, não o identificador real, e reportava zero. Passou a
   guardar a forma crua de ambos os arquivos.

**O que isso reforça:** manter duas implementações independentes da mesma
lógica é o que torna esse tipo de defeito visível. Nenhum dos três
apareceria em uma revisão de código, porque todos falham em silêncio.

---

## 2026-11-06 — Quarto defeito, encontrado na execução em outra máquina

**O que:** ao rodar o pipeline no Windows com `readxl` 1.6.0, a tabela de
latência mostrou `n = 1` em duas das quatro etapas.

**Causa:** `DT_DIG` chega como texto contendo o serial do Excel
(`"46088"`), porque uma única célula da coluna tem uma data escrita à mão
com erro de digitação (`"14/06/20260"`). Essa célula faz o `readxl` tipar
a coluna inteira como texto, e o conversor de datas, que tratava serial
numérico mas não serial em texto, devolvia `NA` para 30.461 valores.

**O que falhou na verificação:** o defeito estava também no ambiente de
desenvolvimento, e passou. O teste `comparar_py_r.R` comparava apenas as
métricas de cobertura; as de latência não eram verificadas. O relatório
de execução mostrava `n = 1` na tela e isso não foi conferido antes da
entrega.

**Correção dupla:** a função `como_data()` passou a aplicar serial,
formatos escritos e faixa de plausibilidade em sequência, em vez de
escolher uma estratégia. E o teste de comparação passou a cobrir as
quatro métricas de latência, em contagem e mediana.

**Lição registrada:** uma tabela impressa no relatório de execução não é
verificação. O que não está no teste automatizado não está verificado.

---

## 2026-11-07 — Cadastro de EDL e mapa de cobertura

**O que:** fusão do pipeline com um trabalho paralelo de cadastro de EDL e
mapa. Entraram a leitura do cadastro sem depender da coluna Nº, as
estações retiradas, a data de instalação, a coordenada completada pelo
shapefile, a cobertura desconhecida por bairro e a etapa `R/05_mapa.R`.
Itens 14 a 21 de `DECISOES-DE-LIMPEZA.md`.

**Verificação:**

1. Antes de qualquer mudança, o pipeline original foi executado sobre as
   bases reais e reproduziu os números já registrados (351 pontos, 1.273
   EDLs, 473 sem coordenada). Essa execução é a linha de base das
   comparações abaixo.
2. A regra de casamento com o shapefile foi trocada de similaridade de
   texto (`difflib`, sem equivalente em R) por comparação de palavras,
   igual nas duas linguagens. A regra nova foi testada contra os 151
   casamentos da versão anterior, conferidos à mão: reproduz todos e
   acrescenta 2, também conferidos. Duas versões intermediárias foram
   descartadas por casar locais errados ("USF Sítio dos Pintos" com um
   ferro-velho da rua de mesmo nome; "Hospital do Servidor" com o Estádio
   dos Aflitos).
3. O cadastro foi comparado local por local entre R e Python: 385 linhas,
   zero diferença de coordenada, origem e situação. A comparação achou
   113 datas de instalação perdidas na referência em Python (célula de
   data lida como texto vira ISO no `pandas` e serial no `readxl`).
   Corrigido nas duas.
4. `tests/comparar_py_r.R` passou de 12 para 20 métricas, e as 20
   concordam.
5. A página do mapa foi aberta e seus números conferidos contra a saída do
   pipeline. A primeira versão divergia em um ponto quente (94 contra 95)
   por usar fórmula de distância aproximada; passou a usar haversine, como
   o R. A inspeção visual achou dez armadilhas fora do município (item
   20).

---

## 2026-11-14 — Eficácia das EDLs

**O que:** `R/06_eficacia.R`, diferença-em-diferenças por data de
instalação, com intervalo por bootstrap e teste de sensibilidade ao raio.
Item 22 de `DECISOES-DE-LIMPEZA.md`.

**Verificação:**

1. Antes do desenho, foi medido quantas armadilhas teriam as duas janelas
   inteiras dentro da base para cada combinação de janela; 42/28/42 dias
   foi a que manteve mais coortes.
2. A referência em Python reproduz as nove coortes com diferença menor que
   1e-9 e o mesmo efeito geral. O teste passou a 25 métricas.
3. O resultado de 500 m (−13,2%) parecia uma queda atribuível às EDLs. O
   teste de sensibilidade mostrou que o efeito não cresce perto da estação
   (+4,7% a 250 m), e a conclusão registrada é "inconclusivo". O teste foi
   incorporado ao pipeline para o número de 500 m nunca sair sozinho.

---

## 2026-11-20 — Bases de 2024 e 2025 e práticas de engenharia de dados

**Pedido:** comparar o backend com o projeto de referência cesar-aedes-bi
e trazer o que ele faz melhor, começando pelas bases históricas.

**O que a IA fez:** escreveu o leitor das planilhas antigas em R e, à
parte, em Python; a regra de correção do ano pelo ciclo; o módulo de carga
(SHA-256, auditoria, SQLite, log); os testes unitários; o gráfico do IDO
com um traço por ano.

**O que a conferência pegou:**

1. O leitor descartava 13.872 leituras do DS II, que grava o código com
   barra. Apareceu ao comparar o total com o do projeto de referência.
2. A versão em R contava como tratada uma armadilha sem contagem de ovos na
   janela; a versão em Python não. A diferença (42 contra 41) mudava o
   efeito geral na segunda casa decimal.
3. Os testes unitários acharam um erro na correção do ano quando todas as
   datas de um lote estão vazias. Não ocorria com os dados atuais.

---

## 2026-11-20 — Leitura pelo banco Neon

**Pedido:** extrair os dados por API, a partir do Neon onde o ETL-GEVACZ
grava as tabelas.

**O que a IA fez:** escreveu `R/00_neon.R`, `testar_neon.R` e
`tests/comparar_neon_planilhas.R`; testou contra um Postgres local com o
mesmo esquema e as mesmas conversões do ETL, porque o Neon real não é
acessível do ambiente da IA; preparou a correção do ETL para a coordenada.

**O que a conferência pegou:**

1. O ETL perde 256 coordenadas no *cast* para número.
2. O leitor das planilhas pulava um ciclo em Sítio dos Pintos e Brasília
   Teimosa (124 leituras); o ETL lia certo.
3. Contagens de ovos que são datas do Excel ou o código da armadilha.
4. Uma contagem (JOR8049) que o CSV do ETL transformou em data.

---

## 2026-11-20 (noite) — Execução do backlog

**Pedido:** fazer o que o backlog do Notion pede, épico por épico, para a prévia de 21/11.

**O que a IA fez:** a reorganização das pastas, o `renv.lock`, o dicionário de dados, a conta
manual do IPO e do IDO, o relatório Quarto, o notebook em Python, o modelo estrela e as
medidas DAX, a troca do mapa de Leaflet por Vega-Lite, a auditoria de acessibilidade, o
roteiro de validação com a GEVACZ e o README em camadas.

**O que a conferência pegou:**

1. Quatro títulos de gráfico que afirmavam o que o dado não mostra (item 31 de
   `DECISOES-DE-LIMPEZA.md`); também o título de um gráfico do notebook ("o pico vem do
   ciclo 5 ao 14", quando foi no ciclo 4 em 2025 e 2026).
2. A medição de contraste reprovou o cinza das notas e o preenchimento de três faixas do
   mapa; o axe e o Lighthouse acharam cinco problemas (idioma, mapa sem nome acessível,
   rolagem sem foco, contraste, níveis de título). Todos corrigidos; o resultado final é zero
   violações no axe e nota 100 no Lighthouse.
3. A junção do pipeline duplicava uma coluna.

**O que não foi feito pela IA:** o arquivo do Power BI (só roda no Windows), o teste com
usuário da GEVACZ e os instrumentos de imersão.

---

## 2026-11-20 (noite) — Dashboard no Power BI

**Pedido:** adaptar as visualizações para o Power BI e montar o dashboard.

**O que a IA fez:** `bi/gerar_pbip.py`, que escreve o projeto `bi/MIRAVEC.pbip` (modelo em
TMDL, 7 tabelas, 5 relações, 39 medidas; relatório em PBIR). Depois, a pedido do grupo, refeito para cobrir todas as visualizações do backlog: 10 páginas, 56 visuais, 63 medidas, uma página por gráfico do relatório Quarto, do notebook e do app, cada uma com título calculado e ficha no rodapé; as tabelas
de eficácia e as colunas `janela_mapa` e `no_recife` no modelo estrela (`R/09_bi.R`); o
validador `tests/web/validar_pbir.js`; a seção 0 do guia.

**O que a conferência pegou:**

1. O "IDO ano anterior" comparava o 2026 incompleto com o 2025 inteiro (item 32 de
   `DECISOES-DE-LIMPEZA.md`).
2. Os 10 títulos foram conferidos contra o mesmo cálculo feito em Python sobre os CSV (valores na seção 5 do guia); batem com o relatório Quarto (14 bairros em 7 distritos; 4 dos 8 distritos acima de um ciclo).
3. O primeiro cálculo dos pontos quentes no Power BI deu 95, contra 92 no app: faltava tirar
   as 10 coordenadas fora do Recife. Corrigido; agora corte, contagem e bairro batem.
4. O leitor de medidas do gerador confundia `VAR t =` com o início de uma medida nova.
5. O validador foi testado com erros de propósito (propriedade a mais, tipo errado) para
   confirmar que reprova.

**O que não foi feito pela IA:** abrir o projeto no Power BI Desktop. O schema confere a
estrutura dos arquivos, mas não os nomes das propriedades de formatação de cada visual nem o
DAX; isso só o Power BI confere.

---

## 2026-11-26 (noite) — Todas as visualizações no Power BI

**Pedido:** o professor validou concentrar as visualizações num lugar só; levar o que
está no app HTML para dentro do Power BI.

**O que a IA fez:** as duas telas do app que não tinham página no dashboard — Cadastro
de EDL e Qualidade do dado. No modelo estrela (`R/09_bi.R`): `categoria` e `logradouro`
em `dim_edl`, `efeito_ipo_pp` em `eficacia_coortes`, e as tabelas `diag_itens` e
`diag_verificacoes`, sem relação (cada linha fala da base inteira e não responde a
filtro de distrito ou de período). No gerador (`bi/gerar_pbip.py`): 14 medidas novas, as
duas páginas, e uma tabela na página Eficácia pondo o efeito no IDO e no IPO lado a
lado — a AVD declarou a pergunta como "a positividade cai no entorno das EDLs?", e o
`efeito_ipo_pp` era calculado em R mas descartado antes de chegar ao modelo. Resultado:
10 tabelas, 77 medidas, 12 páginas, 71 visuais.

Três reparos do que a conferência da semana anterior apontou: guardas `HASONEVALUE` nas
medidas pass-through de eficácia (na linha de total somavam os três raios e as 18
coortes, o que não significa nada); `ALL(dim_calendario)` inteiro em "EDLs instaladas até
a data" (o `ALL` só na coluna deixava um filtro de ano sobreviver, e o acumulado virava
acumulado-dentro-do-ano); e `bi/medidas-no-modelo.dax`, reescrito a cada geração com as
77 medidas como ficam no modelo. Mais um: regenerar apagava o caminho da pasta de dados
e desfazia o `apontar_pasta_dados.ps1` — o gerador agora lê o caminho que está lá e o
preserva.

**O que a conferência pegou:**

1. **Erro de diagnóstico da IA na semana anterior.** Ela relatou que `bi/medidas.dax`
   estava desatualizado por documentar 22 das 63 medidas. O arquivo é ENTRADA do
   gerador: as 22 são as medidas base, e as outras estão em `MEDIDAS_EXTRAS`, no próprio
   gerador. Ninguém monta nada à mão. O que de fato estava errado era só o cabeçalho,
   que mandava criar cada medida no Power BI, e a falta de aviso de que o gerador
   sobrepõe a expressão do "IDO ano anterior". Os dois corrigidos.
2. **Afirmação sem dado.** A IA escreveu no título da tabela nova que "a positividade
   não se move". Os números dizem outra coisa: o efeito no IPO vai de −5,6 a +6,7 pontos
   percentuais, mediana −0,68, abaixo de 1 p.p. em 10 das 18 coortes. O argumento
   verdadeiro é o teto — várias coortes tratadas partem de 100,0% de positividade e não
   têm para onde subir. Título trocado por um calculado, com o número medido.
3. **Outra afirmação sem dado.** A IA escreveu que uma verificação reprovada derruba a
   execução. Não derruba: o `executar_pipeline.R` imprime o bloco de verificações e segue
   gravando a saída. Texto corrigido para dizer o que acontece de fato.
4. Um `NameError` introduzido no refactor das medidas, pego ao rodar o gerador num
   sandbox com as colunas novas antes de entregar.
5. Os 86 arquivos do relatório validados contra os schemas oficiais da Microsoft
   (`microsoft/json-schemas`), 0 com erro — rodado nesta sessão, não lido de um relatório
   de execução anterior.

**O que não foi feito pela IA:** rodar o pipeline em R (o R está no Windows, fora do
alcance da sessão) e abrir o projeto no Power BI Desktop. A camada web em Vega-Lite não
foi removida: ela é entregável próprio da AVD (marco de 28/11 e A2.4), e concentrar as
visualizações no dashboard não dispensa esse requisito.

---

## 2026-11-27 (manhã) — Conferência da migração para o Power BI

**Pedido:** conferir se tudo que estava no app HTML está no dashboard.

**O que a conferência pegou:** a página Qualidade do dado tinha três das quatro seções da
aba equivalente do app. Faltava "O que o tratamento corrigiu" — o `historico` montado no
`executar_pipeline.R`, com as datas corrigidas pelo ciclo, as descartadas por estarem
longe do ciclo, as duplicadas removidas, os IDs com barra do DS II e as contagens de ovos
descartadas. Adicionada ao `diag_itens` como a seção "Tratamento das planilhas antigas"
(`R/09_bi.R`). A estrutura da tabela não muda, então o PBIP já gerado continua válido:
basta reexecutar o pipeline em R.

**O que fica fora do Power BI, declarado:** o mapa do app é Vega-Lite com a geografia do
Recife — contorno dos distritos, um círculo de alcance por EDL, tooltip por ponto e
aproximação no bairro ao tocar no ranking. A página Mapa de cobertura usa gráfico de
dispersão: preserva a posição relativa dos pontos, mas não tem mapa de fundo nem os
círculos de alcance. Também ficam fora o controle que move o raio e recalcula a cobertura
ao vivo, e os botões de camada — interações que o modelo estrela não reproduz sem
pré-calcular a cobertura em cada raio. Como a sobreposição OVT × EDL é o diferencial
declarado do projeto, a perda do mapa de fundo é a mais relevante das três.

---

## 2026-11-27 (tarde) — Migração de volta: do Power BI para o app

**Pedido:** o professor recomendou concentrar tudo num lugar só para o SR2, e o grupo
escolheu o app HTML, por ser melhor visualmente e por permitir trocar de distrito no mapa.
Levar para o app o que existia só no Power BI.

**O que a IA fez:** comparou tela por tela e achou quatro coisas que o dashboard tinha e o
app não.

1. **IPO por mês** — o app mostrava o IPO só como cartão e no tooltip. Agora tem gráfico
   próprio no Painel, na escala cheia de 0 a 100%: a linha colada no teto é a mensagem, e
   com escala automática o IPO pareceria oscilar muito quando varia menos de 3 pontos.
2. **Tela nova "Distância e ovos"** — IPO e IDO por faixa de distância até a EDL mais
   próxima, sobre a base inteira, e a distribuição das palhetas positivas por faixa de ovos.
3. **Efeito no IPO por coorte** — a pergunta da AVD na forma literal, na dica de cada barra
   da eficácia.
4. **Quartis do atraso** — a barra por distrito virou caixa do 1º ao 3º quartil com traço na
   mediana; antes só tinha a mediana.

As faixas de ovos e de distância saíram do `R/09_bi.R` para o `R/utils.R`: app e dashboard
precisam cortar nos mesmos limites, senão o mesmo número difere entre as duas telas.

**O que a conferência pegou:**

1. **A IA afirmou duas coisas que o dado não sustentava.** Escreveu que a média do IDO é
   "puxada por poucas palhetas muito carregadas": são 141.437 palhetas positivas, mediana de
   144 ovos e só 1,8% acima de 1.000 — a distribuição é assimétrica à direita, mas não é
   cauda rara. E o subtítulo do IDO por distância não avisava do que o gráfico mostra: a
   faixa mais distante tem o IDO mais BAIXO (165 contra 218 na mais próxima). Lido de forma
   ingênua isso diria que a EDL piora a infestação; o que explica é a ordem dos fatos, já
   que a estação é instalada onde a infestação já é alta. Os dois textos reescritos, e o
   aviso de viés de seleção agora está na própria tela.
2. O resultado do IPO por distância é o argumento mais limpo do projeto para a troca de
   indicador: **98,7% / 98,5% / 98,6% / 98,5%** — varia 0,2 ponto percentual entre estar a
   100 m de uma EDL e a mais de 2 km.
3. As seis funções de gráfico foram executadas no Node contra os números reais, calculados
   em Python a partir dos CSV: nenhuma produz `NaN` ou `undefined`, e o gráfico do atraso
   continua funcionando com dado antigo, sem os quartis.

**O que não foi feito pela IA:** reexecutar o pipeline em R (o R está no Windows, fora do
alcance da sessão) e abrir o app no navegador. O dashboard do Power BI não foi alterado nem
removido: ele continua sendo o entregável da A2.3, entregue em 10/11.

---

## 2026-11-27 (fim da tarde) — Correção: faltava a quinta

**Pedido:** conferir se as quatro migrações da entrada anterior eram mesmo tudo.

**O que a conferência pegou:** não eram. Comparando as 13 páginas do dashboard uma a uma
contra as telas do app, faltava a **"Distritos e meses"** — a matriz de IDO por distrito e
mês, o mapa de calor do notebook. O app só mostrava um distrito por vez, trocando no
seletor, e comparar os oito exigia oito trocas.

Adicionada ao Painel como `matrizDistritos`, com os últimos doze meses fechados. Não exigiu
dado novo: o app já carrega um recorte por distrito, e a matriz só cruza o que está lá. A
célula traz a cor E o número, porque informação só por cor é vedada (épico E8), e a rampa é
por luminosidade de uma cor só, que sobrevive aos dois temas.

**O que o teste pegou:** a função produzia `undefined` no cabeçalho quando um mês não
parseava, em vez de falhar de forma visível. No pipeline real isso não acontece, porque o
`painel_recorte` filtra data nula antes de montar a série — o mês inválido veio dos dados
sintéticos do próprio teste. Mesmo assim entrou uma guarda de formato: só mês em `aaaa-mm`
entra na matriz. Num projeto em que seis formatos de coordenada e três de data já
apareceram na base, supor que o dado chega limpo é a suposição errada.

**Situação final:** as 13 páginas do dashboard têm destino nas 6 telas do app. Cinco
migrações no total, não quatro.

---

## 2026-11-27 (noite) — Auditoria de acessibilidade refeita com 6 telas

**Pedido:** conferir se tudo que foi planejado está feito e de acordo com os requisitos.

**O que a conferência pegou:** a auditoria commitada era de 20/11 e cobria 5 telas. O app
tem 6 desde hoje, e a tela nova nunca tinha sido auditada — nem seria, porque a lista
`TELAS` no `tests/web/auditar_acessibilidade.js` estava fixa nas cinco antigas. Rodar o
auditor sem corrigir isso daria um relatório verde que simplesmente ignorava a tela nova.

Lista corrigida e auditoria reexecutada contra o app gerado às 22:07: **axe-core sem
nenhuma violação nas 6 telas nos dois temas, e Lighthouse 100 em todas as 6**. O critério
`color-contrast` passa no Painel, que é onde fica a matriz nova — a célula usa
`color-mix` sobre `--q3`, uma cor composta que não está no `contraste.csv`, e por isso
precisava ser verificada pela ferramenta e não pela minha estimativa. Relatórios
regravados em `docs/acessibilidade/`.

**O que continua aberto:** o registro da validação com usuário real da GEVACZ (épico E9,
marco de 21/11) — existe o roteiro em `docs/validacao/roteiro-teste-gevacz.md`, não existe
o registro da sessão. E o `renv.lock` declara R 4.3.3 enquanto a máquina do grupo roda
4.6.2, então "clone limpo roda sem ajuste" não se sustenta como está.

**O que não foi feito pela IA:** rodar o pipeline, rodar `tests/rodar_testes.R` e abrir o
app. A auditoria rodou no container da nuvem, que tem Chromium; a máquina do grupo não
precisa dele para nada além de reexecutar esta conferência.

---

## 2026-11-28 — Endereços fora do app publicado

**Pedido:** o app vai ganhar uma URL pública para a GEVACZ validar; tirar o logradouro
para não expor endereço.

**O que a IA fez:** removeu o campo em três pontos — o `transmute` do cadastro em
`R/07_app.R`, o filtro da busca e a linha de apoio sob o nome do local, as duas em
`web/app_template.html`. O cadastro publicado passa a ter código, distrito, local,
bairro, quantidade, instalação, origem da coordenada e situação. Nome e bairro bastam
para a GEVACZ identificar o ponto na validação.

O `R/09_bi.R` **mantém** o campo de propósito: o dashboard do Power BI roda na máquina da
gerência e não é publicado, e ali o endereço é útil para quem vai atrás do imóvel.

**O que a conferência pegou:** a IA havia afirmado, uma mensagem antes, que o logradouro
"não aparece na tela, só nos dados embutidos". Errado. Ele não é coluna da tabela, mas é
renderizado como linha de apoio embaixo do nome do local, e a busca filtrava por ele —
estava visível. A afirmação saiu de ler o cabeçalho da tabela em vez de ler o código que
monta a linha.

---

## 2026-11-28 (continuação) — A remoção do endereço estava incompleta

**O que a conferência pegou:** depois de tirar o logradouro do cadastro e regerar o app, a
chave `logradouro` sumiu do JSON — mas o texto `Rua Dom Bosco, 687` continuava dentro do
arquivo. O endereço entrava por um segundo caminho: o `R/05_mapa.R` o grava na posição 7 do
array de cada ponto de EDL, e a dica do mapa o exibia com o título "Endereço".

Procurar pela chave dava "removido"; procurar pelo valor dava "ainda está lá". A primeira
busca foi a errada.

Corrigido: a posição 7 passa a ir vazia (o `NULL` mantém o índice, porque o JavaScript lê o
array por posição), o leitor no template deixa de mapear o campo, e a dica do mapa mostra o
bairro. O texto do campo de busca, que ainda dizia "Nome, endereço, bairro ou código",
também foi corrigido — era o que dava a impressão de que nada tinha mudado.

---

## Como este registro é mantido

Uma entrada por bloco de trabalho, no dia em que ocorre. Entradas não são
reescritas depois: uma correção vira entrada nova.
