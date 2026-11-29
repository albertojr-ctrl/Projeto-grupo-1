# 08_carga.R ------------------------------------------------------------
# Rastreabilidade e carga.
#
#   impressao_digital()   SHA-256 de cada planilha, shapefile e arquivo de
#                         codigo. Se nada mudou desde a ultima execucao bem
#                         sucedida, o pipeline nao refaz o trabalho.
#   tabelas_auditoria()   uma linha para cada valor que o tratamento mudou:
#                         data de coleta, chave de armadilha, coordenada,
#                         local de EDL. Mostra o valor original, o tratado e
#                         a regra aplicada.
#   gravar_banco()        carrega tudo num banco SQLite (um arquivo so, sem
#                         servidor), substituindo as tabelas numa transacao.
#                         Cada execucao fica registrada na tabela execucoes.

suppressPackageStartupMessages({
  library(dplyr)
})

ARQ_BANCO     <- file.path("data", "processed", "miravec.sqlite")
ARQ_MANIFESTO <- file.path("data", "processed", "manifesto_fontes.csv")
DIR_AUDITORIA <- file.path("data", "processed", "auditoria")
DIR_LOGS      <- "logs"


#' SHA-256 das entradas e do codigo.
#'
#' O codigo entra na conta porque mudar uma regra muda o resultado tanto
#' quanto mudar uma planilha.
impressao_digital <- function() {
  brutos <- list.files(DIR_BRUTOS, recursive = TRUE, full.names = TRUE)
  brutos <- brutos[!grepl("README", basename(brutos), ignore.case = TRUE)]
  codigo <- c("executar_pipeline.R", list.files("R", "\\.R$", full.names = TRUE),
              list.files("web", "\\.html$", full.names = TRUE))
  arquivos <- enc2utf8(c(brutos, codigo))
  tibble::tibble(
    arquivo = arquivos,
    tipo = c(rep("dado", length(brutos)), rep("codigo", length(codigo))),
    bytes = file.size(arquivos),
    sha256 = unname(cli::hash_file_sha256(arquivos))
  )
}


#' TRUE se fontes e codigo sao identicos aos da ultima execucao bem
#' sucedida e as saidas ainda existem.
nada_mudou <- function(digital) {
  if (!file.exists(ARQ_MANIFESTO) || !file.exists(file.path(DIR_SAIDA, "miravec_app.html"))) {
    return(FALSE)
  }
  anterior <- readr::read_csv(ARQ_MANIFESTO, show_col_types = FALSE)
  identical(sort(paste(anterior$arquivo, anterior$sha256)),
            sort(paste(digital$arquivo, digital$sha256)))
}


#' Tabelas de auditoria: o que o tratamento mudou, valor a valor.
tabelas_auditoria <- function(leituras, geo, pontos_edl) {
  datas <- leituras |>
    filter(regra_data %in% c("ano corrigido pelo ciclo", "descartada: longe do ciclo")) |>
    transmute(fonte, ano, ciclo, id_ovt,
              valor_original = format(dt_coleta_original),
              valor_tratado = format(dt_coleta), regra = regra_data)

  chaves <- bind_rows(
    leituras |> distinct(fonte = "leituras", id_ovt_cru, id_ovt),
    geo |> distinct(fonte = "georreferenciamento", id_ovt_cru, id_ovt)
  ) |>
    filter(id_ovt_cru != id_ovt) |>
    distinct(fonte, id_ovt_cru, .keep_all = TRUE) |>
    transmute(fonte, valor_original = id_ovt_cru, valor_tratado = id_ovt,
              regra = if_else(grepl("/", valor_original), "barra removida (DS II)",
                              "espacos removidos, maiusculas"))

  # Coordenada: so entra o que nao era um decimal correto na origem.
  num <- function(x) suppressWarnings(as.numeric(x))
  coord <- geo |>
    mutate(igual = !is.na(lat) & !is.na(num(lat_texto)) & abs(num(lat_texto) - lat) < 1e-9 &
             !is.na(lon) & !is.na(num(lon_texto)) & abs(num(lon_texto) - lon) < 1e-9) |>
    filter(!igual, !(is.na(lat_texto) & is.na(lon_texto))) |>
    transmute(id_ovt, valor_original = paste(lat_texto, lon_texto, sep = " | "),
              valor_tratado = if_else(is.na(lat), NA_character_, sprintf("%.6f, %.6f", lat, lon)),
              regra = if_else(is.na(lat), "descartada: fora do Recife ou ilegivel",
                              "convertida para grau decimal"))

  edl <- pontos_edl |>
    filter(coord_fonte %in% "shapefile" | !is.na(data_instalacao) | status == "retirada") |>
    transmute(id_edl, ds, nome = nome_pe, status,
              coordenada = coord_fonte, nota_casamento = round(match_score, 2),
              anotacao_original, data_instalacao = format(data_instalacao),
              precisao_data = data_precisao)

  contagens <- leituras |>
    filter(!is.na(regra_ovos)) |>
    transmute(fonte, ano, ciclo, id_ovt, valor_original = format(n_ovos_original),
              valor_tratado = NA_character_, regra = regra_ovos)

  list(datas_coleta = datas, contagens_ovos = contagens, chaves_ovt = chaves,
       coordenadas_ovt = coord, edl = edl)
}


#' Grava as tabelas de auditoria em CSV.
gravar_auditoria <- function(auditoria) {
  dir.create(DIR_AUDITORIA, showWarnings = FALSE, recursive = TRUE)
  for (nome in names(auditoria)) {
    readr::write_csv(auditoria[[nome]], file.path(DIR_AUDITORIA, paste0(nome, ".csv")))
  }
  vapply(auditoria, nrow, integer(1))
}


#' Carga no SQLite.
#'
#' Todas as tabelas de resultado sao substituidas dentro de uma transacao:
#' se algo falhar no meio, o banco fica como estava. A tabela execucoes e
#' a tabela fontes so acumulam, e guardam o historico de cada carga.
gravar_banco <- function(tabelas, digital, inicio, fonte = "planilhas") {
  con <- DBI::dbConnect(RSQLite::SQLite(), ARQ_BANCO)
  on.exit(DBI::dbDisconnect(con), add = TRUE)
  id_execucao <- format(inicio, "%Y%m%d%H%M%S")

  # Datas viram texto ISO: o SQLite nao tem tipo de data.
  como_texto <- function(df) mutate(df, across(where(~ inherits(.x, c("Date", "POSIXt"))), format))

  DBI::dbWithTransaction(con, {
    for (nome in names(tabelas)) {
      DBI::dbWriteTable(con, nome, as.data.frame(como_texto(tabelas[[nome]])), overwrite = TRUE)
    }
    DBI::dbWriteTable(con, "fontes",
                      as.data.frame(mutate(digital, id_execucao = id_execucao)), append = TRUE)
    # bancos de antes desta coluna ganham ela, sem perder o historico
    if (DBI::dbExistsTable(con, "execucoes") && !"fonte" %in% DBI::dbListFields(con, "execucoes")) {
      DBI::dbExecute(con, "ALTER TABLE execucoes ADD COLUMN fonte TEXT")
    }
    DBI::dbWriteTable(con, "execucoes", data.frame(
      fonte = fonte,
      id_execucao = id_execucao,
      inicio = format(inicio, "%Y-%m-%d %H:%M:%S"),
      fim = format(Sys.time(), "%Y-%m-%d %H:%M:%S"),
      linhas_leituras = nrow(tabelas$leituras),
      arquivos = nrow(digital),
      versao_r = as.character(getRversion())
    ), append = TRUE)
  })

  # Indices para as consultas mais comuns.
  for (sql in c(
    "CREATE INDEX IF NOT EXISTS ix_leituras_ovt ON leituras (id_ovt, ano, ciclo)",
    "CREATE INDEX IF NOT EXISTS ix_leituras_data ON leituras (dt_coleta)",
    "CREATE INDEX IF NOT EXISTS ix_cobertura_ovt ON cobertura (id_ovt)"
  )) DBI::dbExecute(con, sql)

  tibble::tibble(tabela = DBI::dbListTables(con)) |>
    mutate(linhas = vapply(tabela, function(t)
      DBI::dbGetQuery(con, paste0("SELECT COUNT(*) AS n FROM \"", t, "\""))$n, numeric(1)))
}
