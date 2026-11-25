source("R/plot_theme.R")

briefing_charts <- function(countries, program, finance, context, goods) {
  payments <- finance[program_id %in% program[source_id=="us_sector_review",id] &
    measure=="disbursement" & eligible_for_summary & !is.na(usd),
    .(value=sum(usd)/1e6),by=.(iso3,year=flow_year)]
  trade <- goods[,.(value=sum(imports_usd+exports_usd)/1e6),by=.(iso3,year)]
  series <- rbindlist(list(
    payments[,.(iso3,year,value,panel="U.S. disbursements · USD millions",group="Fiscal year")],
    trade[,.(iso3,year,value,panel="U.S. goods trade · USD millions",group="Calendar year")],
    context[,.(iso3,year,value=days,panel="Median logistics lead time · days",
      group=fifelse(source_id=="import","Import","Export"))]))
  render <- function(code) {
    rows <- series[iso3==code]
    if (!nrow(rows)) return(NULL)
    rows[,panel:=factor(panel,levels=unique(series$panel))]
    figure <- ggplot(rows,aes(year,value,colour=group,shape=group)) +
      geom_point(size=2) +
      facet_wrap(vars(panel),scales="free",nrow=1) +
      scale_x_continuous(breaks=scales::breaks_pretty(3),labels=scales::label_number(big.mark="")) +
      scale_y_continuous(labels=scales::label_number(big.mark=",")) +
      scale_colour_manual(values=c("Fiscal year"="#002D74","Calendar year"="#002D74",
        Import="#002D74",Export="#667085"),breaks=c("Import","Export")) +
      scale_shape_manual(values=c("Fiscal year"=16,"Calendar year"=16,Import=16,Export=17),
        breaks=c("Import","Export")) +
      labs(x=NULL,y=NULL) + toa_theme(12) +
      theme(strip.text=element_text(colour="#062135",face="bold"),
        panel.spacing=grid::unit(1.15,"lines"),legend.position=if(any(rows$group=="Import") ||
          any(rows$group=="Export")) "bottom" else "none")
    path <- tempfile(fileext=".png")
    on.exit(unlink(path))
    ggsave(path,figure,device=grDevices::png,width=8.2,height=2.7,dpi=125,type="cairo",bg="white")
    gsub("\\n","",jsonlite::base64_enc(readBin(path,"raw",n=file.size(path))),fixed=FALSE)
  }
  charts <- parallel::mclapply(countries,render,mc.cores=min(4L,parallel::detectCores()))
  stopifnot(!any(vapply(charts,inherits,logical(1),"try-error")))
  setNames(charts,countries)
}
