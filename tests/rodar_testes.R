# rodar_testes.R --------------------------------------------------------
# Testes unitarios das regras de limpeza e de calculo.
#
#   Rscript tests/rodar_testes.R
#
# Precisa do pacote testthat: install.packages("testthat")

if (!requireNamespace("testthat", quietly = TRUE)) {
  stop("Instale o testthat antes: install.packages(\"testthat\")", call. = FALSE)
}
Sys.setenv(MIRAVEC_RAIZ = getwd())
resultado <- testthat::test_dir("tests/testthat", reporter = "summary",
                                stop_on_failure = TRUE, package = NULL,
                                load_package = "none")

# Resultado gravado com data: o app mostra a ultima rodada de testes.
r <- as.data.frame(resultado)
dir.create(file.path("data", "processed"), showWarnings = FALSE, recursive = TRUE)
utils::write.csv(data.frame(data = format(Sys.Date()), testes = sum(r$nb),
                            falhas = sum(r$failed) + sum(r$error)),
                 file.path("data", "processed", "testes_unitarios.csv"), row.names = FALSE)
cat(sum(r$nb), "verificacoes em", nrow(r), "testes, todas passaram.\n")
