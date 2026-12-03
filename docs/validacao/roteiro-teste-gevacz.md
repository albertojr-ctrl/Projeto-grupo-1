# Validação com usuário real da GEVACZ: roteiro e fichas

Instrumento do épico "Validação com usuário real da GEVACZ" do backlog. Ele cobre as três
partes do épico:

- o teste de cinco segundos por tela;
- o reconhecimento da área prioritária sem explicação;
- a conversão de cada achado em correção ou em rejeição justificada.

**Quem aplica:** dois integrantes do grupo, um conduz e outro anota. **Com quem:** pelo menos
uma pessoa da GEVACZ que decide ou analisa (gestor da vigilância, analista do PSA ou
supervisor de distrito). Se não for possível, registre com quem foi. Um colega da turma
simulando o usuário é revisão por pares, não validação, e precisa ser escrito assim no
resultado. **Tempo:** cerca de 25 minutos.

**Material:** o app aberto no notebook (`miravec_app.html`, com internet para o mapa), este
roteiro impresso ou aberto noutra tela, um cronômetro e as fichas da seção 5.

---

## 1. Antes de começar (2 minutos)

Leia para o participante, sem acrescentar nada:

> "Vamos mostrar algumas telas de um painel sobre ovitrampas e estações disseminadoras. Não
> estamos testando você, estamos testando o painel: se algo não ficar claro, o problema é
> nosso. Vou mostrar cada tela por cinco segundos e depois tirar da frente. Pode falar o que
> vier à cabeça."

**Não explique** o que é o MIRAVEC, o que significam as cores nem o que é IDO. A explicação
vem só no fim.

Anote: nome ou cargo (pode ser só o cargo), distrito ou setor, há quanto tempo trabalha com
ovitrampas, e se usa computador ou celular no trabalho.

## 2. Teste de cinco segundos, tela por tela (10 minutos)

Para cada tela: mostre por **5 segundos cronometrados**, vire a tela e faça as duas perguntas.
Anote a resposta **com as palavras do participante**.

| Tela | Como abrir | Pergunta 1 | Pergunta 2 | Mensagem esperada |
|---|---|---|---|---|
| Painel | `#painel` | "Do que é esta tela?" | "Qual é a principal informação que ela dá?" | O IDO deste mês comparado com o mesmo mês do ano passado |
| Mapa de cobertura | `#mapa` | idem | idem | Onde há ovitrampa com muito ovo e sem EDL por perto |
| Eficácia das EDLs | `#eficacia` | idem | idem | Ainda não dá para dizer que as EDLs reduziram os ovos |
| Cadastro de EDLs | `#cadastro` | idem | idem | A lista unificada de estações, com data e coordenada |
| Qualidade dos dados | `#qualidade` | idem | idem | De onde vem o dado e o que foi corrigido |

**Critério do backlog:** o leitor identifica a mensagem de cada tela em até cinco segundos.
Marque **acertou** (disse a mensagem esperada com outras palavras), **parcial** (acertou o
tema, não a mensagem) ou **não** (outra coisa ou "não sei").

## 3. Reconhecer a área prioritária sem explicação (5 minutos)

Abra o **Mapa de cobertura** no Recife inteiro e deixe o participante olhar o tempo que
quiser, sem ajuda.

1. "Se você tivesse **10 estações novas** para instalar amanhã, em que bairro ou região
   colocaria?" Anote a resposta e **onde ele olhou primeiro**: o mapa, o ranking "Onde
   instalar primeiro" ou a legenda.
2. "Por que ali?" Anote se ele citou o ponto escuro com contorno grosso, a falta de círculo
   azul ou o número do ranking.
3. Compare com o primeiro do ranking na execução do dia (em 20/11/2026: **Boa Viagem**, 23
   pontos quentes sem EDL por perto). Marque **reconheceu** (o mesmo bairro, ou um dos três
   primeiros do ranking), **outro critério** (escolheu por conhecimento próprio; anote qual) ou
   **não reconheceu**.

Se ele escolher por conhecimento de campo e discordar do ranking, isso é um achado valioso,
não um erro do participante: anote o motivo.

## 4. Tarefas curtas (5 minutos)

| # | Tarefa | Resposta certa (execução de 20/11/2026) | Tempo | Conseguiu? |
|---|---|---|---|---|
| T1 | "Qual distrito demora mais para digitar a ficha?" | DS V ou DS VII (18 dias de mediana) | | |
| T2 | "Mostre só o DS VI no mapa. Quantas ovitrampas estão longe de qualquer EDL?" | ler o cartão de cobertura e os pontos quentes do DS VI | | |
| T3 | "As estações instaladas já fizeram efeito?" | "Ainda não dá para dizer" (aba Eficácia) | | |
| T4 | "Esse local de EDL tem data de instalação?" (escolha um no Cadastro) | ler a coluna Instalação | | |

## 5. Fichas de registro

### 5.1 Participante

| Campo | Resposta |
|---|---|
| Data e local | |
| Cargo ou função | |
| Distrito ou setor | |
| Tempo com ovitrampas | |
| Usuário real da GEVACZ ou colega simulando? | |
| Quem conduziu / quem anotou | |

### 5.2 Teste de cinco segundos

| Tela | O que disse (palavras dele) | Acertou / parcial / não |
|---|---|---|
| Painel | | |
| Mapa de cobertura | | |
| Eficácia das EDLs | | |
| Cadastro de EDLs | | |
| Qualidade dos dados | | |

### 5.3 Área prioritária

| Pergunta | Resposta |
|---|---|
| Onde instalaria 10 EDLs novas | |
| Onde olhou primeiro | |
| Por quê | |
| Reconheceu / outro critério / não | |

## 6. Achados e correções

Depois da sessão, o grupo preenche uma linha por achado. **Todo achado termina numa correção
ou numa rejeição justificada**, que é o critério do backlog.

| # | Achado (o que aconteceu, em que tela) | Gravidade (impede / atrasa / incomoda) | Decisão | Correção feita ou motivo da rejeição | Onde (arquivo ou commit) |
|---|---|---|---|---|---|
| 1 | | | corrigir / rejeitar | | |
| 2 | | | | | |
| 3 | | | | | |

Gravidade: **impede** quando o participante não chegou à resposta; **atrasa** quando chegou,
mas com ajuda ou depois de muito tempo; **incomoda** quando chegou sozinho, mas comentou.

## 7. Depois do teste

1. Some os resultados: telas com mensagem identificada em 5 segundos (de 5); área prioritária
   reconhecida (sim ou não); tarefas concluídas (de 4).
2. Corrija o que for **impede** antes do SR2 (05/12).
3. Registre em `docs/REGISTRO-IA.md`, se a correção usar IA, e cite este teste no README e no deck.
4. Guarde as fichas preenchidas nesta pasta (`docs/validacao/teste-<data>.md`).
