# 07_app.R --------------------------------------------------------------
# O app MIRAVEC: Painel, Mapa de cobertura, Eficacia e Cadastro de EDLs numa
# pagina so, com os dados embutidos. Abre no navegador sem servidor.
#
# Todos os numeros vem das etapas anteriores; aqui so se recorta e se
# empacota. O periodo do Painel e o mesmo do Mapa (JANELA_MAPA_DIAS).

suppressPackageStartupMessages({
  library(dplyr)
  library(purrr)
})

TEMPLATE_APP <- file.path("web", "app_template.html")
MIN_ARMADILHAS_BAIRRO <- 10   # bairro com menos armadilhas nao entra no ranking de IDO
LIMITE_ATRASO_D <- 15         # um ciclo: digitar depois disso atrasa a decisao


#' Numeros do Painel para um recorte (cidade inteira ou um distrito).
painel_recorte <- function(tidy, ranking, ini, fim, inicio_base) {
  janela <- filter(tidy, !is.na(dt_coleta), dt_coleta >= ini, dt_coleta <= fim)
  ult <- calcular_indices(filter(janela, dt_coleta > fim - 30))
  ant <- calcular_indices(filter(janela, dt_coleta <= fim - 30, dt_coleta > fim - 60))
  atraso <- as.numeric(janela$dt_dig - janela$dt_coleta)
  atraso <- atraso[!is.na(atraso) & atraso >= 0 & atraso < 400]

  mes_fim <- format(fim, "%Y-%m")
  serie <- tidy |>
    filter(!is.na(dt_coleta), dt_coleta <= fim) |>
    mutate(mes = format(dt_coleta, "%Y-%m")) |>
    calcular_indices(mes) |>
    arrange(mes) |>
    # mes incompleto: o ultimo, ainda em coleta, e o primeiro, se a base
    # comeca depois do inicio do mes (em 2026, 26/01)
    mutate(parcial = (mes == mes_fim & as.numeric(format(fim, "%d")) < 28) |
             (mes == format(inicio_base, "%Y-%m") &
                as.numeric(format(inicio_base, "%d")) > 3))

  list(
    kpi = list(
      ido = ult$ido, ido_anterior = ant$ido, ipo = ult$ipo,
      atraso_mediana = if (length(atraso)) stats::median(atraso) else NA,
      atraso_acima_ciclo = if (length(atraso)) mean(atraso > LIMITE_ATRASO_D) else NA,
      leituras = nrow(janela),
      leituras_sem_contagem = sum(!janela$examinada)
    ),
    serie = transmute(serie, mes, ido = round(ido, 1), ipo = round(ipo, 1), parcial),
    bairros = ranking |>
      filter(armadilhas >= MIN_ARMADILHAS_BAIRRO) |>
      arrange(desc(ido)) |>
      head(10) |>
      transmute(bairro, ds = match(ds, DS_ROMANO), ido, armadilhas, pct_coberta,
                quentes_descobertos = pontos_quentes_descobertos)
  )
}


#' Monta o JSON do app e grava a pagina.
gerar_app <- function(tidy, cobertura, pontos_edl, mapa, eficacia, dir_saida, diag) {
  ini <- as.Date(mapa$meta$janela[1]); fim <- as.Date(mapa$meta$janela[2])

  inicio_base <- min(tidy$dt_coleta, na.rm = TRUE)
  recortes <- c(list("0" = painel_recorte(tidy, mapa$ranking, ini, fim, inicio_base)),
                setNames(map(DS_ROMANO, function(d) {
                  painel_recorte(filter(tidy, ds == d),
                                 filter(mapa$ranking, ds == d), ini, fim, inicio_base)
                }), as.character(seq_along(DS_ROMANO))))

  atraso_ds <- tidy |>
    filter(!is.na(dt_coleta), dt_coleta >= ini, dt_coleta <= fim) |>
    mutate(atraso = as.numeric(dt_dig - dt_coleta)) |>
    filter(!is.na(atraso), atraso >= 0, atraso < 400) |>
    group_by(ds) |>
    summarise(p25 = stats::quantile(atraso, 0.25, names = FALSE),
              mediana = stats::median(atraso),
              p75 = stats::quantile(atraso, 0.75, names = FALSE),
              leituras = n(), .groups = "drop") |>
    transmute(ds = match(ds, DS_ROMANO), p25, mediana, p75, leituras) |>
    arrange(ds)

  ef <- eficacia
  eficacia_app <- list(
    resumo = as.list(ef$resumo),
    coortes = transmute(ef$coortes, coorte = format(coorte), tratadas = armadilhas_tratadas,
                        variacao_tratadas, variacao_controle, efeito = efeito_ido,
                        efeito_ipo = efeito_ipo_pp),
    sensibilidade = transmute(ef$sensibilidade, raio = raio_m, tratadas = armadilhas_tratadas,
                              controle = armadilhas_controle, efeito = efeito_ido,
                              inf = ic95_inf, sup = ic95_sup),
    excluidas_por_edl_sem_data = sum(ef$grupos$grupo == "fora" & ef$grupos$tem_edl_sem_data)
  )

  # Sem o logradouro, de proposito. O app e publicado numa URL aberta, e o
  # cadastro traz 374 enderecos de imoveis sob vigilancia vetorial: e dado
  # operacional da GEVACZ, nao do projeto. Nome e bairro bastam para a
  # validacao. O dashboard do Power BI, que roda so na maquina da gerencia,
  # continua com o campo (R/09_bi.R).
  cadastro <- pontos_edl |>
    transmute(id = id_edl, ds = match(ds, DS_ROMANO), categoria, nome = nome_pe,
              bairro, qt = qt_edl,
              instalacao = if_else(is.na(data_instalacao), NA_character_, format(data_instalacao)),
              precisao = data_precisao, status,
              coordenada = coalesce(coord_fonte, "sem coordenada"))

  # Aba Qualidade: o caminho do dado e as verificacoes desta execucao.
  valor <- function(tab, item) tab$valor[tab$item == item]
  arq_conf <- file.path(dir_saida, "conferencia_py_r.csv")
  arq_testes <- file.path(dir_saida, "testes_unitarios.csv")
  arq_neon <- file.path(dir_saida, "conferencia_neon_planilhas.csv")
  qualidade <- list(
    leituras = list(
      linhas = valor(diag$leituras, "linhas"),
      armadilhas = valor(diag$leituras, "armadilhas distintas"),
      com_contagem = valor(diag$leituras, "com contagem de ovos"),
      com_data_coleta = valor(diag$leituras, "com data de coleta"),
      ciclos = valor(diag$leituras, "ciclos distintos")
    ),
    juncao = list(
      sem_normalizar = valor(diag$juncao, "casadas sem normalizar a chave"),
      normalizada = valor(diag$juncao, "casadas com a chave normalizada"),
      ganho = valor(diag$juncao, "ganho da normalizacao")
    ),
    espacial = list(
      armadilhas_geo = valor(diag$espacial, "armadilhas georreferenciadas"),
      armadilhas_sem_coord = valor(diag$espacial, "armadilhas sem coordenada valida"),
      edl_planilha = valor(diag$espacial, "  com coordenada da planilha"),
      edl_shapefile = valor(diag$espacial, "  com coordenada do shapefile"),
      edl_sem_coord = valor(diag$espacial, "  sem coordenada"),
      edl_com_data = valor(diag$espacial, "  com data de instalacao"),
      edl_retiradas = valor(diag$espacial, "locais com EDL retirada"),
      edl_locais = valor(diag$espacial, "locais com EDL ativa"),
      edls = valor(diag$espacial, "EDLs ativas no cadastro")
    ),
    mapa = list(armadilhas = mapa$meta$ovitrampas,
                fora_do_recife = mapa$meta$ovt_fora_do_recife),
    historico = diag$historico,
    verificacoes = diag$verificacoes,
    conferencia = if (file.exists(arq_conf)) as.list(readr::read_csv(arq_conf, show_col_types = FALSE)) else NULL,
    testes = if (file.exists(arq_testes)) as.list(readr::read_csv(arq_testes, show_col_types = FALSE)) else NULL,
    neon = if (file.exists(arq_neon)) as.list(readr::read_csv(arq_neon, show_col_types = FALSE)) else NULL
  )

  # IPO e IDO por faixa de distancia ate a EDL mais proxima, sobre a base
  # INTEIRA (nao so a janela do mapa). E o resultado transversal da cobertura:
  # o IDO varia entre as faixas, o IPO nao varia em nenhuma -- que e a razao de
  # o projeto ter adotado o IDO como indicador de gestao.
  por_dist <- tidy |>
    inner_join(select(cobertura, id_ovt, dist_edl_m), by = "id_ovt") |>
    mutate(ordem = as.integer(cut(dist_edl_m, FAIXAS_DIST, right = FALSE))) |>
    filter(!is.na(ordem))
  distancia <- por_dist |>
    calcular_indices(ordem) |>
    left_join(por_dist |> group_by(ordem) |>
                summarise(armadilhas = n_distinct(id_ovt), .groups = "drop"),
              by = "ordem") |>
    arrange(ordem) |>
    transmute(ordem, faixa = ROTULOS_DIST[ordem], armadilhas, examinadas,
              ipo = round(ipo, 1), ido = round(ido, 1))

  # Distribuicao dos ovos nas palhetas positivas. A distribuicao e assimetrica a
  # direita: a cauda acima de 500 ovos puxa o IDO, que e media, acima da mediana.
  palhetas <- filter(tidy, positiva %in% TRUE, !is.na(n_ovos), n_ovos > 0)
  ovos <- list(
    faixas = palhetas |>
      mutate(ordem = as.integer(cut(n_ovos, FAIXAS_OVOS, right = TRUE))) |>
      filter(!is.na(ordem)) |>
      count(ordem, name = "palhetas") |>
      arrange(ordem) |>
      mutate(faixa = ROTULOS_OVOS[ordem], pct = palhetas / sum(palhetas)) |>
      select(ordem, faixa, palhetas, pct),
    mediana = stats::median(palhetas$n_ovos),
    pct_acima_mil = mean(palhetas$n_ovos > 1000),
    total = nrow(palhetas)
  )

  base <- range(tidy$dt_coleta, na.rm = TRUE)
  geral <- list(base_coletas = format(base), gerado_em = format(Sys.Date()),
                limite_atraso_d = LIMITE_ATRASO_D, origem = diag$origem)

  j <- function(x) jsonlite::toJSON(x, auto_unbox = TRUE, na = "null", digits = NA,
                                    dataframe = "rows")
  json <- paste0(
    '{"geral":', j(geral),
    ',"mapa":{', mapa$json, "}",
    ',"painel":', j(list(janela = format(c(ini, fim)), recortes = recortes,
                         atraso_ds = atraso_ds)),
    ',"eficacia":', j(eficacia_app),
    ',"analise":', j(list(distancia = distancia, ovos = ovos)),
    ',"cadastro":', j(cadastro),
    ',"qualidade":', j(qualidade),
    "}"
  )
  json <- gsub("</", "<\\/", json, fixed = TRUE)

  modelo <- paste(readLines(TEMPLATE_APP, encoding = "UTF-8", warn = FALSE), collapse = "\n")
  arq <- file.path(dir_saida, "miravec_app.html")
  writeLines(sub("/*DATA*/null", json, modelo, fixed = TRUE), arq, useBytes = TRUE)
  arq
}
