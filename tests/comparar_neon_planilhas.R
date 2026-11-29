# comparar_neon_planilhas.R ---------------------------------------------
# Confere se ler do Neon da o mesmo resultado que ler as planilhas de
# origem. As duas leituras passam pela mesma limpeza; o que sobrar de
# diferenca vem do caminho planilha -> ETL-GEVACZ -> Neon.
#
#   Rscript tests/comparar_neon_planilhas.R
#
# Precisa da DATABASE_URL (.env.local) e das planilhas em data/raw/.

suppressPackageStartupMessages({
  library(dplyr)
  for (arquivo in c("utils.R", "00_neon.R", "01_ingestao.R")) source(file.path("R", arquivo))
})

juntar <- function(atual, hist) bind_rows(atual, hist) |> limpar_contagens() |>
  select(ano, ciclo, id_ovt, n_ovos, obs, dt_coleta)

neon <- extrair_neon()
n <- juntar(neon$leituras_2026, neon$leituras_hist)
p <- juntar(ler_leituras(), ler_leituras_historicas())

chave <- c("ano", "ciclo", "id_ovt")
so_planilha <- anti_join(p, n, by = chave)
so_neon <- anti_join(n, p, by = chave)
ambos <- inner_join(p, n, by = chave, suffix = c("_planilha", "_neon"))
dif_ovos <- filter(ambos, !mapply(identical, n_ovos_planilha, n_ovos_neon))
dif_data <- filter(ambos, !mapply(identical, dt_coleta_planilha, dt_coleta_neon))

geo_p <- ler_georreferencia()
geo_n <- neon$geo
g <- full_join(select(geo_p, id_ovt, lat_p = lat, lon_p = lon),
               select(geo_n, id_ovt, lat_n = lat, lon_n = lon), by = "id_ovt")

res <- tibble::tribble(
  ~item, ~planilhas, ~neon,
  "leituras de 2024", sum(p$ano == 2024), sum(n$ano == 2024),
  "leituras de 2025", sum(p$ano == 2025), sum(n$ano == 2025),
  "leituras de 2026", sum(p$ano == 2026), sum(n$ano == 2026),
  "leituras so numa das fontes", nrow(so_planilha), nrow(so_neon),
  "leituras com contagem diferente", nrow(dif_ovos), nrow(dif_ovos),
  "leituras com data diferente", nrow(dif_data), nrow(dif_data),
  "armadilhas com coordenada valida", sum(!is.na(geo_p$lat)), sum(!is.na(geo_n$lat)),
  "coordenadas diferentes (> 1 m)",
  sum(abs(g$lat_p - g$lat_n) > 1e-5 | abs(g$lon_p - g$lon_n) > 1e-5, na.rm = TRUE),
  sum(abs(g$lat_p - g$lat_n) > 1e-5 | abs(g$lon_p - g$lon_n) > 1e-5, na.rm = TRUE)
)
cat(strrep("-", 72), "\nPlanilhas da GEVACZ x banco Neon (ETL-GEVACZ)\n", strrep("-", 72), "\n", sep = "")
print(as.data.frame(res), row.names = FALSE)

perdidas <- filter(g, !is.na(lat_p), is.na(lat_n))
dir.create(file.path("data", "processed"), showWarnings = FALSE, recursive = TRUE)
readr::write_csv(perdidas, file.path("data", "processed", "neon_coordenadas_perdidas.csv"))
readr::write_csv(bind_rows(mutate(so_planilha, onde = "so nas planilhas"),
                           mutate(so_neon, onde = "so no Neon"), mutate(dif_ovos, onde = "contagem diferente"),
                           mutate(dif_data, onde = "data diferente")),
                 file.path("data", "processed", "neon_diferencas_leituras.csv"))
cat("\n", nrow(perdidas), " armadilhas tem coordenada na planilha e nao no Neon ",
    "(data/processed/neon_coordenadas_perdidas.csv).\n", sep = "")
if (!neon$origem$coordenada_texto) {
  cat("O cadastro do Neon nao tem latitude_texto/longitude_texto: o ETL converte a\n",
      "coordenada para numero e perde os formatos que nao sao decimais simples.\n", sep = "")
}

# Resumo com data: a aba Qualidade do app mostra a ultima conferencia.
readr::write_csv(tibble::tibble(
  data = format(Sys.Date()),
  leituras = nrow(n), leituras_iguais = nrow(ambos) - nrow(dif_ovos) - nrow(dif_data),
  coord_planilha = sum(!is.na(geo_p$lat)), coord_neon = sum(!is.na(geo_n$lat))
), file.path("data", "processed", "conferencia_neon_planilhas.csv"))
