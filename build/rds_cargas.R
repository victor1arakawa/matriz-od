# Converte data/raw/2050/matrizes_empilhadas.zip (.rds, 14 mi de linhas) em um CSV por horizonte:
# origem,destino,cgc,cgnc,gl,gsa,gsm,ogsm  (t/ano x10, inteiros).  Uso: Rscript build/rds_cargas.R <rds> <macro_grupo.json> <pasta_saida>
suppressMessages({library(data.table); library(jsonlite)})
a <- commandArgs(TRUE); x <- readRDS(a[1]); mg <- fromJSON(a[2]); out <- a[3]; dir.create(out, showWarnings = FALSE, recursive = TRUE)
mg$`_nota` <- NULL
x[, grupo := unlist(mg[macro_produto])[macro_produto]]
stopifnot(!anyNA(x$grupo))
x[mun_origem == "558", mun_origem := "5580"]; x[mun_destino == "558", mun_destino := "5580"]
ext <- as.character(5571:5589)
valido <- function(v) (nchar(v) == 7L) | v %in% ext
inval <- !(valido(x$mun_origem) & valido(x$mun_destino))
st <- list(linhas = nrow(x), linhas_invalidas = sum(inval), t_invalidas_base = sum(x$toneladas[inval]), t_base = sum(x$toneladas))
x <- x[!inval]
hs <- c(2025, 2030, 2035, 2040, 2045, 2050); gs <- c("cgc", "cgnc", "gl", "gsa", "gsm", "ogsm")
st$na_por_horizonte <- list(); st$total_t <- list()
for (h in hs) {
  col <- paste0("ton_", h); v <- x[[col]]; st$na_por_horizonte[[as.character(h)]] <- sum(is.na(v)); v[is.na(v)] <- 0
  d <- data.table(origem = x$mun_origem, destino = x$mun_destino, grupo = x$grupo, t = v)
  st$total_t[[as.character(h)]] <- sum(v)
  w <- dcast(d, origem + destino ~ grupo, value.var = "t", fun.aggregate = sum, fill = 0)
  for (g in gs) if (!g %in% names(w)) w[[g]] <- 0
  for (g in gs) set(w, j = g, value = round(w[[g]] * 10))
  w <- w[rowSums(w[, ..gs]) > 0, c("origem", "destino", gs), with = FALSE]
  fwrite(w, file.path(out, sprintf("cargas_%d.csv.gz", h)), compress = "gzip")
  cat(h, nrow(w), "pares\n")
}
write(toJSON(st, auto_unbox = TRUE, pretty = TRUE), file.path(out, "resumo.json"))
