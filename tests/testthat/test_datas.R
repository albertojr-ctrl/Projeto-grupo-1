test_that("datas chegam como serial, texto ISO ou dia/mes/ano", {
  expect_equal(como_data(c("46088", "2026-03-07", "07/03/2026")),
               as.Date(rep("2026-03-07", 3)))
  expect_equal(como_data(46088), as.Date("2026-03-07"))
})

test_that("datas implausiveis sao descartadas", {
  expect_true(is.na(como_data("01/01/1900")))
  expect_true(is.na(como_data("texto qualquer")))
})

test_that("data de instalacao sai de anotacao livre, com a precisao certa", {
  expect_equal(ler_data_instalacao("Instalada em 16/05/2026")$data, as.Date("2026-05-16"))
  expect_equal(ler_data_instalacao("Instalada em 16/05/2026")$precisao, "dia")
  r <- ler_data_instalacao("ABRIL 2026")
  expect_equal(r$data, as.Date("2026-04-01")); expect_equal(r$precisao, "mes")
  # anotacao de retirada nao e data de instalacao
  expect_true(is.na(ler_data_instalacao("RETIRADA EM MARCO DE 2026")$data))
})

leitura <- function(ano, ciclo, data) {
  tibble::tibble(ano = ano, ciclo = ciclo, dt_coleta = as.Date(data))
}

test_that("ano digitado adiantado e corrigido pela ordem do ciclo", {
  h <- corrigir_ano_coleta(leitura(2024, 22, "2025-12-03"))
  expect_equal(h$dt_coleta, as.Date("2024-12-03"))
  expect_equal(h$regra_data, "ano corrigido pelo ciclo")
  expect_equal(h$dt_coleta_original, as.Date("2025-12-03"))
})

test_that("o ultimo ciclo pode cair em janeiro do ano seguinte", {
  h <- corrigir_ano_coleta(leitura(2025, 24, "2026-01-08"))
  expect_equal(h$dt_coleta, as.Date("2026-01-08"))
  expect_equal(h$regra_data, "original")
})

test_that("data longe do ciclo em qualquer ano e descartada, nunca inventada", {
  h <- corrigir_ano_coleta(leitura(2024, 2, "2024-08-10"))
  expect_true(is.na(h$dt_coleta))
  expect_equal(h$regra_data, "descartada: longe do ciclo")
})

test_that("29 de fevereiro nao quebra a troca de ano", {
  h <- corrigir_ano_coleta(leitura(2025, 4, "2024-02-29"))
  expect_equal(h$dt_coleta, as.Date("2025-02-28"))
})

test_that("leitura sem data continua sem data", {
  h <- corrigir_ano_coleta(leitura(2024, 5, NA))
  expect_true(is.na(h$dt_coleta)); expect_equal(h$regra_data, "sem data")
})
