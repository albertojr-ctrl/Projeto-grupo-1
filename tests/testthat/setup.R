# Carrega as funcoes do pipeline. O testthat roda os testes de dentro de
# tests/testthat, entao a raiz do projeto fica dois niveis acima.
raiz <- Sys.getenv("MIRAVEC_RAIZ", file.path("..", ".."))
suppressPackageStartupMessages({
  for (arquivo in c("utils.R", "01_ingestao.R", "02_indices.R", "03_cobertura.R",
                    "06_eficacia.R")) {
    source(file.path(raiz, "R", arquivo))
  }
})
