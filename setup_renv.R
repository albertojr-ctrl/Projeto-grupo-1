# setup_renv.R ----------------------------------------------------------
# Gera o renv.lock com as versoes exatas dos pacotes usados pelo projeto.
# Quem cria ou atualiza o ambiente roda; quem so quer executar o projeto usa
# instalar_pacotes.R (mais simples) ou renv::restore() (versoes identicas).
#
#   Rscript setup_renv.R
#
# O lock e gerado sem ativar o renv no projeto (nada de .Rprofile nem de
# biblioteca isolada): os scripts continuam rodando com a biblioteca do R.

pacotes <- c(
  "dplyr", "tidyr", "purrr", "stringr", "readr", "tibble",
  "readxl", "lubridate", "rlang", "stringi", "sf", "jsonlite",
  "cli", "DBI", "RSQLite", "RPostgres", "testthat",
  "ggplot2", "scales", "patchwork", "knitr", "rmarkdown"
)
faltando <- setdiff(pacotes, rownames(installed.packages()))
if (length(faltando)) stop("Instale antes: ", paste(faltando, collapse = ", "), call. = FALSE)

options(repos = c(CRAN = "https://cloud.r-project.org"))
renv::snapshot(project = getwd(), packages = pacotes, lockfile = "renv.lock",
               prompt = FALSE, force = TRUE)
cat("\nrenv.lock gerado com", length(jsonlite::fromJSON("renv.lock")$Packages), "pacotes.\n")
cat("Para reconstruir o ambiente identico: Rscript -e 'renv::restore()'\n")
