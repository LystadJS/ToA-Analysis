source("R/plot_theme.R")

briefing_charts <- function(countries, program, finance) {
  payments <- finance[program_id %in% program[source_id=="us_sector_review",id] &
    measure=="disbursement" & eligible_for_summary & !is.na(usd),
    .(value=sum(usd)/1e6),by=.(iso3,year=flow_year)]
  render <- function(code) {
    rows <- payments[iso3==code][order(year)]
    if (!nrow(rows)) return(NULL)
    figure <- ggplot(rows,aes(year,value)) +
      geom_segment(aes(xend=year,y=0,yend=value),colour="#aac9c3",linewidth=.6) +
      geom_point(size=2,colour="#18605b") +
      scale_x_continuous(breaks=scales::breaks_pretty(5),labels=scales::label_number(big.mark="")) +
      scale_y_continuous(labels=scales::label_number(big.mark=",")) +
      labs(x="Fiscal year",y="Current USD, millions") + toa_theme(12)
    path <- tempfile(fileext=".png")
    on.exit(unlink(path))
    ggsave(path,figure,device=grDevices::png,width=5.5,height=2.1,dpi=125,type="cairo",bg="white")
    gsub("\\n","",jsonlite::base64_enc(readBin(path,"raw",n=file.size(path))),fixed=FALSE)
  }
  charts <- parallel::mclapply(countries,render,mc.cores=min(4L,parallel::detectCores()))
  stopifnot(!any(vapply(charts,inherits,logical(1),"try-error")))
  setNames(charts,countries)
}
