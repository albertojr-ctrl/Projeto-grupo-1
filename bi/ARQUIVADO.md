# Power BI: arquivado em 28/11/2026

O grupo decidiu deixar de lado o dashboard em Power BI. O produto passa a ser o app com login
(`app/`, ver `docs/app.md`), e a análise escrita fica no relatório Quarto.

**Por quê:** o Power BI Desktop só roda no Windows, pede instalação e não dá login por perfil
sem publicar no serviço da Microsoft. O app com login atende o que a GEVACZ precisa no dia a
dia (cada perfil vê o seu recorte) e roda em qualquer navegador quando hospedado.

**O que fica nesta pasta, como histórico:** as medidas DAX (`medidas.dax`), o gerador do
projeto PBIP (`gerar_pbip.py`), o guia (`GUIA-POWERBI.md`) e o tema. As tabelas em formato
estrela eram geradas pelo pipeline em R (`R/09_bi.R`), removido quando o pipeline passou a
ser em Python (28/11/2026). A única que o app usava, `pontos_mapa`, continua sendo gerada
(tabela no `miravec.sqlite` e `data/processed/pontos_mapa.csv`). Para reativar o Power BI é
preciso gerar de novo o calendário e as dimensões (o desenho está em `GUIA-POWERBI.md`).
O atalho `abrir_dashboard.bat` está nesta pasta.

**Impacto no backlog:** o épico "Dashboard de BI" do Notion fica sem entrega ativa. Se a
disciplina de Análise e Visualização de Dados exigir a camada de BI com DAX, combine com o
professor antes do SR2; tudo para reativar está aqui.
