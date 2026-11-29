# comparar_py_r.R -------------------------------------------------------
# Confere a saida do pipeline em R contra a implementacao de referencia em
# Python. Divergencia entre as duas e tratada como erro ate ser explicada.
#
#   Rscript tests/comparar_py_r.R <pasta-com-a-saida-python>

args <- commandArgs(trailingOnly = TRUE)
dir_py <- if (length(args) > 0) args[1] else file.path("data", "processed_py")
dir_r  <- file.path("data", "processed")

if (!dir.exists(dir_py)) {
  stop(
    "Saida da referencia em Python nao encontrada em '", dir_py, "'.\n",
    "Gere-a antes com:\n",
    "  python referencia/python/constroi_base.py\n",
    "  python referencia/python/analise_cobertura.py",
    call. = FALSE
  )
}

suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
})

comparar <- function(rotulo, valor_r, valor_py, tolerancia = 0) {
  dif <- abs(valor_r - valor_py)
  ok <- dif <= tolerancia
  cat(sprintf(
    "%-42s R=%-10s Py=%-10s %s\n",
    rotulo, format(valor_r), format(valor_py),
    if (ok) "igual" else sprintf("DIVERGE (%s)", format(dif))
  ))
  ok
}

cob_r  <- read_csv(file.path(dir_r,  "cobertura_armadilhas.csv"),
                   show_col_types = FALSE)
cob_py <- read_csv(file.path(dir_py, "cobertura_armadilhas.csv"),
                   show_col_types = FALSE)

cat(strrep("-", 80), "\n")
cat("Comparacao entre o pipeline em R e a referencia em Python\n")
cat(strrep("-", 80), "\n")

resultados <- c(
  comparar("armadilhas georreferenciadas",
           nrow(cob_r), nrow(cob_py)),
  comparar("distancia mediana ate a EDL (m)",
           round(median(cob_r$dist_edl_m)),
           round(median(cob_py$dist_edl_m)),
           tolerancia = 1),
  comparar("cobertas a 500 m",
           sum(cob_r$dist_edl_m <= 500),
           sum(cob_py$dist_edl_m <= 500)),
  comparar("distancia maxima (m)",
           round(max(cob_r$dist_edl_m)),
           round(max(cob_py$dist_edl_m)),
           tolerancia = 1)
)

# Cadastro de EDL: a leitura passou a depender de regras novas (linhas sem
# numero, estacoes retiradas, data de instalacao, coordenada pelo
# shapefile). Cada uma e conferida aqui, local por local.
edl_r  <- read_csv(file.path(dir_r,  "pontos_edl.csv"), show_col_types = FALSE)
edl_py <- read_csv(file.path(dir_py, "pontos_edl.csv"), show_col_types = FALSE)
ativa_r  <- filter(edl_r,  status == "ativa")
ativa_py <- filter(edl_py, status == "ativa")
lado <- inner_join(edl_r, edl_py, by = "id_edl", suffix = c("_r", "_py"))

resultados <- c(
  resultados,
  comparar("locais com EDL ativa", nrow(ativa_r), nrow(ativa_py)),
  comparar("EDLs ativas", sum(ativa_r$qt_edl), sum(ativa_py$qt_edl)),
  comparar("locais retirados", sum(edl_r$status == "retirada"),
           sum(edl_py$status == "retirada")),
  comparar("locais com coordenada do shapefile",
           sum(ativa_r$coord_fonte %in% "shapefile"),
           sum(ativa_py$coord_fonte %in% "shapefile")),
  comparar("locais com data de instalacao",
           sum(!is.na(ativa_r$data_instalacao)),
           sum(!is.na(ativa_py$data_instalacao))),
  comparar("locais presentes nas duas saidas", nrow(lado), nrow(edl_r)),
  comparar("coordenada diferente (> 1 m)",
           sum(abs(lado$lat_r - lado$lat_py) > 1e-5 |
                 abs(lado$lon_r - lado$lon_py) > 1e-5 |
                 is.na(lado$lat_r) != is.na(lado$lat_py), na.rm = TRUE), 0),
  comparar("data de instalacao diferente",
           sum(!(lado$data_instalacao_r %in% lado$data_instalacao_py &
                   is.na(lado$data_instalacao_r) == is.na(lado$data_instalacao_py))), 0)
)

# Eficacia: estimativas pontuais (o bootstrap nao e comparavel entre
# linguagens, porque os sorteios diferem).
ef_r  <- read_csv(file.path(dir_r,  "eficacia_resumo.csv"), show_col_types = FALSE)
ef_py <- read_csv(file.path(dir_py, "eficacia_resumo.csv"), show_col_types = FALSE)
co_r  <- read_csv(file.path(dir_r,  "eficacia_coortes.csv"), show_col_types = FALSE)
co_py <- read_csv(file.path(dir_py, "eficacia_coortes.csv"), show_col_types = FALSE)
co <- inner_join(co_r, co_py, by = c("coorte"), suffix = c("_r", "_py"))

resultados <- c(
  resultados,
  comparar("eficacia: coortes", ef_r$n_coortes, ef_py$n_coortes),
  comparar("eficacia: armadilhas tratadas", ef_r$armadilhas_tratadas,
           ef_py$armadilhas_tratadas),
  comparar("eficacia: armadilhas de controle", ef_r$armadilhas_controle,
           ef_py$armadilhas_controle),
  comparar("eficacia: efeito geral no IDO (%)", round(100 * ef_r$efeito_ido, 2),
           round(100 * ef_py$efeito_ido, 2)),
  comparar("eficacia: coortes com efeito diferente",
           sum(abs(co$efeito_ido_r - co$efeito_ido_py) > 1e-9) +
             abs(nrow(co_r) - nrow(co)), 0)
)

# Latencia: a comparacao original nao cobria estas colunas, e foi por ai
# que passou o defeito de DT_DIG (serial do Excel lido como texto).
tidy_r  <- read_csv(file.path(dir_r,  "leituras_tidy.csv"),
                    show_col_types = FALSE)
tidy_py <- read_csv(file.path(dir_py, "leituras.csv"),
                    show_col_types = FALSE)

# Bases de 2024 e 2025: leitor novo, regra de correcao do ano e remocao de
# duplicadas. Confere ano a ano e leitura a leitura.
por_ano <- function(d) table(factor(d$ano, levels = 2024:2026))
regra <- function(d, r) sum(d$regra_data == r, na.rm = TRUE)
chave <- c("ano", "ciclo", "id_ovt")
lado_l <- inner_join(
  transmute(tidy_r, ano, ciclo, id_ovt, ovos_r = n_ovos, data_r = as.Date(dt_coleta)),
  transmute(tidy_py, ano, ciclo, id_ovt, ovos_py = n_ovos, data_py = as.Date(DT_COLETA)),
  by = chave
)
resultados <- c(
  resultados,
  comparar("leituras de 2024", por_ano(tidy_r)[["2024"]], por_ano(tidy_py)[["2024"]]),
  comparar("leituras de 2025", por_ano(tidy_r)[["2025"]], por_ano(tidy_py)[["2025"]]),
  comparar("leituras de 2026", por_ano(tidy_r)[["2026"]], por_ano(tidy_py)[["2026"]]),
  comparar("datas com o ano corrigido pelo ciclo",
           regra(tidy_r, "ano corrigido pelo ciclo"), regra(tidy_py, "ano corrigido pelo ciclo")),
  comparar("datas descartadas (longe do ciclo)",
           regra(tidy_r, "descartada: longe do ciclo"), regra(tidy_py, "descartada: longe do ciclo")),
  comparar("leituras com contagem ou data diferente",
           sum(!mapply(identical, lado_l$ovos_r, lado_l$ovos_py) |
                 !mapply(identical, lado_l$data_r, lado_l$data_py)) +
             abs(nrow(tidy_r) - nrow(lado_l)), 0)
)

dias <- function(dados, de, para) {
  d <- as.numeric(as.Date(dados[[para]]) - as.Date(dados[[de]]))
  d[!is.na(d) & d >= 0 & d < 400]
}

for (par in list(
  c("dt_coleta",  "dt_leitura",  "DT_COLETA", "DT_LEITURA", "coleta -> leitura"),
  c("dt_leitura", "dt_dig",      "DT_LEITURA", "DT_DIG",    "leitura -> digitacao"),
  c("dt_coleta",  "dt_dig",      "DT_COLETA", "DT_DIG",     "coleta -> digitacao"),
  c("dt_coleta",  "dt_envio_ds", "DT_COLETA", "DT_ENVIO_DS", "coleta -> envio")
)) {
  v_r  <- dias(tidy_r,  par[1], par[2])
  v_py <- dias(tidy_py, par[3], par[4])
  resultados <- c(
    resultados,
    comparar(paste0(par[5], " (n)"), length(v_r), length(v_py),
             tolerancia = 2),
    comparar(paste0(par[5], " (mediana)"),
             median(v_r), median(v_py), tolerancia = 0)
  )
}

# Resultado gravado com data: o app mostra a ultima conferencia feita.
write_csv(tibble::tibble(data = format(Sys.Date()), metricas = length(resultados),
                         iguais = sum(resultados)),
          file.path(dir_r, "conferencia_py_r.csv"))

cat(strrep("-", 80), "\n")
if (all(resultados)) {
  cat("As duas implementacoes concordam.\n")
} else {
  cat("Ha divergencia. Investigue antes de usar a saida.\n")
  quit(status = 1)
}
