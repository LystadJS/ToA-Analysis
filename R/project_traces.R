# A trace joins claims by a named intervention. Its rows can overlap in scope or
# time (for example, a tranche and a lifetime total), so they have no sum column.
build_project_traces <- function(release, provider_code) {
  tsv <- function(name) fread(file.path("data",name),sep="\t",na.strings="",encoding="UTF-8",integer64="double")
  cases <- tsv("trace_cases.tsv")[provider==provider_code,!"provider"]
  claims <- tsv("trace_claims.tsv")[provider==provider_code,!"provider"]
  if (provider_code=="USA") {
    ranked <- release$evaluation_program
    studies <- release$evaluation_report
    payments <- fread("research/ranked_verified_spending.tsv",encoding="UTF-8")
    observations <- fread("research/ranked_finance_observations.tsv",encoding="UTF-8",integer64="double")
    outcomes <- fread("research/ranked_live_findings.tsv",encoding="UTF-8")
    outcomes[,claim_id:=paste0("research-finding-",.I)]
    outcomes <- outcomes[evidence_type %in% c("Independent final performance evaluation",
      "Independent final component impact evaluation","Independent final impact evaluation","Independent final evaluation",
      "Implementer-commissioned final programme evaluation")]
    keys <- unique(c(payments$project_key,studies$project_key,observations$project_key,outcomes$project_key))
    selected <- ranked[project_key %in% keys]
    stopifnot(setequal(selected$project_key,keys),!anyDuplicated(selected$project_key))
    projects <- selected[,.(iso3,case_id=project_key,title,actor=organization,
      channel="Public development finance",recipient="Implementing organizations in the named country",
      program_id=NA_character_,featured=0L)]
    amounts <- merge(payments,selected[,.(iso3,project_key,locator)],by="project_key")
    paid <- amounts[,.(iso3,case_id=project_key,claim_id="closeout",kind="Receipt",
      measure,amount_cents=round(usd*100),currency="USD",period="Compact closeout",
      statement="MCC reported the amount disbursed for this intervention.",scope,
      source_title="MCC closed compact report",locator=paste("Project results, total disbursed. Financing identifier",locator),url)]
    measured <- studies[,.(iso3,case_id=project_key,claim_id=paste0("study-",report_id),
      kind="Result",measure=method,amount_cents=NA_real_,currency=NA_character_,
      period=timing,statement=summary,scope=paste(scope,limitation),
      source_title=title,locator=evidence,url)]
    measured[claim_id=="study-6163",url:="https://documents.worldbank.org/en/publication/documents-reports/documentdetail/947811468189268752"]
    # These four records are transcribed from primary evidence above with more precise locators.
    repeated <- data.table(project_key=c("exim:PER:AP080938XX","dfc:9000005508","mcc:MOZ:WATER SAN","mcc:GHA:AGRI"),
      measure=c("Cumulative EXIM facility draws","Cumulative OPIC facility draws",rep("Cumulative project disbursements",2)))
    observations[,claim_id:=paste0("research-finance-",.I)]
    observed <- merge(observations[!repeated,on=.(project_key,measure)],selected[,.(project_key,iso3)],by="project_key")
    # Only explicit receipts and draws qualify. Balances, insurance, expenses and loan ceilings retain the source label.
    receipts <- c("Grant disbursements","Fund receipts","Cumulative loan draws","Cumulative facility disbursements",
      "Cumulative project disbursements","Cumulative facility draws at interim date","Single EXIM facility draw",
      "Cumulative GET FiT grant receipts","Cumulative disbursements","Reported cumulative OPIC loan drawdown",
      "Cumulative DFC loan drawdown","Borrower-reported OPIC funding obtained","Reported first DFC loan draw",
      "Bank-reported OPIC financing received","OPIC loan disbursement tranche I","Cumulative cofinanced loan draws",
      "Borrower-reported syndicated loan proceeds","Combined lender disbursement")
    finance_claims <- observed[,.(iso3,case_id=project_key,claim_id,
      kind=fifelse(measure %in% receipts | startsWith(measure,"Net grant disbursements"),"Receipt","Financing"),
      measure,amount_cents=round(amount*100),currency,period,statement=scope,
      scope="The amount applies to the instrument, payee and period described. It may overlap another observation.",
      source_title=sub("^https://([^/]+).*","\\1",source),locator=paste(project_key,measure,period,sep=" · "),url=source)]
    published <- merge(outcomes,selected[,.(project_key,iso3)],by="project_key")
    study_claims <- published[,.(iso3,case_id=project_key,claim_id,kind="Result",measure=evidence_type,
      amount_cents=NA_real_,currency=NA_character_,period="Final evaluation; observation window varies by indicator",
      statement=finding,scope,source_title=evidence_type,locator=paste("Project",project_key,"· published findings"),url)]
    claims <- rbindlist(list(claims,paid,measured,finance_claims,study_claims),use.names=TRUE)
  } else {
    # Preserve every dated underlying receipt and its original currency. Each
    # country can inspect these alongside the additional borrower registers.
    money <- release$finance[measure %in% c("disbursement","borrower-reported drawdown")]
    rows <- merge(release$program[source_id %in% c("gcdf","kenya_debt")],
                  money,by.x="id",by.y="program_id")
    rows <- merge(rows,release$source[,.(source_id,source_title=title,download_url)],by="source_id")
    projects <- unique(rows[,.(iso3,case_id=id,title=name,actor,channel="Official development finance",
      recipient="Project or facility identified in the financing record",program_id=id,featured=0L)])
    amounts <- rows[,.(iso3,case_id=id,claim_id=paste("flow",measure,period_ref,sep="-"),
      kind="Receipt",measure,amount_cents=round(fcoalesce(as.numeric(reported_amount),as.numeric(usd))*100),
      currency=fcoalesce(reported_currency,"USD"),period=period_ref,
      statement=fifelse(source_id=="kenya_debt","Kenya’s Treasury recorded this facility drawdown.",
        "AidData records this dated disbursement in the project documentation."),
      scope="One reported flow. Other payments or costs can fall outside this observation.",
      source_title,locator,url=fcoalesce(citation,download_url))]
    claims <- rbindlist(list(claims,amounts),use.names=TRUE)
  }
  sponsors <- merge(release$program[source_id=="ppi"],
    release$finance[measure=="sponsor equity commitment"],by.x="id",by.y="program_id")
  stakes <- sponsors[,.(iso3,case_id=id,title=name,actor,channel="Infrastructure sponsor equity",
    recipient="Named project at financial close",program_id=id,featured=0L)]
  disclosures <- sponsors[,.(iso3,case_id=id,claim_id="equity",kind="Financing",measure="Sponsor equity at financial close",
    amount_cents=round(usd*100),currency=fifelse(is.na(usd),NA_character_,"USD"),period=period_ref,
    statement=fifelse(is.na(usd),"The workbook lists this sponsor without a dollar amount for its stake.",
      "The workbook discloses the amount of this sponsor’s equity commitment."),
    scope=fifelse(is.na(sponsor_ownership_pct),"Ownership share is undisclosed.",
      paste0("Reported ownership share: ",sponsor_ownership_pct,"%.")),
    source_title="World Bank Private Participation in Infrastructure database",locator,
    url=release$source[source_id=="ppi",download_url][1])]
  disclosures[,scope:=paste(scope,"Cash transferred to the project is unverified by this disclosure. The register includes state-owned sponsors.")]
  inferred <- sponsors[!is.na(implied_sole_sponsor_equity_usd),.(iso3,case_id=id,claim_id="implied-equity",
    kind="Financing",measure="Inferred sole-sponsor equity",amount_cents=round(implied_sole_sponsor_equity_usd*100),
    currency="USD",period=period_ref,statement="The sole named sponsor holds 100% and the workbook gives total project equity.",
    scope="This inference is excluded from directly disclosed sponsor stakes.",source_title="World Bank Private Participation in Infrastructure database",
    locator,url=release$source[source_id=="ppi",download_url][1])]
  claims <- rbindlist(list(claims,disclosures,inferred),use.names=TRUE)
  cases <- unique(rbindlist(list(cases,projects,stakes),use.names=TRUE),by=c("iso3","case_id"))
  setorder(cases,iso3,-featured,title,case_id)
  setorder(claims,iso3,case_id,kind,claim_id)
  stopifnot(!anyDuplicated(claims,by=c("iso3","case_id","claim_id")),
    nrow(claims[!cases,on=.(iso3,case_id)])==0,
    nrow(cases[!claims,on=.(iso3,case_id)])==0,
    all(cases$iso3 %in% release$country$iso3), all(startsWith(claims$url,"https://")),
    nrow(cases[!is.na(program_id)][!release$program,on=.(iso3,program_id=id)])==0)
  release$trace_case <- cases
  release$trace_claim <- claims
  release
}

read_project_traces <- function() {
  provider <- function(database) {
    con <- connect(database)
    on.exit(dbDisconnect(con))
    as.data.table(dbGetQuery(con,"SELECT c.*, t.claim_id,t.kind,t.measure,t.amount_cents,
      t.currency,t.period,t.statement,t.scope,t.source_title,t.locator,t.url
      FROM toa.trace_case c JOIN toa.trace_claim t USING(iso3,case_id)
      ORDER BY c.iso3,c.featured DESC,c.title,c.case_id,t.kind,t.claim_id"))
  }
  rows <- rbindlist(list(USA=provider("toa_us"), CHN=provider("toa_china")),idcol="provider")
  rows[,claim_order:=match(kind,c("Receipt","In-kind receipt","Financing","Result","Review"))]
  setorder(rows,iso3,-featured,title,provider,case_id,claim_order,claim_id)
  rows[,claim_order:=NULL][]
}

trace_markdown <- function(rows) {
  lines <- c("## Project receipts and results","")
  if (!nrow(rows)) return(c(lines,"No individually sourced payment or result has been linked in this register for this country. The financing records and evaluation searches below give the available coverage.",""))
  selected <- unique(rows[featured==1L,.(provider,case_id)])
  for (j in seq_len(nrow(selected))) {
    x <- rows[selected[j],on=.(provider,case_id)]
    lines <- c(lines,paste("###",x$title[1]),"",paste(x$actor[1],"·",x$recipient[1]),"")
    for (i in seq_len(nrow(x))) {
      r <- x[i]
      money <- if (is.na(r$amount_cents)) "" else sprintf("%s %s. ",r$currency,
        formatC(r$amount_cents/100,format="f",digits=2,big.mark=","))
      lines <- c(lines,sprintf("- **%s · %s.** %s%s (%s). %s [%s, %s](%s)",
        r$kind,r$measure,money,r$statement,r$period,r$scope,r$source_title,r$locator,r$url))
    }
    if (!any(x$kind %in% c("Receipt","In-kind receipt"))) lines <- c(lines,"Receipt by a local payee remains unverified in the reviewed records.")
    if (!any(x$kind=="Result")) lines <- c(lines,"A measured change remains unverified in the reviewed records.")
    lines <- c(lines,"")
  }
  c(lines,sprintf("[All %d sourced claims across %d interventions](project_evidence.csv)",
    nrow(rows),uniqueN(rows,by=c("provider","case_id"))),"")
}
