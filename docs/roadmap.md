# Próximos passos

O que falta para o MIRAVEC deixar de ser um protótipo local e virar um sistema que a GEVACZ
usa no dia a dia. Ordem sugerida, com o desenho de cada passo, para quem for implementar
(pessoa ou assistente de IA) começar daqui.

---

## Fase 1. Publicar o app (prioridade para o SR2)

**Objetivo:** um endereço na internet em que qualquer pessoa autorizada entra, sem instalar
nada.

| Opção | Custo | Prós | Contras |
|---|---|---|---|
| Streamlit Community Cloud | grátis | Liga direto no GitHub; segredos (`DATABASE_URL`) num painel | Repositório público ou conta paga; o app dorme sem uso |
| Render ou Railway | grátis a ~US$ 7/mês | Domínio próprio; não depende do Streamlit | Configurar o serviço |
| Neon Functions | do plano Neon | Tudo no mesmo lugar do banco | Exige reescrever o app em Node |

**Passos:**

1. **Feito:** hospedado, o app gera o SQLite do pipeline a partir do Neon na primeira visita
   (`src/app/preparo.py`; passo a passo em `docs/COMO-EXECUTAR.md`, Parte 4). Falta evitar
   os minutos de espera depois de cada reinício: acrescentar ao pipeline uma etapa que grava
   as tabelas tratadas e analíticas no Neon (schema `miravec_saida`), e trocar `dados._ler`
   para ler de lá quando houver `DATABASE_URL`.
2. Rodar o pipeline por agendamento (GitHub Actions, uma vez por dia) com o `DATABASE_URL`
   nos segredos do repositório. Até lá, o app publicado só vê dados novos do Neon depois de
   reiniciar.
3. Segredos nunca no repositório: `.env.local` local; no servidor, o painel de segredos.
4. Domínio: um subdomínio (ex.: `miravec.<dominio>`) apontado para o serviço.

## Fase 2. Login por código no e-mail

**Objetivo:** a pessoa digita o e-mail e recebe um código de 6 dígitos;
sem senha para esquecer.

**Desenho:**

1. Tabela `miravec_codigos (email, codigo_hash, expira_em, tentativas, usado)`.
2. Pedir código: gera 6 dígitos com `secrets`, guarda o **hash**, expira em 10 minutos, no
   máximo 3 pedidos por e-mail a cada 15 minutos.
3. Envio por um serviço de e-mail transacional (Resend, Brevo ou SendGrid têm plano gratuito;
   a chave fica nos segredos). Só envia para e-mail cadastrado pelo gestor; para os outros,
   mostra a mesma mensagem ("se o e-mail tiver acesso, o código chegou") e não envia.
4. Validar código: até 5 tentativas; depois, pedir outro.
5. Manter a senha como alternativa até o envio de e-mail estar confiável.
6. Sessão que sobrevive ao recarregar a página: cookie assinado com expiração (no Streamlit,
   `st.context.cookies` para ler e um componente para gravar), ou migrar o front para outra
   ferramenta.

**Alternativa:** Neon Auth (Better Auth gerenciado) já faz código por e-mail, sessão e
organizações, mas pede um front em JavaScript.

## Fase 3. Mais funções, como a operação real da GEVACZ

Hoje: gestor, gerente de distrito, agente de campo. O fluxo da ovitrampa tem mais gente:

| Função | Faz | Página nova |
|---|---|---|
| Supervisor de campo | Acompanha os agentes e resolve pendências | Andamento do ciclo por agente |
| Ponto de apoio | Recebe as palhetas que o agente traz | Recebimento (marcar chegada, com data e quem recebeu) |
| Laboratório | Conta os ovos | Contagem (substitui a digitação na planilha) |
| Consulta | Só lê os painéis | Visão geral sem ação |

Com recebimento e contagem dentro do app, o atraso de 15 dias (causa 1 do problema) cai,
porque o dado entra no momento da contagem, não semanas depois na digitação. É a mudança de
maior impacto no problema. Exige cuidado: o registro do app passa a ser o oficial, então
precisa de conferência (2ª contagem), histórico de alterações e acordo com a GEVACZ.

## Fase 4. Outras fontes de dados e mapas de calor (feito em 28/11/2026, falta a etapa seguinte)

**Feito** (`docs/pipeline.md`, etapa 7; `DECISOES-DE-LIMPEZA.md`, itens 42 e 43):

| Fonte | O que traz | Uso no MIRAVEC |
|---|---|---|
| InfoDengue | Casos de dengue, chikungunya e zika por semana no Recife | IDO × casos com defasagem de 0 a 8 semanas (página Contexto) |
| Open-Meteo | Chuva e temperatura diárias, histórico e previsão de 16 dias | Chuva × IDO; chuva prevista na semana |
| IBGE, Censo 2022 | População por bairro | Armadilhas e EDLs por 10 mil habitantes |
| INMET A301 | Chuva medida na estação do Recife | Conferir o Open-Meteo |
| Mapa de calor | Grade de 500 m com o IDO das armadilhas | Página Mapa do app |

**Próximos passos:**

1. Rodar `python -m pipeline.extracao.externas --neon` num computador com internet e conferir
   os números da página Contexto (o ambiente em que o código foi escrito não alcança as APIs).
2. Conferir com `contexto.conferir_chuva` se o Open-Meteo bate com o INMET A301 no Recife.
3. Chuva por bairro: a APAC tem postos pluviométricos mais densos, mas sem API aberta; pedir
   os dados à APAC ou usar o CEMADEN (pluviômetros automáticos).
4. Mapa por setor censitário (IBGE, malha e agregados por setor) em vez de bairro.
5. Trocar a grade quadrada por hexágonos H3 se for preciso cruzar com outra fonte que já use
   H3; o resto do pipeline não muda.

**Regras para trazer uma fonte nova** (mantêm o critério de Engenharia de Dados):

1. Extrator em `pipeline/extracao/externas.py` que guarda a resposta **bruta** em
   `data/raw/externas/<fonte>/` e no Neon (`miravec_externas`), com data e SHA-256.
2. O pipeline lê o que foi guardado, não a API, para ser reproduzível.
3. Leitor que recebe bytes, com uma resposta de exemplo em `tests/pipeline/fixtures/` e teste.
4. Fonte, licença e frequência em `docs/dicionario-de-dados.md`.

## Fase 5. Dados pessoais (LGPD)

A planilha tem endereço do imóvel onde fica a ovitrampa. Antes de publicar:

1. Endereço completo só para quem vai a campo (agente, supervisor) e só da sua área.
2. Para os demais, posição aproximada (centro do quarteirão) e sem número do imóvel.
3. Registrar quem acessou o quê (já existe `miravec_acessos`; acrescentar consultas).
4. Termo de uso aceito no primeiro acesso.

## Também falta

- Teste com usuário real da GEVACZ (roteiro pronto em `docs/validacao/`).
- Confirmar com a GEVACZ: fator ×100 do IDO, ovitrampa seca, código REC, raio de 500 m,
  significado de "envio ao distrito", datas de instalação que faltam (175 locais).
- Corrigir no ETL-GEVACZ os defeitos descritos nos itens 28 e 29 de `DECISOES-DE-LIMPEZA.md`.
- Atualizar o backlog no Notion com o app e o login.
