# Run from the sample directory. No packages, data, or network needed.
(function() {
  if (!file.exists(file.path("R", "check.R"))) {
    stop("Open sample/ as the project root before running R/check.R.")
  }
  x = c(1, 2, 3, 4)
  stopifnot(mean(x) == 2.5)
  plot_file = tempfile(fileext = ".pdf")
  on.exit(unlink(plot_file), add = TRUE)
  grDevices::pdf(plot_file)
  tryCatch(
    graphics::plot(x, x^2, main = "R editor check"),
    finally = grDevices::dev.off()
  )
  stopifnot(file.info(plot_file)$size > 0)
  cat("R version:", as.character(getRversion()), "\n")
  cat("R home:", normalizePath(R.home()), "\n")
  cat("Project:", normalizePath(getwd()), "\n")
  cat("First library:", .libPaths()[1L], "\n")
  cat("PASS  Mean = 2.5 and temporary PDF created.\n")
})()
