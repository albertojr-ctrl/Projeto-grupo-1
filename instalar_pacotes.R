# instalar_pacotes.R ----------------------------------------------------
# Instala os pacotes de R que o pipeline usa e que ainda faltam.
# Pode rodar quantas vezes quiser: o que ja esta instalado e pulado.
#
#   Rscript instalar_pacotes.R

if (getRversion() < "4.2") {
  stop("Este projeto precisa do R 4.2 ou mais novo. Versao atual: ",
       getRversion(), ". Instale a versao nova em https://cran.r-project.org",
       call. = FALSE)
}

pacotes <- c(
  "dplyr", "tidyr", "purrr", "stringr", "readr", "tibble",
  "readxl", "lubridate", "rlang", "stringi", "sf", "jsonlite",
  "cli", "DBI", "RSQLite",   # SHA-256 das fontes e banco SQLite
  "RPostgres",               # leitura do banco Neon (Postgres)
  "testthat",                # testes unitarios (tests/rodar_testes.R)
  "ggplot2", "scales", "patchwork", "knitr", "rmarkdown", "renv"  # relatorio Quarto
)

faltando <- setdiff(pacotes, rownames(installed.packages()))
if (length(faltando) == 0) {
  cat("Todos os pacotes ja estao instalados.\n")
} else {
  cat("Instalando", length(faltando), "pacote(s):", paste(faltando, collapse = ", "), "\n")
  cat("Na primeira vez isso leva alguns minutos.\n\n")
  install.packages(faltando, repos = "https://cloud.r-project.org")
}

falhou <- setdiff(pacotes, rownames(installed.packages()))
if (length(falhou) > 0) {
  stop("Nao foi possivel instalar: ", paste(falhou, collapse = ", "),
       ". Veja a secao 'Se der erro' em COMO-EXECUTAR.md.", call. = FALSE)
}
cat("Pacotes prontos.\n")
