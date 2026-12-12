# Documentação do MIRAVEC

Por onde começar, conforme o que você quer.

| Quero... | Leia |
|---|---|
| Entender o projeto em 5 minutos | [../README.md](../README.md) |
| Rodar o projeto | [COMO-EXECUTAR.md](COMO-EXECUTAR.md) |
| Ver como as peças se ligam (ETL, Neon, pipeline, app, MCP) | [arquitetura.md](arquitetura.md) |
| Entender a Camada 1 de ETL (Prefect, MongoDB, PySpark e Neon) | [../src/etl/README.md](../src/etl/README.md) |
| Entender cada etapa do pipeline, cada regra e as fontes externas | [pipeline.md](pipeline.md) |
| Entender o app com login, os perfis e a segurança | [app.md](app.md) |
| Entender o servidor MCP (FastMCP) e o Assistente IA (DeepSeek) | [mcp-agente.md](mcp-agente.md) |
| Saber o que significa cada coluna e cada tabela | [dicionario-de-dados.md](dicionario-de-dados.md) |
| Saber por que um dado foi tratado de tal jeito | [DECISOES-DE-LIMPEZA.md](DECISOES-DE-LIMPEZA.md) |
| Ver o que foi feito com IA e como cada resultado foi conferido | [REGISTRO-IA.md](REGISTRO-IA.md) |
| Consultar o roteiro técnico da apresentação (SR2) | [roteiro-slides-sr2.md](roteiro-slides-sr2.md) |
| Mudar o código sem quebrar nada; o que não vai para o git | [repositorio.md](repositorio.md) |
| Saber o que vem depois (publicar, login por e-mail, chuva por bairro, LGPD) | [roadmap.md](roadmap.md) |
| Ver a acessibilidade medida (contraste, daltonismo, auditoria) | [acessibilidade.md](acessibilidade.md) |
| Ler o relatório completo de racionalização do Projeto Final | [racionalizacao.md](racionalizacao.md) · [PDF compilado](../reports/racionalizacao-final.pdf) |
| Aplicar o teste com usuário da GEVACZ | [validacao/roteiro-teste-gevacz.md](validacao/roteiro-teste-gevacz.md) |

## Glossário

| Termo | Significado |
|---|---|
| **GEVACZ** | Gerência de Vigilância Ambiental e Controle de Zoonoses do Recife |
| **Ovitrampa (OVT)** | Armadilha com uma palheta onde o *Aedes* põe ovos; contada a cada ciclo |
| **Ciclo** | Período de cerca de 15 dias entre duas coletas; 24 por ano |
| **DS** | Distrito sanitário (I a VIII) |
| **IPO** | Índice de positividade de ovitrampa: positivas ÷ examinadas × 100 |
| **IDO** | Índice de densidade de ovos: ovos ÷ positivas |
| **EDL** | Estação disseminadora de larvicida (piriproxifeno) |
| **Ponto quente** | Ovitrampa no quartil mais alto do IDO nos últimos 90 dias |
| **Prioridade** | Ponto quente sem EDL a até 500 m |
| **Neon** | Postgres na nuvem onde o ETL e o pipeline guardam os dados |
| **Diferença em diferenças (DiD)** | Compara a variação perto da EDL com a variação longe dela, no mesmo período |
| **Placebo** | A mesma conta num período sem EDL, que deveria dar zero |
| **Semana epidemiológica** | Domingo a sábado; é a unidade dos casos do InfoDengue |
| **Mapa de calor** | Grade de células de 500 m com o IDO das armadilhas de dentro (3 ou mais) |
