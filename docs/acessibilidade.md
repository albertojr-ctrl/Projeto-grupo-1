# Acessibilidade e rigor visual

Evidências do épico "Acessibilidade e rigor visual" do backlog, para o app MIRAVEC
(`data/processed/miravec_app.html`), o relatório Quarto e o notebook em Python. Tudo aqui é
reproduzível pelos scripts citados.

---

## 1. Paleta do projeto

A mesma em todas as camadas (app, relatório, notebook e guia de BI). Os valores ficam
declarados como variáveis de CSS no topo de `web/app_template.html`.

| Papel | Tema claro | Tema escuro | Regra |
|---|---|---|---|
| EDL, cobertura e "dentro do esperado" | `#2a78d6` azul | `#3987e5` | Só azul significa EDL |
| IDO, rampa de 4 faixas (claro → escuro) | `#ec9562` `#e0703a` `#c04c1b` `#8a3510` | as mesmas | Uma matiz só (laranja), variando em luminosidade |
| Alerta (pontos quentes) | `#8a3510` | `#ec9562` | Laranja escuro, nunca vermelho |
| Sem leitura válida | `#b9bdb5` cinza | `#5b615c` | Neutro |
| Texto principal / secundário / notas | `#1b2420` / `#47524c` / `#616b65` | `#e8ebe6` / `#b9c0ba` / `#8d968f` | — |

**Sem vermelho e verde.** O wireframe da SR1 usava laranja e verde (tarefa "Revisar laranja e
verde do wireframe atual"). O verde foi **substituído pelo azul**: laranja e verde se confundem
na deuteranopia e na protanopia, e azul e laranja não (seção 2). O guia de BI adapta o IBCS
pelo mesmo motivo: queda em azul e alta em laranja, no lugar de verde e vermelho.

## 2. Teste em simulador de daltonismo

`python docs/acessibilidade/medir_cores.py` simula deuteranopia, protanopia e tritanopia
(matrizes de Machado, Oliveira e Fernandes, 2009, severidade máxima) sobre a paleta do mapa e
mede a diferença perceptual (ΔE, CIELAB). Resultado em `acessibilidade/daltonismo.csv`;
imagem em `acessibilidade/paleta_daltonismo.png`.

| Visão | Rampa do IDO continua do claro para o escuro? | Menor ΔE entre faixas vizinhas | Menor ΔE entre EDL e qualquer faixa |
|---|---|---|---|
| Normal | sim | 12,9 | 98,6 |
| Deuteranopia | sim | 11,7 | 100,4 |
| Protanopia | sim | 12,6 | 89,2 |
| Tritanopia | sim | 12,6 | 83,1 |

ΔE acima de 10 é uma diferença clara à vista. Em todos os tipos de visão as quatro faixas
continuam em ordem e o azul da EDL nunca se confunde com o laranja.

![Paleta em cada tipo de visão](acessibilidade/paleta_daltonismo.png)

## 3. Contraste medido

Mesmo script, fórmula da WCAG 2.2: mínimo de 4,5:1 para texto e 3:1 para elementos gráficos.
Tabela completa em `acessibilidade/contraste.csv`.

| Elemento | Claro | Escuro | Mínimo |
|---|---|---|---|
| Texto principal | 15,5:1 | 14,5:1 | 4,5 |
| Texto secundário | 7,9:1 | 9,4:1 | 4,5 |
| Legendas e notas | 5,4:1 | 5,7:1 | 4,5 |
| Notas sobre o fundo da página | 5,1:1 | 6,0:1 | 4,5 |
| Número de alerta (pontos quentes) | 7,9:1 | 7,5:1 | 4,5 |
| Ponto de EDL sobre o bairro | 3,7:1 | 4,1:1 | 3 |
| Contorno de toda ovitrampa sobre o bairro | 6,8:1 | 8,1:1 | 3 |
| Contorno de foco do teclado | 4,3:1 | 7,0:1 | 3 |

**O que a medição corrigiu (20/11/2026):**

- As notas sobre o fundo tinham 4,36:1 no tema claro. O cinza das notas passou de `#6b756f`
  para `#616b65` (5,05:1).
- O **preenchimento** das duas faixas mais claras do IDO tem só 1,9:1 e 2,7:1 contra o bairro
  no tema claro, e o ponto quente tem 1,85:1 no tema escuro. Toda rampa sequencial tem uma
  ponta parecida com o fundo, então a correção não foi mudar a rampa: **toda ovitrampa ganhou
  um contorno** na cor do texto secundário, com 6,8:1 e 8,1:1. O ponto é sempre visível; a
  faixa do IDO é lida pela cor e confirmada pela dica de ferramenta.

## 4. Nenhuma informação só pela cor

| Informação | Cor | Segundo canal |
|---|---|---|
| Faixa do IDO de cada ovitrampa | Luminosidade do laranja | Texto "Faixa do IDO" na dica; legenda com os limites em número |
| Ponto quente sem EDL (prioridade) | Laranja escuro | **Contorno grosso** e ponto maior; lista "Onde instalar primeiro" com a contagem |
| Cobertura desconhecida | — | Contorno cinza grosso; texto na dica |
| Lacuna de cobertura (sem EDL no alcance) | — | **Ausência do círculo** de alcance; contagem no cartão "pontos quentes sem EDL" |
| Ano atual na série do IDO | Azul | Linha mais grossa e **rótulo do ano** na ponta |
| Mês incompleto | — | **Ponto vazado** e linha tracejada |
| Efeito por raio | — | Posição em relação ao zero desenhado; valor no título |
| Bairro clicado no ranking | — | O mapa aproxima e aparece o botão "Ver o Recife inteiro" |

## 5. Tarefa analítica, marca e canal de cada gráfico do app

Justificativa pela hierarquia de Cleveland e McGill (1984): posição em escala comum > posição em
escalas não alinhadas > comprimento > ângulo e área > volume, cor e densidade. As variáveis
da decisão vão nos canais mais precisos; cor e área ficam para contexto.

| Tela · gráfico | Tarefa analítica | Marca | Canal principal | Por que esse canal |
|---|---|---|---|---|
| Painel · IDO por mês, um traço por ano | Comparar o mesmo mês entre anos | Linha e ponto | Posição vertical em escala comum | O canal mais preciso; sobrepor anos põe o mesmo mês na mesma posição |
| Painel · atraso por distrito | Comparar valores entre categorias | Barra horizontal | Comprimento a partir do zero, com linha de referência em 15 dias | Comprimento com origem comum; a linha é o critério de decisão |
| Painel · bairros com maior IDO | Ranquear | Tabela ordenada | Posição na ordem e número escrito | Dez itens com valor exato a ler: tabela é mais precisa que gráfico |
| Mapa · ovitrampas e EDLs | Localizar concentrações e lacunas | Ponto e área | Posição geográfica; luminosidade para o IDO | A pergunta é "onde"; luminosidade ordena sem legenda arbitrária |
| Mapa · onde instalar primeiro | Ranquear | Barra horizontal | Comprimento | Comparar a contagem de pontos quentes entre bairros |
| Eficácia · efeito por data de instalação | Comparar com o zero | Barra divergente | Comprimento a partir do zero | O zero é a pergunta ("houve efeito?") |
| Eficácia · efeito por raio | Comparar estimativas e incerteza | Ponto e segmento | Posição horizontal em escala comum | Intervalos lado a lado mostram se se sobrepõem ao zero e entre si |
| Qualidade · caminho do dado | Entender uma sequência | Lista numerada | Ordem | Etapas, não quantidades |

As fichas dos 7 gráficos do relatório Quarto e dos 4 do notebook ficam junto de cada gráfico,
em `reports/relatorio-eda.qmd` e `notebooks/serie_ovitrampas.ipynb`.

## 6. Títulos que enunciam a conclusão

Nenhum título descreve só o eixo. Os títulos do app são **calculados** a cada execução, então
continuam verdadeiros quando os dados mudam. Exemplos da execução de 20/11/2026:

- "Em jun/26, o IDO ficou 21% abaixo de jun/25 (220 contra 279)"
- "DS V, DS VII, DS VIII passam de um ciclo entre coleta e digitação"
- "O IDO caiu mais perto da EDL em 10 das 18 datas de instalação"
- "O efeito não cresce perto da estação: +6,9% a 250 m, −5,5% a 500 m"

No relatório, cada título foi conferido contra o número do texto logo abaixo. A conferência
corrigiu quatro títulos que não se sustentavam (registrado em `REGISTRO-IA.md`).

## 7. Navegação por teclado

Percurso testado sem mouse (Tab, Shift+Tab, Enter, setas):

1. As cinco abas são links; Enter troca de tela e o endereço muda (`#mapa`).
2. Cada tela e cada tabela com rolagem recebe foco (`tabindex="0"`) e rola pelas setas.
3. No mapa: seletor de distrito, controle deslizante do raio (setas mudam 50 m), as quatro
   caixas de camada, os botões do ranking (Enter aproxima o mapa no bairro) e o botão "Ver o
   Recife inteiro".
4. Todo elemento focado tem contorno visível (`--focus`, 4,3:1 e 7,0:1).

Limitação: os pontos do mapa não recebem foco um a um (são 2.639). A mesma informação está
acessível pelo teclado no ranking e nas tabelas do Painel.

## 8. Auditoria automática (axe-core e Lighthouse)

`cd tests/web && npm install && node auditar_acessibilidade.js` roda o axe-core com as regras
WCAG 2.0, 2.1 e 2.2 (A e AA) nas cinco telas, nos dois temas, e o Lighthouse (categoria
acessibilidade) nas cinco telas. Os relatórios ficam em `docs/acessibilidade/`:
`resumo.md`, `axe.json` e `lighthouse-<tela>.html`.

Na primeira rodada, as duas ferramentas acharam cinco problemas, todos corrigidos:
idioma da página não declarado, mapa em SVG sem nome acessível, regiões com rolagem que não
recebiam foco, contraste baixo num texto da aba Qualidade e títulos pulando de nível (h1 para
h3). O resultado final está em `acessibilidade/resumo.md`.

Ferramentas automáticas pegam só parte dos problemas. O teste com usuário da GEVACZ (roteiro
em `docs/validacao/`) é o que fecha o épico.

## 9. App Streamlit (versão final)

Com o app migrado para o Streamlit, a mesma auditoria foi refeita nele. Com o app no ar
(`streamlit run streamlit_app.py`), `cd tests/web && node auditar_streamlit.js` entra pelos
três botões do modo visitante (gestor, gerente do DS VI, agente de Boa Viagem; a tela Usuários
só existe para quem tem conta), abre cada tela do menu e roda o axe-core com as regras
WCAG 2.0, 2.1 e 2.2 (A e AA). Para auditar o app publicado:
`MIRAVEC_URL=https://...streamlit.app node auditar_streamlit.js`. O relatório fica em
`docs/acessibilidade/streamlit/` (`resumo.md` e `axe.json`), e o script sai com erro se
houver violação séria ou crítica.

Resultado final: **30 telas, nenhuma violação**. Rodado sobre o `data/processed/miravec.sqlite`
gerado pelo pipeline (a antiga cópia pública foi removida do Git por LGPD; no Streamlit
Community Cloud o banco é gerado sob demanda a partir do Neon via `src/app/preparo.py`).

As rodadas anteriores acharam três problemas de contraste, todos corrigidos:

| Onde | Antes | Correção | Depois |
|---|---|---|---|
| Botão principal (texto branco sobre o azul da EDL) | 3,6:1 | fundo do botão escurecido para `#2B6FCB` (CSS em `_estilo_global`, `miravec_app.py`) | 4,95:1 |
| Código no meio do texto | 4,3:1 | `codeTextColor = "#6FAE92"` em `.streamlit/config.toml` | 6,8:1 |
| Código dentro de legenda (o Streamlit apaga a legenda com opacidade 0,6) | 3,2:1 | cor mais clara só nesse caso, `#B5E0CC` | 5,1:1 |

O azul da EDL (`#3987E5`) continua como cor principal do tema porque também pinta texto sobre o
fundo escuro (o valor do controle deslizante, 5,0:1). Nenhum azul passa nos dois papéis ao
mesmo tempo, por isso só o fundo do botão foi escurecido.

Continuam fora do alcance do axe: o mapa (desenhado em WebGL pelo pydeck, sem elementos para
inspecionar) e a navegação por teclado, que segue os componentes padrão do Streamlit. A
informação do mapa também está nas tabelas de Onde instalar e Distância e ovos.
