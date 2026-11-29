# inventario_edl.R ------------------------------------------------------
# Tabela comparativa das bases de EDL dos oito distritos, gerada do dado:
# cabecalho, colunas, formatos de coordenada e o que o pipeline recuperou.
#
#   Rscript docs/inventario_edl.R   (depois de executar_pipeline.R)
#
# Saida: data/processed/inventario_edl_distritos.csv

suppressPackageStartupMessages({
  library(dplyr); library(readxl); library(stringr)
  source(file.path("R", "utils.R")); source(file.path("R", "01_ingestao.R"))
})

arq <- file.path(DIR_BRUTOS, "TOTAL DE EDL POR DS.xlsx")
abas <- grep("^DS \\d", excel_sheets(arq), value = TRUE)

formato <- function(x) {
  x <- str_squish(x)
  case_when(
    is.na(x) | x == ""                                   ~ "vazio",
    str_detect(x, "[º°'\"]")                             ~ "grau, minuto e segundo",
    str_detect(x, "(?i)m2|m²")                           ~ "area no lugar da coordenada",
    str_detect(x, "\\d[eE][+-]?\\d")                     ~ "notacao cientifica (8.02E7)",
    str_detect(x, "^-?\\d{1,2}\\.\\d{3,}$")                ~ "decimal com ponto",
    str_detect(x, "-?\\d{1,2}\\.\\d{4,}\\s*[,;/ ]\\s*-?\\d{2}\\.\\d{4,}") ~ "decimal com ponto",
    str_detect(x, "\\d+\\.\\s+\\d+|\\d \\d{5,}")         ~ "espaco no lugar do ponto",
    str_detect(x, "-?\\d{6,}")                           ~ "sem separador decimal",
    str_detect(x, "\\d+,\\d{4,}")                        ~ "virgula decimal",
    TRUE                                                 ~ "outro"
  )
}

pontos <- readr::read_csv(file.path("data", "processed", "pontos_edl.csv"), show_col_types = FALSE)

inv <- purrr::map_dfr(seq_along(abas), function(i) {
  m <- as.matrix(suppressMessages(read_excel(arq, sheet = abas[i], col_names = FALSE, col_types = "text")))
  h <- which(apply(m, 1, function(r) any(str_detect(str_to_upper(r), "RESP\\. PELO PE"), na.rm = TRUE)))[1]
  tot <- which(apply(m, 1, function(r) any(str_detect(str_to_upper(str_squish(r)), "^TOTAL"), na.rm = TRUE)))[1]
  cab <- str_squish(m[h, ]); cab <- cab[!is.na(cab)]
  col_coord <- which(str_detect(str_to_upper(m[h, ]), "COORD"))[1]
  corpo <- m[(h + 1):(if (is.na(tot)) nrow(m) else tot - 1), , drop = FALSE]
  corpo <- corpo[rowSums(!is.na(corpo)) > 2, , drop = FALSE]
  fmt <- table(formato(corpo[, col_coord]))
  p <- filter(pontos, ds == DS_ROMANO[i])
  tibble::tibble(
    distrito = DS_ROMANO[i], aba = str_squish(abas[i]), linha_cabecalho = h,
    colunas = length(cab),
    colunas_proprias = paste(setdiff(cab, c("Nº", "QT.", "RESP. PELO PE", "TIPO PE.", "NOME FANTASIA/COMERCIAL",
                                             "LOGRADOURO", "BAIRRO", "COORDENADAS", "TAMANHO", "QUANT. DE EDL REAL")),
                             collapse = "; "),
    linhas_ate_total = nrow(corpo),
    linhas_abaixo_do_total = if (is.na(tot) || tot >= nrow(m)) 0L else
      sum(rowSums(!is.na(m[(tot + 1):nrow(m), , drop = FALSE])) > 2),
    formatos_coordenada = paste(sprintf("%s (%d)", names(fmt), as.integer(fmt)), collapse = "; "),
    locais_ativos = sum(p$status == "ativa"),
    coord_planilha = sum(p$coord_fonte %in% "planilha" & p$status == "ativa"),
    coord_shapefile = sum(p$coord_fonte %in% "shapefile" & p$status == "ativa"),
    sem_coordenada = sum(is.na(p$coord_fonte) & p$status == "ativa"),
    com_data_instalacao = sum(!is.na(p$data_instalacao) & p$status == "ativa")
  )
})
readr::write_csv(inv, file.path("data", "processed", "inventario_edl_distritos.csv"))
print(as.data.frame(inv))
