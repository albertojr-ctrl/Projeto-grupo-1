# executar_pipeline.R ---------------------------------------------------
# Ponto de entrada do pipeline MIRAVEC.
#
# Uso, a partir da raiz do repositorio:
#   Rscript executar_pipeline.R
#
# Le as planilhas de data/raw/, trata, calcula os indices e o
# cruzamento espacial, e escreve os resultados em data/processed/.
# Todos os caminhos sao relativos a raiz: o repositorio roda em qualquer
# maquina apos um clone limpo.
#
# Pelo terminal, se nenhuma planilha e nenhum arquivo de codigo mudou desde
# a ultima execucao (SHA-256 igual), o pipeline avisa e para. Para rodar
# mesmo assim:
#   Rscript executar_pipeline.R --forcar
#
# Cada execucao grava um log em logs/ e carrega o resultado no banco
# data/processed/miravec.sqlite.

suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
})

for (arquivo in c("utils.R", "00_neon.R", "01_ingestao.R", "02_indices.R",
                  "03_cobertura.R", "04_diagnostico.R", "05_mapa.R",
                  "06_eficacia.R", "07_app.R", "08_carga.R", "09_bi.R")) {
  source(file.path("R", arquivo))
}

DIR_SAIDA <- file.path("data", "processed")
dir.create(DIR_SAIDA, showWarnings = FALSE, recursive = TRUE)
dir.create(DIR_LOGS, showWarnings = FALSE)
args <- commandArgs(trailingOnly = TRUE)
forcar <- "--forcar" %in% args

# Fonte das leituras e do georreferenciamento:
#   --fonte neon       le do banco Neon (DATABASE_URL em .env.local); erro se falhar
#   --fonte planilhas  le as planilhas de data/raw/
#   (nada)             Neon se houver DATABASE_URL; se a conexao falhar, avisa
#                      e usa as planilhas, para o app nunca ficar sem gerar
i_fonte <- match("--fonte", args)
fonte_pedida <- if (!is.na(i_fonte)) args[i_fonte + 1] else
  sub("^--fonte=", "", grep("^--fonte=", args, value = TRUE)[1])
if (!is.na(fonte_pedida) && !fonte_pedida %in% c("neon", "planilhas")) {
  stop("--fonte deve ser neon ou planilhas", call. = FALSE)
}

# Log: tudo o que aparece na tela vai tambem para logs/pipeline_<data>.log.
# Pelo terminal, avisos e erros entram no log com a hora em que aconteceram.
arq_log <- file.path(DIR_LOGS, paste0("pipeline_", format(Sys.time(), "%Y%m%d_%H%M%S"), ".log"))
sink(arq_log, split = TRUE)
if (sys.nframe() == 0) {
  globalCallingHandlers(
    warning = function(w) {
      cat("[", format(Sys.time(), "%H:%M:%S"), "] AVISO: ", conditionMessage(w), "\n", sep = "")
      invokeRestart("muffleWarning")
    },
    error = function(e) {
      cat("[", format(Sys.time(), "%H:%M:%S"), "] ERRO: ", conditionMessage(e), "\n", sep = "")
    }
  )
}

# Extracao do Neon antes da impressao digital: o SHA-256 dos dados que
# vieram do banco entra na conta de "nada mudou".
neon <- NULL
quer_neon <- if (is.na(fonte_pedida)) nzchar(url_do_banco()) else fonte_pedida == "neon"
if (quer_neon) {
  neon <- if (is.na(fonte_pedida)) {
    tryCatch(extrair_neon(), error = function(e) {
      cat("[", format(Sys.time(), "%H:%M:%S"), "] AVISO: Neon indisponivel (", conditionMessage(e),
          "). Usando as planilhas de data/raw/.\n", sep = "")
      NULL
    })
  } else extrair_neon()
}
fonte <- if (is.null(neon)) "planilhas" else "neon"

# Impressao digital das fontes e do codigo.
digital <- bind_rows(impressao_digital(), neon$digital)
if (!forcar && !interactive() && nada_mudou(digital)) {
  cat("Nem os dados (planilhas e Neon) nem o codigo mudaram desde a ultima execucao.\n",
      "O app em data/processed/miravec_app.html continua valido.\n",
      "Para rodar mesmo assim: Rscript executar_pipeline.R --forcar\n", sep = "")
  sink()
  unlink(arq_log)
  quit(status = 0)
}

inicio <- Sys.time()
cat(strrep("=", 62), "\n")
cat("MIRAVEC - pipeline de preparacao\n")
cat(format(inicio, "%d/%m/%Y %H:%M:%S"), "\n")
cat(strrep("=", 62), "\n\n")


# 1. Ingestao -----------------------------------------------------------
# Leituras e georreferenciamento: do Neon ou das planilhas (2026 na planilha
# geral; 2024 e 2025 nas planilhas antigas por distrito). O cadastro de EDL
# vem sempre de data/raw/.
log_etapa("fonte das leituras: ", if (fonte == "neon")
  paste0("Neon, ", neon$origem$servidor) else "planilhas de data/raw/")
if (fonte == "neon") {
  leituras_2026 <- neon$leituras_2026
  leituras_hist <- neon$leituras_hist
  geo <- neon$geo
} else {
  leituras_2026 <- ler_leituras() |> mutate(fonte = "PLANILHA GERAL OVT 2026")
  leituras_hist <- ler_leituras_historicas()
  geo <- ler_georreferencia()
}
leituras <- bind_rows(
  leituras_2026 |> mutate(dt_coleta_original = dt_coleta,
                          regra_data = if_else(is.na(dt_coleta), "sem data", "original")),
  leituras_hist
) |>
  limpar_contagens()
# O que o leitor das planilhas antigas corrigiu vai para a aba Qualidade.
historico <- list(
  por_ano = as.list(table(leituras$ano)),
  datas_corrigidas = sum(leituras$regra_data == "ano corrigido pelo ciclo"),
  datas_descartadas = sum(leituras$regra_data == "descartada: longe do ciclo"),
  duplicadas = if (is.null(attr(leituras_hist, "duplicadas_removidas"))) 0L else attr(leituras_hist, "duplicadas_removidas"),
  ds2_barra = sum(str_detect(leituras_hist$id_ovt_cru, "/")),
  contagens_descartadas = sum(!is.na(leituras$regra_ovos))
)
log_etapa("leituras por ano: ", paste(names(table(leituras$ano)), table(leituras$ano),
                                     sep = " = ", collapse = "; "))
pontos_edl <- ler_pontos_edl()

# Os diagnosticos ficam guardados: alem do log, vao para a aba Qualidade do app.
diag <- list(
  leituras = diagnosticar_leituras(leituras),
  juncao   = diagnosticar_juncao(leituras, geo)
)
imprimir_bloco("Base de leituras",      diag$leituras)
imprimir_bloco("Juncao com o georreferenciamento", diag$juncao)
diag$espacial <- diagnosticar_espacial(geo, pontos_edl)
diag$historico <- historico
diag$origem <- if (fonte == "neon") neon$origem else
  list(fonte = "planilhas", servidor = NA, extraido_em = format(Sys.time(), "%Y-%m-%d %H:%M:%S"))
imprimir_bloco("Qualidade espacial",    diag$espacial)


# 2. Dado tidy ----------------------------------------------------------
# Uma observacao por linha: uma armadilha, num ciclo, com sua coordenada.
log_etapa("montando a base tidy")

leituras <- classificar_leituras(leituras)
tidy <- leituras |> left_join(select(geo, id_ovt, lat, lon), by = "id_ovt")


# 3. Indices ------------------------------------------------------------
log_etapa("calculando indices")

indices_ciclo_ds <- calcular_indices(tidy, ano, ciclo, ds)
indices_bairro   <- calcular_indices(tidy, bairro)
indices_mes      <- serie_mensal(tidy)

imprimir_bloco(
  "Indices por mes de coleta",
  indices_mes |> mutate(ipo = round(ipo, 1), ido = round(ido, 1))
)


# 4. Latencia -----------------------------------------------------------
log_etapa("medindo a latencia do processo")

latencia <- calcular_latencia(tidy)
imprimir_bloco("Latencia em dias", resumir_latencia(latencia))


# 5. Cobertura ----------------------------------------------------------
log_etapa("cruzando ovitrampas com estacoes disseminadoras")

armadilhas <- tidy |>
  filter(!is.na(lat)) |>
  group_by(id_ovt) |>
  summarise(
    ds = first(ds), bairro = first(bairro),
    lat = first(lat), lon = first(lon),
    .groups = "drop"
  )

confianca <- confiabilidade_por_ds(pontos_edl)
cobertura <- armadilhas |>
  distancia_ate_edl(pontos_edl) |>
  classificar_cobertura(pontos_edl)

imprimir_bloco("Confiabilidade do cruzamento por distrito", confianca)
imprimir_bloco("Cobertura por distrito", resumo_cobertura(cobertura))
imprimir_bloco(
  "Bairros sem nenhuma EDL no raio",
  candidatos_a_lacuna(cobertura, indices_bairro)
)


# 6. Verificacoes -------------------------------------------------------
diag$verificacoes <- verificar(leituras, geo, pontos_edl)
imprimir_bloco("Verificacoes", diag$verificacoes)


# 7. Saida --------------------------------------------------------------
log_etapa("gravando em ", DIR_SAIDA)

write_csv(tidy,             file.path(DIR_SAIDA, "leituras_tidy.csv"))
write_csv(cobertura,        file.path(DIR_SAIDA, "cobertura_armadilhas.csv"))
write_csv(pontos_edl,       file.path(DIR_SAIDA, "pontos_edl.csv"))
write_csv(indices_ciclo_ds, file.path(DIR_SAIDA, "indices_ciclo_ds.csv"))
write_csv(indices_bairro,   file.path(DIR_SAIDA, "indices_bairro.csv"))
write_csv(indices_mes,      file.path(DIR_SAIDA, "indices_mes.csv"))
write_csv(confianca,        file.path(DIR_SAIDA, "confiabilidade_ds.csv"))

write_csv(pontos_edl |> filter(status == "ativa", is.na(lat) | is.na(data_instalacao)) |>
            transmute(id_edl, ds, nome_pe, logradouro, bairro, qt_edl,
                      falta = paste0(if_else(is.na(lat), "coordenada; ", ""),
                                     if_else(is.na(data_instalacao), "data de instalacao", ""))),
          file.path(DIR_SAIDA, "pendencias_edl.csv"))


# 8. Mapa ---------------------------------------------------------------
log_etapa("gerando o mapa de cobertura")

mapa <- gerar_mapa(tidy, cobertura, pontos_edl, DIR_SAIDA)
imprimir_bloco(
  paste0("Mapa: coletas de ", mapa$meta$janela[1], " a ", mapa$meta$janela[2],
         ", raio de ", mapa$meta$raio_m, " m"),
  tibble::tibble(
    item = c("armadilhas no mapa", "cobertas (%)", "corte do ponto quente (IDO)",
             "pontos quentes descobertos"),
    valor = c(mapa$meta$ovitrampas, mapa$meta$pct_ovt_coberta,
              mapa$meta$corte_ido_quente, mapa$meta$pontos_prioridade)
  )
)
imprimir_bloco("Onde instalar primeiro (10 bairros)",
               head(select(mapa$ranking, posicao, bairro, ds,
                           pontos_quentes_descobertos, ido, pct_coberta), 10))
log_etapa("pagina do mapa: ", mapa$pagina)

# 9. Eficacia das EDLs -------------------------------------------------
log_etapa("medindo a eficacia das EDLs (diferenca-em-diferencas)")

eficacia <- analisar_eficacia(tidy, cobertura, pontos_edl, DIR_SAIDA)
imprimir_bloco(
  "Eficacia por data de instalacao",
  eficacia$coortes |>
    transmute(coorte, armadilhas_tratadas,
              tratadas = scales_pct(variacao_tratadas),
              controle = scales_pct(variacao_controle),
              efeito = scales_pct(efeito_ido))
)
imprimir_bloco(
  "Sensibilidade ao raio (o efeito deveria crescer perto da EDL)",
  eficacia$sensibilidade |>
    transmute(raio_m, armadilhas_tratadas, armadilhas_controle,
              efeito = scales_pct(efeito_ido),
              ic95 = paste0("[", scales_pct(ic95_inf), ", ", scales_pct(ic95_sup), "]"))
)
log_etapa("conclusao: ", eficacia$resumo$conclusao,
          if (!eficacia$resumo$efeito_cresce_perto_da_edl)
            "; o efeito NAO cresce perto da EDL" else "")

# 10. App ---------------------------------------------------------------
app <- gerar_app(tidy, cobertura, pontos_edl, mapa, eficacia, DIR_SAIDA, diag)
log_etapa("app MIRAVEC pronto: ", app)

# 11. Modelo estrela para o BI ----------------------------------------
imprimir_bloco("Modelo estrela para o Power BI (data/processed/bi/)",
               { linhas_bi <- gerar_modelo_bi(tidy, cobertura, pontos_edl, eficacia, diag)
                 tibble::tibble(tabela = names(linhas_bi), linhas = unname(linhas_bi)) })

# 12. Auditoria e carga no banco ---------------------------------------
log_etapa("gravando auditoria e carregando o banco SQLite")
auditoria <- tabelas_auditoria(leituras, geo, pontos_edl)
imprimir_bloco("Auditoria: valores alterados pelo tratamento",
               tibble::tibble(tabela = names(auditoria),
                              linhas = gravar_auditoria(auditoria)))
banco <- gravar_banco(
  c(list(leituras = tidy, armadilhas = select(geo, -lat_texto, -lon_texto),
         pontos_edl = pontos_edl, cobertura = cobertura,
         indices_ciclo_ds = indices_ciclo_ds, indices_bairro = indices_bairro,
         indices_mes = indices_mes, prioridade_bairros = mapa$ranking,
         eficacia_coortes = eficacia$coortes, eficacia_sensibilidade = eficacia$sensibilidade,
         eficacia_resumo = eficacia$resumo, verificacoes = diag$verificacoes),
    setNames(auditoria, paste0("auditoria_", names(auditoria)))),
  digital, inicio, fonte
)
imprimir_bloco(paste0("Banco: ", ARQ_BANCO), banco)
# O manifesto so e gravado quando todas as verificacoes passaram: uma
# execucao com problema nunca vira a referencia de "nada mudou".
if (all(diag$verificacoes$resultado == "passou")) write_csv(digital, ARQ_MANIFESTO)

cat("\n", strrep("=", 62), "\n", sep = "")
cat("concluido em ",
    round(as.numeric(difftime(Sys.time(), inicio, units = "secs")), 1),
    " s\n", sep = "")
cat(strrep("=", 62), "\n")
cat("log desta execucao: ", arq_log, "\n", sep = "")
sink()
