test_that("OBS das planilhas antigas so guarda codigos da legenda", {
  h <- limpar_obs_historica(tibble::tibble(obs = c("F", ".REC", "45461", "E", NA, "+")))
  expect_equal(h$obs, c("F", "REC", NA, "E", NA, NA))
})

test_that("duplicada mantem a leitura que tem contagem", {
  h <- tibble::tibble(ano = 2024, ciclo = 1, ds = "I", id_ovt = c("A1", "A1", "B2"),
                      n_ovos = c(NA, 30, 5))
  r <- remover_duplicadas(h)
  expect_equal(nrow(r), 2)
  expect_equal(r$n_ovos[r$id_ovt == "A1"], 30)
  expect_equal(attr(r, "duplicadas_removidas"), 1)
})

test_that("IDO e IPO seguem a definicao da GEVACZ", {
  l <- classificar_leituras(tibble::tibble(n_ovos = c(0, 10, 30, NA), obs = c(NA, NA, NA, "F")))
  i <- calcular_indices(l)
  expect_equal(i$ipo, 100 * 2 / 3)   # positivas / examinadas
  expect_equal(i$ido, 40 / 2)        # ovos / positivas (sem fator x100)
})

test_that("efeito geral pondera as coortes pelo numero de armadilhas", {
  co <- tibble::tibble(armadilhas_tratadas = c(10, 10), efeito_ido = c(0.2, -1 / 6))
  # media no log: exp((log 1.2 + log 0.8333) / 2) - 1 = 0
  expect_equal(efeito_geral(co), 0, tolerance = 1e-12)
  co2 <- tibble::tibble(armadilhas_tratadas = c(30, 10), efeito_ido = c(-0.5, 0))
  expect_lt(efeito_geral(co2), -0.3)
})

test_that("contagem que e data do Excel ou codigo da armadilha vira vazia", {
  l <- limpar_contagens(tibble::tibble(id_ovt = c("VAR4122", "EM4012", "REC1001", "REC1002"),
                                       n_ovos = c(45533, 4012, 4012, NA)))
  expect_equal(l$n_ovos, c(NA, NA, 4012, NA))
  expect_equal(l$n_ovos_original, c(45533, 4012, 4012, NA))
  expect_equal(sum(!is.na(l$regra_ovos)), 2)
})
