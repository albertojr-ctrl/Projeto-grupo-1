# Decisões de limpeza

Cada tratamento que o pipeline aplica, por que ele existe e o que
aconteceria sem ele. Exigência do épico E3 do backlog: nenhuma
transformação entra no código sem justificativa registrada.

Todos os números abaixo foram medidos nas bases reais da GEVACZ.

---

## 1. Normalização do identificador da ovitrampa

**O que:** remover espaços e padronizar a caixa de `ID_OVT` antes da junção.

**Por quê:** a base de leituras grava `REC1001` e a de georreferenciamento
grava `REC 1001`. São o mesmo objeto com grafias diferentes.

**Efeito medido:**

| Junção | Armadilhas casadas |
|---|---|
| Sem normalizar | 2.501 |
| Normalizando | 2.866 |

Sem esta etapa o cruzamento perderia 365 armadilhas, 13% da base, sem
emitir erro. O pipeline reporta esse ganho a cada execução, em
`diagnosticar_juncao()`, justamente para que a regressão apareça se alguém
a remover.

**Onde:** `normalizar_id_ovt()` em `R/utils.R`.

---

## 2. Seis formatos de coordenada

**O que:** converter qualquer uma das seis representações encontradas para
grau decimal.

**Por quê:** as planilhas usam formatos diferentes, às vezes na mesma aba:

| Formato | Exemplo | Onde aparece |
|---|---|---|
| Decimal correto | `-8.059653` | DS 4, parte do DS 1 |
| Inteiro sem separador | `-8067246`, `80137209` | vários |
| Grau, minuto e segundo | `8º4'52.59"S` | DS 6 |
| Par numa célula só | `-7.9942062, -34.8967671` | DS 3 |
| Espaço como separador | `8 0803258` | DS 5 |
| Espaço depois do ponto | `8. 0194858` | georreferenciamento do DS II |

**A armadilha técnica:** no formato inteiro, a escala **varia de linha para
linha dentro do mesmo arquivo**, de 6 a 8 dígitos. Dividir tudo por um
fator fixo, que era o plano inicial, corromperia parte dos dados. A regra
correta escolhe a posição do separador por qual resultado cai na magnitude
esperada: 8 graus para latitude, 34 para longitude.

**Efeito medido:** coordenadas de pontos estratégicos recuperáveis passam
de 56 para 187. O sexto formato, sozinho, recuperou 3.036 leituras do
DS II, que antes ficavam todas sem coordenada.

**Onde:** `ler_coordenada()` e `ler_par_coord()` em `R/utils.R`.

---

## 3. Reaplicação do sinal

**O que:** descartar o sinal lido e forçar latitude e longitude negativas.

**Por quê:** o sinal é gravado de forma inconsistente entre distritos. Há
latitude positiva onde deveria ser negativa, e vice-versa.

**Por que é seguro:** o município do Recife cabe inteiro no quadrante
sul-oeste, entre as latitudes −8,30 e −7,90 e as longitudes −35,05 e
−34,80. Não existe ponto válido com sinal positivo.

**Limite da regra:** ela vale para este município. Se o projeto for
estendido a outra cidade, a regra precisa ser revista.

**Onde:** `para_sul_oeste()` em `R/utils.R`.

---

## 4. Coordenada fora do município vira ausente

**O que:** zerar o par quando ele cai fora dos limites do Recife.

**Por quê:** coordenada fora do município é erro de origem, não de
leitura. Cerca de 2.000 leituras do DS II têm longitude próxima de −34,53,
que cai no oceano.

**Decisão:** marcar como ausente, não tentar corrigir. Um ponto plotado no
mar é pior do que um ponto faltando, porque parece dado válido.

**Onde:** `validar_no_recife()` em `R/utils.R`.

---

## 5. Detecção do cabeçalho por conteúdo

**O que:** procurar a linha do cabeçalho pelas palavras-chave do domínio em
vez de assumir posição fixa.

**Por quê:** a posição varia de 0 a 12 entre os arquivos:

| Arquivo | Linha do cabeçalho |
|---|---|
| Leituras | 0 |
| Georreferenciamento | 2 |
| Pontos estratégicos | 4 |
| Arquivos distritais avulsos | 0, 8, 10 ou 12 |

**Onde:** `achar_cabecalho()` em `R/utils.R`.

---

## 6. Denominador do IPO

**O que:** considerar examinada a armadilha com contagem numérica de ovos;
armadilhas marcadas como fechada (`F`), extraviada (`E`), recusada (`R`) ou
desocupada (`D`) ficam fora do denominador.

**Status: pendente de confirmação da GEVACZ.**

**Por que isso importa:** com esta regra o IPO fica entre 97,0% e 99,5% em
todos os ciclos e todos os distritos. Um índice que não varia não
discrimina território nem período, e portanto não orienta decisão. Ou o
denominador está errado, ou a positividade no Recife está saturada e o IPO
perdeu poder informativo.

**Consequência prática:** enquanto a confirmação não vem, **o IDO é o
índice que o projeto usa para decisão**, e o IPO entra como contexto.

**Onde:** `OBS_SEM_LEITURA` e `classificar_leituras()` em `R/02_indices.R`.

---

## 7. Série temporal pela data de coleta

**O que:** agrupar a série por mês de `dt_coleta`, não pelo número do ciclo.

**Por quê:** os ciclos se sobrepõem muito no tempo.

| Ciclo | Primeira coleta | Última coleta |
|---|---|---|
| 1 | 26/01 | 25/03 |
| 4 | 10/03 | 20/05 |
| 8 | 27/04 | 13/07 |

O rótulo do ciclo é administrativo e não delimita uma janela temporal.
Tratá-lo como eixo do tempo produz um gráfico que parece uma série e não é.

**Onde:** `serie_mensal()` em `R/02_indices.R`.

---

## 8. Raio de cobertura de 500 metros

**O que:** uma armadilha é coberta quando há ponto estratégico com EDL
dentro de 500 m.

**De onde vem o número:** a GEVACZ calcula a distância média entre estações
por distrito, e ela varia de 458 a 769 m. O padrão fica no meio dessa
faixa.

**Status: pendente de confirmação.** O valor é uma escolha do grupo a
partir da prática observada, não um raio de ação técnico do larvicida. A
pergunta está registrada no dicionário de dados.

**Mitigação:** o parâmetro é uma constante única, `RAIO_PADRAO_M`, para que
a sensibilidade do resultado ao raio possa ser testada em uma linha. No
mapa, o raio é um controle deslizante (100 a 800 m) que parte deste valor.

**Leitura alternativa a levar à GEVACZ:** se as estações ficam, em média, a
458–769 m umas das outras, a área que cabe a cada uma tem raio de cerca da
metade disso (230–385 m). Com 250 m, a cobertura cai de 84% para 41%. A
pergunta para a GEVACZ é qual das duas leituras corresponde ao alcance
real do larvicida.

**Onde:** `R/03_cobertura.R`.

---

## 9. Cobertura com três estados

**O que:** classificar cada armadilha em coberta, descoberta ou
**desconhecida**, em vez de apenas coberta e descoberta.

**Por quê:** 473 das 1.273 EDLs cadastradas não têm coordenada e não
participam do cruzamento. A correlação entre a cobertura aparente de um
distrito e a completude das suas coordenadas é **r = 0,78**: o mapa mede,
em boa parte, a qualidade do cadastro e não a cobertura real.

| Distrito | EDLs sem coordenada |
|---|---|
| III | 198 |
| IV | 102 |
| II | 43 |
| VI | 39 |
| V | 34 |
| VII | 29 |
| VIII | 28 |
| I | 0 |

**Regra original:** fora do raio, o estado só é "descoberta" se o distrito
tiver todas as suas EDLs georreferenciadas. Caso contrário é
"desconhecida".

**Revista no item 17**, depois que o cadastro passou a recuperar as
coordenadas pelo shapefile (item 16).

**O erro que isso evita:** recomendar a instalação de uma EDL onde já
existe uma, que é exatamente o que o projeto se propõe a evitar.

**Onde:** `classificar_cobertura()` em `R/03_cobertura.R`.

---

## 10. Pontos estratégicos sem EDL não cobrem nada

**O que:** só entram no cruzamento os pontos com `QUANT. DE EDL REAL`
maior que zero e situação `ativa` (ver item 15).

**Por quê:** ponto estratégico e estação disseminadora não são a mesma
coisa. O PE é um imóvel de risco cadastrado; a EDL é o equipamento
instalado nele. No arquivo distrital do DS IV, apenas 8 de 85 pontos têm
estação.

**Onde:** `distancia_ate_edl()` em `R/03_cobertura.R`.

---

## 11. Inferência de tipo do readxl

**O que:** ler todas as planilhas com `guess_max = 1e5` em vez do padrão.

**Por quê:** o `readxl` decide o tipo de cada coluna olhando as primeiras
1.000 linhas. Em `DT_ENVIO_DS`, a primeira célula preenchida é a **linha
17.767**. Com o padrão, a coluna inteira é tipada como `logical` e os
13.687 valores são descartados — sem erro, sem aviso.

**Como foi detectado:** o diagnóstico da primeira execução em R reportou
0 registros com data de envio ao distrito, contra 43,5% na implementação
de referência em Python. O `pandas` lê a coluna inteira e não tem esse
atalho, então a divergência entre as duas implementações expôs o
problema.

**Efeito medido:** 13.687 datas recuperadas, e a métrica de latência
"coleta → envio ao distrito" passou de inexistente a calculável.

**Por que isso vale registro:** é uma perda silenciosa de dado. Um
pipeline que rodasse só em R, sem a comparação, teria reportado que o
campo está vazio — e a conclusão seria sobre a GEVACZ, não sobre a
biblioteca.

**Onde:** `LINHAS_PARA_INFERIR_TIPO` em `R/01_ingestao.R`.

---

## 12. Conversão de datas tolerante a falha e a tipos mistos

**O que:** converter cada coluna de data aplicando três estratégias em
sequência — serial do Excel, formatos escritos, descarte do implausível —
em vez de escolher uma.

**Por quê, em três camadas:**

`as.Date` com `tryFormats` **interrompe a execução** quando nenhum formato
casa, em vez de devolver `NA`. Uma única célula mal formatada derruba o
pipeline inteiro.

Uma coluna pode vir como texto contendo o **serial do Excel**. É o caso de
`DT_DIG`: 30.461 valores como `"46088"` e **uma única** data escrita à
mão. Basta essa célula destoante para o `readxl` tipar a coluna inteira
como texto, e aí o serial deixa de ser reconhecido como data.

A célula destoante é `"14/06/20260"` — ano com cinco dígitos. Interpretada
literalmente, produz uma data no ano 20260 e um valor de latência absurdo.
Por isso toda data convertida passa por uma faixa de plausibilidade, de
2015 a 2035.

**Efeito medido:** a latência "leitura → digitação" passou de 1 registro
para 30.445, e "coleta → digitação" de 1 para 30.459.

**Como foi detectado:** pela execução em outra máquina. O pipeline rodou
no Windows com `readxl` 1.6.0 e a tabela de latência mostrou `n = 1` em
duas etapas. A mesma falha estava no ambiente de desenvolvimento e passou
despercebida porque o teste de comparação entre R e Python só cobria as
métricas de cobertura, não as de latência. O teste foi ampliado.

**Onde:** `como_data()` e `plausivel_ou_na()` em `R/utils.R`.

---

## 13. Arquivos duplicados

**O que:** quando mais de um arquivo casa com o padrão de busca, o pipeline
usa o primeiro e **emite aviso**.

**Por quê:** cada `Planilha OVT DS*.xls` aparece duas vezes no acervo, com
tamanhos diferentes, e não há critério no nome que indique a versão
vigente.

**Status:** pendente. A pergunta está no dicionário de dados. O aviso
existe para que a ambiguidade não passe despercebida.

**Onde:** `localizar()` em `R/01_ingestao.R`.


---

## 14. Linha do cadastro de EDL não depende da coluna Nº

**O que:** uma linha entra no cadastro quando tem `QUANT. DE EDL REAL` e
nome ou logradouro. A versão anterior exigia a coluna Nº preenchida.

**Por quê:** as seções de unidade de saúde do DS 5, e partes do DS 1 e do
DS 8, não são numeradas. O filtro pela coluna Nº as descartava sem aviso.

**Efeito medido:**

| | Antes | Depois |
|---|---|---|
| Locais com EDL ativa | 351 | 379 |
| EDLs ativas | 1.273 | 1.430 |

Perdiam-se 157 EDLs: 33 no DS 1, 87 no DS 5 e 37 no DS 8. O total novo
confere com a aba de totais da GEVACZ em sete dos oito distritos. No DS 7
as linhas somam 92 e a linha TOTAL diz 93: o erro de soma está na planilha
de origem.

A seção de cada linha (pontos estratégicos, outros equipamentos, unidades
de saúde) passa a ser guardada em `categoria`.

**Onde:** `ler_pontos_edl()` em `R/01_ingestao.R`.

---

## 15. Linhas abaixo do TOTAL são estações retiradas

**O que:** marcar com `status = "retirada"` as linhas que ficam abaixo da
linha TOTAL de cada aba e tirá-las da cobertura.

**Por quê:** a GEVACZ registra ali as estações removidas ("RETIRADA EM
JANEIRO 2026"). Contá-las como ativas cobriria áreas que já não têm EDL.

**Efeito medido:** 6 locais, com 31 EDLs.

**Onde:** `ler_pontos_edl()` em `R/01_ingestao.R`.

---

## 16. Coordenada da EDL completada pelo shapefile

**O que:** quando a linha do cadastro não tem coordenada utilizável, buscar
o mesmo local no shapefile de estações do distrito
(`ESTAÇÕES DISSEMINADORAS shapefile/`).

**Regra de casamento:** idêntica no R e no Python, para a comparação entre
as duas continuar valendo.

1. Nota = fração das palavras do nome e do logradouro do cadastro que
   aparecem no ponto do shapefile. Exige nota ≥ 0,6, pelo menos duas
   palavras em comum e, se o local tem nome, uma palavra do nome no campo
   de nome do ponto. Os pares são atribuídos da maior nota para a menor.
2. Para o que sobrou: todas as palavras do nome (duas ou mais) contidas no
   nome de um único ponto ainda livre.

Cada ponto do shapefile é usado no máximo uma vez, e o pipeline verifica
isso a cada execução. Palavras genéricas (RUA, AV, USF, DE...) ficam fora.

**Por que a exigência do nome:** sem ela, "Hospital do Servidor" casava
com o Estádio dos Aflitos, porque os dois ficam na Av. Rosa e Silva.

**Como foi validada:** a primeira versão, em Python, produziu 151
casamentos, conferidos um a um. A regra atual reproduz os 151 e acrescenta
2, também conferidos.

**Efeito medido:**

| | Antes | Depois |
|---|---|---|
| EDLs visíveis no mapa | 800 | 1.392 |
| EDLs sem coordenada | 473 | 38 |
| Armadilhas cobertas a 500 m | 1.418 | 2.227 |

Os três bairros que apareciam como lacuna (Jaqueira, Casa Forte,
Parnamirim) têm EDL a 260–400 m. As estações estavam no cadastro, só não
apareciam no mapa.

**Onde:** `completar_coord_shapefile()` em `R/01_ingestao.R`.

---

## 17. Cobertura desconhecida decidida por bairro

**O que:** fora do raio, a armadilha é "desconhecida" quando o bairro dela
tem EDL ativa sem coordenada; nos demais casos, "descoberta".

**Por quê:** com 473 EDLs ocultas, a regra por distrito (item 9) era a
única segura. Com 38, ela deixava 46% das armadilhas sem resposta por
causa de poucas estações, cujo bairro é conhecido.

**Comparação de bairros:** o cadastro às vezes grava a subárea ("CAMPO
GRANDE – ÁREA 1", "IBURA 03"). O sufixo é removido nos dois lados.

**Efeito medido:** armadilhas desconhecidas passam de 1.225 para 29.

**Limite:** uma EDL sem coordenada e sem bairro (USF Parque dos Milagres,
duas vezes, no DS 5 e no DS 8) não protege ninguém. Está em
`pendencias_edl.csv`.

**Onde:** `classificar_cobertura()` em `R/03_cobertura.R`.

---

## 18. Sétimo formato de coordenada e colunas invertidas

**O que:** aceitar grau seguido das casas decimais sem minuto
(`-34°9206846"W`) e decidir a ordem de latitude e longitude pela magnitude
do valor.

**Por quê:** as duas coisas aparecem juntas no cadastro do DS 5: a
longitude na coluna da latitude, no formato acima.

**Onde:** `ler_coordenada()` e `ler_par_coord_flex()` em `R/utils.R`.

---

## 19. Data de instalação da EDL

**O que:** ler a data de instalação nas colunas sem cabeçalho à direita de
`QUANT. DE EDL REAL`.

**Por quê:** é o que permite comparar o IDO antes e depois de cada
estação. A data aparece de três formas: célula de data, "Instalada em
16/05/2026" e só o mês ("INSTALAÇÃO ABRIL 2026"). `data_precisao` diz qual
(dia ou mês). Anotação de retirada não conta como data. Data no futuro é
marcada como suspeita, não corrigida.

**Armadilha técnica:** lida como texto, a célula de data chega ao `readxl`
como serial do Excel ("46188.0") e ao `pandas` como "2026-05-16
00:00:00". A primeira versão da referência em Python só reconhecia o
serial e perdia 113 datas; a comparação entre as implementações mostrou a
diferença.

**Efeito medido:** 204 dos 379 locais têm data. DS 6 e DS 8 são os mais
incompletos. A lista está em `pendencias_edl.csv`.

**Onde:** `ler_data_instalacao()` em `R/utils.R`.

---

## 20. Armadilha fora do município sai do mapa

**O que:** no mapa, separar as armadilhas a mais de 100 m do limite do
Recife (polígonos dos bairros).

**Por quê:** o retângulo de `validar_no_recife()` vai até −8,30 de
latitude, e o município termina antes. Dez armadilhas caem fora, quatro
delas no mar, ao sul.

**Decisão:** sair do mapa e ir para `pendencias_ovt_fora_do_recife.csv`.
A base de cobertura não muda, para manter a comparação com a referência em
Python, que não lê os polígonos.

**Onde:** `gerar_mapa()` em `R/05_mapa.R`.

---

## 21. Janela do mapa pela data de coleta

**O que:** o mapa usa as coletas dos últimos 90 dias da base, não um
intervalo de ciclos.

**Por quê:** pelo mesmo motivo do item 7. O IDO de cada armadilha é
calculado sobre as coletas da janela.

**Onde:** `JANELA_MAPA_DIAS` em `R/05_mapa.R`.


---

## 22. Eficácia da EDL por diferença-em-diferenças

**Pergunta:** as EDLs reduziram a infestação perto delas?

**Desenho:** para cada data de instalação, compara a variação do IDO nas
armadilhas tratadas com a variação nas de controle, no mesmo período.

| Parâmetro | Valor | Por quê |
|---|---|---|
| Tratada | armadilha cuja EDL mais antiga no raio foi instalada naquela data | a primeira estação é a que pode ter efeito |
| Controle | armadilha sem EDL no raio e sem EDL oculta no bairro | não recebeu larvicida que se saiba |
| Antes | 42 dias antes da instalação | três ciclos quinzenais |
| Defasagem | 28 dias | o piriproxifeno impede a emergência do adulto: menos ovos só aparecem uma geração depois |
| Depois | 42 dias, após a defasagem | mesmo tamanho do antes |
| Efeito | (IDO trat. depois ÷ antes) ÷ (IDO contr. depois ÷ antes) − 1 | a razão do controle desconta a sazonalidade |
| Efeito geral | média das coortes no log, ponderada pelas armadilhas tratadas | simétrica para quedas e altas |
| Intervalo | bootstrap de 1.000 reamostragens de armadilhas | leituras da mesma armadilha não são independentes |

**Fica fora da análise:**

- Coortes sem as duas janelas inteiras dentro da base (coletas de 26/01 a
  15/07/2026). Isso exclui as instalações de janeiro, que não têm "antes",
  e as de junho em diante, que não têm "depois".
- Armadilhas com alguma EDL sem data no raio: 1.382 a 500 m.

**Resultado (raio de 500 m, 9 coortes, 291 tratadas, 397 de controle):**
queda de 13,2% no IDO, com intervalo de 95% de −25,3% a +0,7%.
Inconclusivo.

**Teste de sensibilidade, obrigatório na apresentação:**

| Raio | Tratadas | Controle | Efeito | IC 95% |
|---|---|---|---|---|
| 250 m | 177 | 1.396 | +4,7% | −8,9% a +20,4% |
| 350 m | 264 | 900 | −4,8% | −17,3% a +8,5% |
| 500 m | 291 | 397 | −13,2% | −25,3% a +0,7% |

Se o efeito fosse da estação, seria mais forte perto dela. Acontece o
contrário: a queda a 500 m vem, provavelmente, de um controle restrito a
397 armadilhas da periferia. **Conclusão: com a base de 2026 até julho,
não há evidência de que as EDLs reduziram o IDO.** Isso não prova que
elas não funcionam.

**O que falta para responder, a pedir à GEVACZ:**

1. Coletas depois de 15/07/2026: a maioria das coortes tem só 42 dias de
   "depois".
2. A base de 2025 (`OVITRAMPAS 2025`, já no material recebido), que dá o
   "antes" das 328 armadilhas das instalações de janeiro.
3. A data de instalação das EDLs sem data, que hoje tiram 1.382
   armadilhas da análise.

**Onde:** `R/06_eficacia.R`; referência em
`referencia/python/analise_eficacia.py`.

---

## 23. Leituras de 2024 e 2025 nas planilhas antigas

**O que:** o pipeline lê também as pastas `OVITRAMPAS 2024` e
`OVITRAMPAS 2025`: uma planilha `.xls` por distrito, uma aba por bairro e
os ciclos lado a lado em colunas (DATA, NÚMERO OVOS, OBS sob cada
"CICLO n"). Cada armadilha e ciclo vira uma linha, no mesmo formato de
2026.

**Por quê:** a eficácia precisa de um período "antes" para as EDLs
instaladas entre novembro de 2025 e janeiro de 2026, e o Painel precisa de
anos anteriores para comparar o mesmo mês.

**Como:** o cabeçalho é achado pelo conteúdo ("ID. OVT"), não pela
posição; o rodapé (totais e legenda) sai porque não tem código de
armadilha. As planilhas antigas não têm data de digitação: o atraso
continua medido só em 2026.

**Efeito:** 120.934 leituras a mais (60.282 de 2024 e 60.652 de 2025).

**Onde:** `ler_leituras_historicas()` em `R/01_ingestao.R`; referência em
`carrega_leituras_historicas()` de `referencia/python/constroi_base.py`.


---

## 24. Ano da data de coleta corrigido pela ordem do ciclo

**O que:** nos últimos ciclos de cada ano a data foi digitada com o ano
seguinte. Na planilha de 2024, 3.857 coletas de dezembro aparecem como
dezembro de 2025; na de 2025, 6.940 coletas de novembro e dezembro aparecem
como 2026, no futuro.

**Regra:** os ciclos são quinzenais e seguem em ordem. A data esperada do
ciclo n é 15/jan do ano + 15,2 × (n − 1) dias. Se a data digitada está a
até 60 dias da esperada, fica como está. Se não, testa-se o mesmo dia e mês
no ano anterior e no seguinte; o mais próximo fica se estiver a até 60 dias.
Se nenhum estiver, a data é descartada. Dia e mês nunca mudam.

**Por quê não descartar tudo:** seriam 12 mil leituras perdidas, quase
todas do fim do ano, justamente o "antes" das instalações de janeiro.

**Efeito:** 12.334 datas corrigidas, 157 descartadas. Todas estão em
`data/processed/auditoria/datas_coleta.csv`, com o valor original.

**Onde:** `corrigir_ano_coleta()` em `R/01_ingestao.R`; testes em
`tests/testthat/test_datas.R`.


---

## 25. Código da armadilha com barra no DS II

**O que:** as planilhas antigas do DS II gravam o código como `ROS/2001`;
em 2026 ele é `ROS2001`. A barra é removida antes de cruzar.

**Efeito:** 13.872 leituras do DS II que o filtro de código descartava.
Foi a conferência com o projeto de referência que mostrou a falta: eram 14
mil leituras a menos.

**Onde:** `ler_leituras_historicas()`; as 289 chaves alteradas estão em
`auditoria/chaves_ovt.csv`.


---

## 26. Duplicadas e campo OBS das planilhas antigas

**O que:** 14 armadilhas aparecem no mesmo ciclo em duas abas. Fica a
leitura com contagem de ovos. O campo OBS das planilhas antigas tem lixo de
digitação (números, seriais de data, ".REC"); só os códigos da legenda (F,
E, R, D, REC) são mantidos.

**Verificação nova:** "uma leitura por armadilha, ano e ciclo" e "nenhuma
data de coleta no futuro" passaram a ser conferidas a cada execução.

**Onde:** `remover_duplicadas()` e `limpar_obs_historica()` em
`R/01_ingestao.R`.


---

## 27. Eficácia com o histórico

**Mudanças no método:**

1. Uma coorte só entra se as armadilhas tratadas e as de controle têm
   leitura positiva nas duas janelas. Sem isso, o IDO de uma das quatro
   células não existe. Duas coortes de janeiro de 2026 saíram por isso.
2. Só conta como armadilha tratada ou de controle a que teve contagem de
   ovos na janela. A versão em R contava também leitura sem contagem; a
   conferência com Python achou a diferença (42 contra 41 armadilhas numa
   coorte).

**Resultado (raio de 500 m, 18 coortes, 535 tratadas, 397 de controle):**
queda de 5,5% no IDO, com intervalo de 95% de −14,8% a +5,1%.
Inconclusivo.

| Raio | Tratadas | Controle | Efeito | IC 95% |
|---|---|---|---|---|
| 250 m | 294 | 1.401 | +6,9% | −2,7% a +18,6% |
| 350 m | 443 | 904 | −1,0% | −10,4% a +9,7% |
| 500 m | 535 | 397 | −5,5% | −14,8% a +5,1% |

As instalações de novembro de 2025 a janeiro de 2026, que antes não tinham
período "antes", entraram e puxaram o efeito para perto de zero. O efeito
continua sem crescer perto da estação. A conclusão do item 22 se mantém,
agora com o dobro de coortes.

**O que ainda falta:** coletas de 2026 depois de 15/07 e a data de
instalação das EDLs sem data.

---

## 28. Leituras e coordenadas lidas do Neon

**O que:** o pipeline lê as tabelas `monitoramento` e `cadastro` do banco
Neon, onde o ETL-GEVACZ (MongoDB → PySpark → Postgres) grava a camada
Silver. A limpeza deste documento é aplicada em cima do que vem do banco,
com as mesmas funções usadas para as planilhas: o Neon guarda o dado
tipado, não limpo.

**Escolhas:**

| Escolha | Por quê |
|---|---|
| Conexão direta (`DATABASE_URL_UNPOOLED`), com a de pool como reserva | O pipeline é um job de leitura em lote, com uma conexão. A recomendação do Neon para esse caso é a direta; a com pool (PgBouncer) é para muitas requisições curtas de um app web |
| Só as colunas usadas no `SELECT` | Menos dado trafegando a cada execução (o Free plan do Neon tem cota de transferência) |
| Credencial em `.env.local`, fora do código e do git | O `neon deploy` cria o arquivo; o `.gitignore` exclui `.env` e `.env.local` |
| SHA-256 das tabelas extraídas na impressão digital | O "nada mudou" passa a considerar o banco, não só os arquivos |
| Sem `.env.local`, lê as planilhas; Neon fora do ar, avisa e lê as planilhas | O app nunca deixa de ser gerado. `--fonte neon` torna o Neon obrigatório |

**Conferência:** `tests/comparar_neon_planilhas.R` lê as duas fontes e
compara leitura a leitura: 152.512 de 152.513 leituras iguais. A que
difere (JOR8049, ciclo 1 de 2024) é um defeito do CSV que alimenta o ETL:
30 ovos virou a data `1900-01-30`.

**Onde:** `R/00_neon.R`, `testar_neon.R`.


---

## 29. Coordenada do cadastro guardada como texto no ETL

**O que:** o ETL converte latitude e longitude para número com um *cast*;
os formatos que não são decimal simples (item 3) viram nulo. No Neon, 256
armadilhas ficavam sem coordenada.

**Correção:** o ETL guarda também `latitude_texto` e `longitude_texto`,
antes da conversão. O pipeline usa o texto quando as colunas existem e o
converte com `ler_coordenada()`.

**Efeito:** 2.402 → 2.658 armadilhas com coordenada, igual às planilhas.
Verificado num Postgres com o mesmo esquema do ETL.

**Onde:** `integracao/etl-gevacz/` (o `transform.py` corrigido e o patch).


---

## 30. Ciclos com cabeçalho incompleto e contagens que são erro de digitação

Achados ao comparar o Neon com as planilhas.

**Ciclo com cabeçalho incompleto:** em Sítio dos Pintos (DS III) e
Brasília Teimosa (DS VI), um ciclo tem a célula DATA, ou DATA e NÚMERO
OVOS, em branco. O leitor das planilhas exigia "DATA" e pulava o ciclo
inteiro; o ETL lia. Agora um bloco "CICLO n" vale se a primeira coluna diz
DATA ou está em branco. **Efeito:** 124 leituras recuperadas (62 em 2024 e
62 em 2025).

**Contagem que é erro de digitação:** a coluna de ovos tem datas do Excel
(VAR4122 com 45.533 ovos) e o número do código da armadilha (EM4012 com
4.012 ovos). As contagens reais vão até uns 4.700. Contagem acima de
10.000 ou igual ao número do código vira vazia. **Efeito:** 7 contagens
descartadas lendo as planilhas, 5 lendo o Neon (o ETL já descarta as duas
datas). Todas em `auditoria/contagens_ovos.csv`.

**Onde:** `ler_leituras_historicas()` e `limpar_contagens()` em
`R/01_ingestao.R`; o mesmo na referência em Python.


---

## 31. Pastas no padrão do backlog e camadas de análise

**Pastas:** `dados/brutos` virou `data/raw`, `dados/tratados` virou `data/processed`, e há
`reports/`, como pede a tarefa "Criar pastas data/raw, data/processed, R e reports". Quem ainda
tem `dados/brutos` continua rodando: o pipeline usa a pasta antiga se a nova não existir.

**Coluna duplicada:** a junção das leituras com o georreferenciamento trazia o código original
da armadilha duas vezes (`id_ovt_cru.x` e `id_ovt_cru.y`). Agora só entram `lat` e `lon`.

**Títulos conferidos contra o dado:** no relatório Quarto e no notebook, cada título que
afirma algo é calculado ou conferido contra o número do texto. Quatro títulos escritos antes
da conferência estavam errados e foram corrigidos:

| Título errado | O que o dado mostrou | Título final |
|---|---|---|
| "Os bairros mais infestados estão entre os menos cobertos por EDL" | Correlação de Spearman 0,01; os 14 bairros de IDO mais alto têm mais de 70% das armadilhas cobertas | "Entre os bairros, infestação e cobertura por EDL não andam juntas" |
| "A infestação maior está no sul e no oeste; as EDLs, mais no centro e no norte" | O quintil mais alto está em 7 dos 8 distritos | "Os 14 bairros de IDO mais alto estão em 7 dos 8 distritos" |
| "O IDO sobe de março a julho em todos os anos" | Fica alto de fevereiro a julho e cai no 2º semestre | "Em 2024 e 2025, o IDO do primeiro semestre ficou acima do segundo" |
| "Perto ou longe de uma EDL, IPO e IDO ficam no mesmo patamar" | O IDO a até 250 m (210) é maior que a mais de 1 km (160) | "Perto da EDL, o IPO é o mesmo e o IDO é até maior" |

**Contraste do mapa:** as faixas claras do IDO não têm 3:1 contra o bairro; toda ovitrampa
ganhou contorno de alto contraste (`docs/acessibilidade.md`, seção 3).

## 32. Dashboard do Power BI escrito como projeto PBIP

**O que mudou:** o dashboard deixou de ser um passo a passo para alguém montar e virou um
projeto do Power BI em texto, `bi/MIRAVEC.pbip`, gerado por `bi/gerar_pbip.py`. O modelo fica
em TMDL (`bi/MIRAVEC.SemanticModel/`) e o relatório em PBIR (`bi/MIRAVEC.Report/`).

**Decisões:**

| Decisão | Por quê |
|---|---|
| CSV por um parâmetro `PastaDados`, não o banco | O Power Query não lê SQLite sem driver ODBC; o CSV é a saída do pipeline e o caminho troca num lugar só |
| "IDO ano anterior" corta as datas depois da última coleta | A versão anterior comparava 2026 até julho com 2025 inteiro (IDO 201 contra 237, −15%); com o corte, a comparação é jan–15/jul contra jan–15/jul (201 contra 260, −23%). Em junho de 2026 nada muda (220 contra 279) |
| Dispersão longitude × latitude no lugar do visual de mapa | O mapa do Power BI depende do Bing ou do Azure Maps, desligados em muitas contas e sem internet |
| Página de cobertura filtrada nos últimos 90 dias e sem as 10 coordenadas fora do Recife | É a janela e a exclusão do mapa do app (`R/05_mapa.R`); assim os números batem: corte do ponto quente 257,4, 92 pontos quentes sem EDL, Boa Viagem à frente com 23 |
| Variação em azul (queda) e laranja (alta) por duas medidas separadas | O IBCS usa verde e vermelho, que daltônicos não distinguem; duas medidas dão cor fixa a cada lado sem formatação condicional |
| O seletor de mês da página 1 muda só os cartões | A série mostra todos os meses de propósito; filtrá-la pelo mês apagaria a comparação entre anos |
| Todas as visualizações do projeto ganham uma página no Power BI | O pedido é seguir o backlog; cada página traz o título-conclusão e a ficha (tarefa, marca e canal, interação) do gráfico de origem. Boxplot vira caixa em colunas empilhadas; o intervalo de confiança do gráfico 3 fica no relatório |
| Pontos do mapa calculados no pipeline (`pontos_mapa`) | A faixa do IDO em quartis e a prioridade vêm do mesmo código do app (`R/05_mapa.R`), sem refazer em DAX |
| O Power BI é o dashboard oficial; a página web fica como a camada web do backlog | Decisão do grupo (20/11/2026). O épico "Página web de visualização" pede o mapa em Vega-Lite, com CDN travado e responsivo, à parte do BI; sem a página, esse épico ficaria sem entrega |
| Eficácia em tabelas soltas, sem relação | O DiD já sai agregado do R por coorte e por raio; refazer a conta em DAX duplicaria o método |

**Limitação:** o projeto foi validado fora do Power BI (schema oficial da Microsoft e
conferência de que todo campo usado existe no modelo). Falta abri-lo no Power BI Desktop e
conferir os números da seção 5 do guia.

## 33. Bairro das leituras antigas vindas do Neon

**Problema:** o double check de 21/11/2026 comparou as saídas do pipeline lendo do Neon e
das planilhas. Em 4 abas das planilhas antigas (SÃO JOSÉ, V. BRASILIT, IBURA 2 e IBURA 3), o
ETL-GEVACZ grava `bairro` e `bairro_area` vazios: 5.986 leituras de 2024 e 2025 sairiam do
índice por bairro só quando a fonte é o Neon. A conferência leitura a leitura não pegava,
porque só comparava contagem e data.

**Decisão:** a extração do Neon aplica a mesma regra do leitor das planilhas (bairro da
primeira coluna; se vazio, o nome da aba). `tests/comparar_neon_planilhas.R` passou a
comparar também o bairro e a data de digitação.

**Efeito:** bairro igual nas 152.513 leituras. Sobram duas diferenças, as duas no ETL:
JOR8049 (2024, ciclo 1) sem contagem e CAM3013 (2026, ciclo 9) sem data de digitação.

## 34. Extração só do banco, sem troca silenciosa de fonte

**Problema:** o critério de Engenharia de Dados é extrair do banco, não de arquivo. Mas o
cadastro de EDL e os shapefiles não passam pelo ETL e vinham de `data/raw`. E, se o Neon
falhasse, o pipeline trocava sozinho para as planilhas, com um aviso fácil de perder.

**Decisão:**

1. `carregar_cadastros_neon.R` grava no Neon a camada bruta do que o ETL não carrega: o
   cadastro de EDL **célula a célula** (aba, linha, coluna, valor) e os shapefiles **feição a
   feição** (atributos em JSON, geometria em WKT com 15 dígitos, projeção original), mais o
   SHA-256 de cada arquivo de origem. Antes de gravar, ele confere que o que volta do banco é
   idêntico ao arquivo.
2. O leitor do cadastro de EDL e o dos shapefiles passaram a receber o dado já lido, do
   disco ou do banco. A limpeza é a mesma função nos dois casos.
3. Com o Neon escolhido, qualquer falha **para** o pipeline. Ler planilhas exige
   `--fonte planilhas`.

**Efeito:** com a pasta `data/raw` removida, o pipeline roda inteiro do banco e todas as
saídas saem iguais às das planilhas (cobertura, mapa, eficácia, ranking), menos as duas
leituras do item 33.

## 35. Ordem das datas do processo

**Problema:** 60 leituras de 2026 têm a data de leitura no laboratório **antes** da coleta (o
bairro SAT, ciclo 3, inteiro: lida em 04/02, coletada em 26/02), e 3 têm a digitação antes da
coleta. Elas distorciam o tempo leitura → digitação. A regra "descartar intervalo negativo"
estava espalhada em quatro lugares do código.

**Decisão:** `validar_datas_processo()` aplica, logo depois da leitura, a regra "coleta ≤
leitura ≤ digitação" no ponto em que ela é certa: data de leitura ou de digitação anterior à
coleta vira NA, com o valor original na auditoria (`auditoria_datas_processo`). O que é só
suspeito não muda e vai para `pendencias_leituras.csv`: digitação antes da leitura (14),
envio ao distrito antes da coleta (172; o significado do campo precisa ser confirmado). A
versão em Python aplica a mesma regra.

**Efeito:** 63 datas descartadas; mediana coleta → digitação continua 15 dias.

## 36. Pendências devolvidas à GEVACZ

**Decisão:** `pendencias_leituras.csv` lista, uma linha por leitura e motivo, o que o pipeline
não deve decidir sozinho: situação "fechada" ou "extraviada" com contagem de ovos (5),
contagens acima de 3.000 ovos (27; plausíveis, mas raras), as datas do item 35 e as
contagens descartadas (item 30). Nada aqui é alterado: é a lista de "o que revisar" da
origem, como pede o backlog para o tratamento.

## 37. Robustez da análise: placebo e persistência

**Teste placebo da eficácia:** a mesma diferença-em-diferenças, com os mesmos grupos, um ano
antes de cada instalação, quando as armadilhas tratadas ainda não tinham EDL. Deveria dar
zero; deu +5,8% (IC 95% −3,4% a +17,1%, 17 das 18 datas). Conclusão: as áreas que receberam
EDL não tinham uma tendência própria que explicasse o resultado. A direção é a esperada (antes
+5,8%, depois −5,5%), mas os dois intervalos incluem zero: falta acompanhamento.

**Persistência dos pontos quentes:** das 509 armadilhas no quartil mais alto do IDO nos
últimos 90 dias, 48% já estavam no quartil mais alto na mesma janela do ano anterior (ao
acaso, 25%); correlação de postos 0,48; 5 dos 10 primeiros bairros do ranking se repetem
(Boa Viagem à frente). O ranking "onde instalar primeiro" aponta lugares estruturais.

## 38. Camadas e catálogo

As tabelas foram organizadas em camadas, registradas em `catalogo.csv` (e na tabela
`catalogo` do SQLite): **bruto** (no Neon, sem limpeza), **tratado** (uma linha por entidade,
limpa), **analítico** (índices, eficácia, ranking) e **controle** (auditoria, verificações,
pendências). Cada tabela tem grão, descrição e número de linhas.

## 39. App com login e perfis de usuário

**Pedido do grupo (28/11/2026):** login de usuário com tipo de usuário, num app novo com
login de verdade, em que cada perfil vê páginas diferentes.

**Decisões:**

| Decisão | Por quê |
|---|---|
| App em Python (Streamlit), não no Power BI nem na página web | A página web é um arquivo estático: senha num arquivo estático não protege nada. O Power BI só faz login com conta Microsoft publicada no serviço. O Streamlit roda no servidor, então o recorte por perfil não chega ao navegador de quem não pode ver |
| O app mostra **tarefas**, não análise | O professor apontou redundância entre o app web e o Power BI. Aqui não há gráfico de análise: só "onde instalar", "o que conferir" e a lista de campo do agente, cada um no seu recorte |
| Três perfis: gestor (Recife), gerente de distrito (o seu DS), agente de campo (os seus bairros) | Os papéis da GEVACZ que usam o dado; o menu e os dados mudam por perfil |
| Usuários no Neon quando há `.env.local`; senão, SQLite local | Mesmo banco do pipeline; o modo local serve para demonstrar sem internet |
| bcrypt, bloqueio após 5 falhas, mensagem única, senha provisória trocada no 1º acesso, sessão de 30 min | Práticas mínimas de autenticação (OWASP); o gestor cria contas sem nunca saber a senha final |
| Agente responde as pendências (conferida, corrigida, não conseguiu) | Fecha o ciclo do item 36: a pendência sai do pipeline, vai a quem está na área e a resposta fica registrada com quem e quando |

**Limitação:** não há recuperação de senha por e-mail (o gestor redefine) nem login único
(SSO) com a conta da Prefeitura.

## 40. Power BI arquivado; o app passa a ser o produto

**Decisão do grupo (28/11/2026):** deixar de lado o dashboard em Power BI. O app com login
(item 39) passa a ser o produto, e a análise escrita fica no relatório Quarto.

**Por quê:** o Power BI Desktop só roda no Windows e pede instalação; o login por perfil exige
publicar no serviço da Microsoft. O app atende a GEVACZ no dia a dia, com cada perfil vendo o
seu recorte.

**O que fica:** `bi/` como histórico (`bi/ARQUIVADO.md`); as tabelas em formato estrela
continuam sendo geradas, porque o app usa `pontos_mapa.csv`.

**Risco anotado:** o épico "Dashboard de BI" do backlog e a camada de BI com DAX pedida pela
disciplina de Análise e Visualização de Dados ficam sem entrega ativa. Combinar com o
professor antes do SR2.


## 41. Pipeline reescrito em Python; R só no relatório

**Pedido do grupo (28/11/2026):** refazer o pipeline em Python, otimizado, mostrando as
informações corretamente e fácil de explicar numa apresentação. O R fica só no relatório
Quarto, que lê as tabelas geradas pelo Python.

**Decisões:**

| Decisão | Por quê |
|---|---|
| Um pacote `pipeline/`, um arquivo por etapa (8 etapas), uma função por regra | Cada slide da apresentação aponta para um arquivo; cada regra deste documento aponta para uma função |
| Todas as regras numéricas em `pipeline/config.py` | Um lugar só para ver e mudar raio, janela, tolerâncias |
| Mesmas regras, mesmos nomes de arquivo e de coluna | O app, o relatório e o notebook continuam lendo as mesmas tabelas |
| Distâncias numa conta matricial (numpy) e banco gravado numa cópia trocada no fim | Cerca de 20 s contra 3 min; o banco nunca fica pela metade |
| As tabelas em formato estrela do Power BI deixam de ser geradas; `pontos_mapa` vai para o SQLite | O Power BI foi arquivado (item 40); o app lê tudo de um lugar só |

**Como foi conferido:** as saídas da versão em Python foram comparadas arquivo a arquivo com
as da versão em R (mesmos dados, 28/11/2026): leituras tratadas, índices, cobertura, pontos de
EDL, ranking, persistência, coortes da eficácia, pendências e as seis tabelas de auditoria
saíram iguais. Diferenças: os intervalos do bootstrap (o sorteio aleatório do numpy não é o do
R; ex.: −14,8% a +4,8% contra −14,8% a +5,1%), a geometria dos bairros (Polygon em vez de
GeometryCollection, mesmo desenho) e o texto original de 7 coordenadas na auditoria (sem
notação científica). O modo Neon foi rodado contra um Postgres local montado a partir das
planilhas: saídas iguais às do modo planilhas, salvo a coluna `fonte`.

## 42. Fontes externas: casos, chuva e população

**Pedido do grupo (28/11/2026):** usar outras fontes junto com as planilhas da GEVACZ.
Escolhidas: InfoDengue, Open-Meteo, IBGE (população por bairro) e INMET (estação A301).

| Fonte | Para quê | Cuidado |
|---|---|---|
| InfoDengue (Fiocruz/FGV) | Casos por semana no Recife: o IDO antecipa os casos? | As últimas semanas ainda recebem notificações |
| Open-Meteo (CC BY 4.0) | Chuva e temperatura diárias, histórico e previsão | Grade de ~10 km: chuva da cidade, não do bairro |
| IBGE, Censo 2022 | População por bairro: armadilhas e EDLs por 10 mil habitantes | Nome do bairro do IBGE casado pela chave sem acento |
| INMET A301 | Chuva medida, para conferir o Open-Meteo | A API pode pedir token (`INMET_TOKEN`); o CSV anual do portal também serve |

**Regra:** o extrator guarda a resposta **bruta** (pasta `data/raw/externas/` e, com `--neon`,
tabela `miravec_externas`) com SHA-256; o pipeline lê o que foi guardado, nunca a API, para o
resultado ser reproduzível. A APAC ficou de fora: não tem API aberta.

**Análise:** correlação de Spearman do IDO semanal com os casos k semanas depois e com a chuva
k semanas antes (k = 0 a 8), só com semanas de 100 ou mais armadilhas examinadas. É
associação, não causa: chuva, ovos e casos sobem juntos na estação chuvosa.

## 43. Mapa de calor em grade de 500 m

Células quadradas de 500 m em coordenadas UTM, com o IDO das armadilhas dos últimos 90 dias.
Célula com menos de 3 armadilhas não é pintada (uma armadilha não descreve uma área). Grade
quadrada em vez de hexágonos H3: não pede biblioteca a mais, é fácil de explicar e a célula
não muda de um período para o outro.

## 44. Painel balanceado por coorte e controle fixo na sensibilidade ao raio

**O que:** duas correções metodológicas na análise de eficácia por diferença em diferenças
(`pipeline/eficacia.py`):

1. **Painel balanceado (`somas_por_coorte`):** em cada coorte de data de instalação, só entram
   armadilhas que tiveram leitura positiva tanto na janela `antes` quanto na janela `depois`.
   Antes, armadilhas que passaram a ser lidas apenas em 2026 entravam no "depois" das coortes da
   virada 2025→2026 sem existir no "antes", gerando viés de composição.
2. **Controle fixo na sensibilidade ao raio (`grupos`, `analisar`):** ao testar raios menores
   (250 m e 350 m), o grupo controle continua restrito a armadilhas fora do maior raio
   (`max(RAIOS_SENSIBILIDADE)` = 500 m). Antes, armadilhas entre 250 m e 500 m eram jogadas para
   o grupo controle, contaminando a referência com armadilhas sob influência da EDL.

**Onde:** `pipeline/eficacia.py` (`grupos`, `somas_por_coorte`, `analisar`); testes em
`tests/pipeline/test_regras.py`.

## 45. Verificação de longitude, cobertura sobre leituras e trava Write-Audit-Publish

**O que:** três fechamentos de brecha na qualidade de dados (`pipeline/qualidade.py` e
`pipeline/__main__.py`):

1. `"coordenadas das armadilhas dentro do Recife"` passa a validar tanto `LIM_LAT` quanto
   `LIM_LON` (antes validava apenas latitude).
2. `"mais de 80% das leituras com coordenada"` passa a medir a fração de **leituras** cujo
   `id_ovt` possui coordenada válida (antes media a fração de armadilhas no cadastro).
3. **Write-Audit-Publish:** se qualquer uma das 11 verificações falhar, os CSVs de auditoria e
   diagnóstico são gravados para inspeção, mas a publicação do banco (`miravec.sqlite`) e do
   manifesto (`manifesto_fontes.csv`) é bloqueada e a execução retorna código 1.

**Onde:** `pipeline/qualidade.py` (`verificar`) e `pipeline/__main__.py` (`_executar`); testes em
`tests/pipeline/test_regras.py`.
