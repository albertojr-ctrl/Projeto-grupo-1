test_that("a chave da armadilha ignora espaco e caixa", {
  expect_equal(normalizar_id_ovt(c("REC 1001", "rec1001", " REC  1001 ")),
               rep("REC1001", 3))
})

test_that("as seis grafias de coordenada viram o mesmo grau decimal", {
  expect_equal(abs(ler_coordenada("-8.059653", GRAU_LAT)), 8.059653)
  # o sinal e aplicado depois, por para_sul_oeste(): aqui so importa a magnitude
  expect_equal(abs(ler_coordenada("-8067246", GRAU_LAT)), 8.067246)   # sem separador
  expect_equal(ler_coordenada("80137209", GRAU_LAT), 8.0137209)        # escala de 8 digitos
  expect_equal(ler_coordenada("8 0803258", GRAU_LAT), 8.0803258)       # espaco no lugar do ponto
  expect_equal(ler_coordenada("8. 0194858", GRAU_LAT), 8.0194858)      # espaco depois do ponto
  expect_equal(abs(ler_coordenada("-34.8722001", GRAU_LON)), 34.8722001)
  expect_true(is.na(ler_coordenada("", GRAU_LAT)))
  expect_true(is.na(ler_coordenada(NA, GRAU_LAT)))
})

test_that("grau, minuto e segundo vira decimal", {
  expect_equal(ler_coordenada("8º4'52.59\"S", GRAU_LAT), 8 + 4 / 60 + 52.59 / 3600,
               tolerance = 1e-9)
})

test_that("o Recife fica no hemisferio sul e a oeste de Greenwich", {
  expect_equal(para_sul_oeste(8.05), -8.05)
  expect_equal(para_sul_oeste(-34.9), -34.9)
})

test_that("latitude e longitude trocadas sao desfeitas pelo valor", {
  p <- ler_par_coord_flex("-34.8722001", "-8.0518288")
  expect_equal(unname(unlist(p))[1:2], c(-8.0518288, -34.8722001))
})

test_that("a distancia de haversine bate com valores conhecidos", {
  # um grau de latitude no equador: 2 * pi * 6371 km / 360 = 111,19 km
  expect_equal(distancia_m(0, 0, 1, 0), 2 * pi * 6371000 / 360, tolerance = 1e-6)
  expect_equal(distancia_m(-8, -35, -8, -35), 0)
  expect_equal(distancia_m(-8.06, -34.87, -8.13, -34.90),
               distancia_m(-8.13, -34.90, -8.06, -34.87))   # simetrica
})
