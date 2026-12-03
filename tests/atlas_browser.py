"""Exercise the standalone country atlas in Chromium. Requires Python Playwright."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
from threading import Thread
from playwright.sync_api import sync_playwright, expect


def run(path):
    html = path.read_bytes()

    class PageHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/atlas.html":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), PageHandler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"))
        context = browser.new_context(viewport={"width": 1440, "height": 1030}, accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(6000)
        errors, requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: requests.append(r.url))
        url = f"http://127.0.0.1:{server.server_port}/atlas.html"
        assert page.goto(url).ok
        context.set_offline(True)
        node = page.locator

        def pick(term, archive=True):
            node("#search").fill(term)
            node("#search").press("ArrowDown")
            node("#search").press("Enter")
            if archive:
                open_section("researchArchive")

        def open_section(name):
            section = node("#" + name)
            if section.get_attribute("open") is None:
                section.locator(":scope > summary").click()
            if name == "researchArchive":
                expect(node("#funding")).to_be_attached()

        def world_view(reader):
            expect(reader.locator("#countryPage")).to_be_hidden()
            expect(reader.locator("#countryCard")).to_be_hidden()
            rect = reader.locator("#map").bounding_box()
            assert rect == {"x": 0, "y": 0, **reader.viewport_size}, rect
            assert reader.evaluate("document.documentElement.scrollHeight === innerHeight")

        def contains(selector, text):
            expect(node(selector)).to_contain_text(text)

        world_view(page)
        node("#caseShortcut").select_option("MOZ")
        contains("#traceClaims","USD 8,223,869")
        contains("#traceClaims","62 minutes")
        assert node('#traceClaims a[href*="mcc.gov"]').count()
        node("#world").click()
        node("#caseShortcut").select_option("UGA")
        node("#tracePick").select_option("CHN|gcdf-36216")
        contains("#traceClaims","440,106,274.2")
        contains("#traceClaims","1,046.41 GWh")
        node("#chinaTraceReview > summary").click()
        node("#chinaTraceReview .trace-review > details").first.locator("summary").first.click()
        contains("#chinaTraceReview","Post-completion host performance review found")
        assert node('#chinaTraceReview a[href*="oag.go.ug"]').count()
        node("#world").click()
        node("path[data-code=BRA]").first.click()
        contains("#countryName", "Brazil")
        node("#map").evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
        assert node("#map").bounding_box()["width"] < page.viewport_size["width"] / 1.5
        assert node("#map").bounding_box()["x"] < node("#countryCard").bounding_box()["x"]
        expect(node("#evidence")).to_be_empty()
        expect(node("#countryChart svg")).to_be_visible()
        contains("#legend", "Cumulative")
        pick("MOZ", archive=False)
        contains("#selectedProgram", "62 minutes")
        assert node("#selectedProgram .sumPair strong").last.get_attribute("title") == "$200,221,659.00"
        assert node("#selectedProgram .impactNote a").first.get_attribute("href").startswith("https://")
        node("#fiscalYear").select_option("2012")
        def exact(selector):
            return node(selector + " .sumPair strong").evaluate_all("els => els.map(e => e.title)")
        assert exact("#countryStats") == ["$432,578,520.00","$2,372,580,286.00"]
        assert exact("#selectedProgram") == ["$52,730,961.00","$78,272,806.00"]
        def ticks(parent):
            return node(parent+" svg text").all_text_contents()
        assert ticks("#countryChart") == ticks("#selectedProgram")
        assert node("#countryChart svg").bounding_box()["width"] == node("#selectedProgram svg").bounding_box()["width"]
        node("#programScale").click()
        assert ticks("#countryChart") != ticks("#selectedProgram")
        node("#programScale").click()
        node("#displayMeasure").select_option("annual")
        assert node("#countryChart rect").count() and not node("#countryChart circle").count()
        node("#displayMeasure").select_option("cumulative")
        assert node("#countryChart circle").count() and not node("#countryChart rect").count()
        node("#withResults").check()
        assert 1 <= node("#programPick option").count() < 100
        node("#withResults").uncheck()
        node("#programSearch").fill("nonexistent-program-wxyz")
        contains("#selectedProgram", "No matching program")
        node("#programSearch").fill("rehabilitation/construction of roads")
        expect(node("#programPick")).to_be_enabled()
        assert exact("#selectedProgram") == ["$26,650,837.00","$53,519,614.00"]
        open_section("dollarValues")
        contains("#dollarValues table", "$26,650,837.00")
        open_section("researchArchive")
        assert node(".chapter").evaluate_all("(nodes) => nodes.map(n => n.id)") == ["funding", "agencies", "projects", "points"]
        node("#world").click()
        world_view(page)
        pick("HND")
        contains("#countryName", "Honduras")
        assert node('#map [data-code]').evaluate_all("(nodes) => new Set(nodes.map(n => n.dataset.code)).size") == 250
        assert node("#map circle[data-code=GIB]").count() == 1
        for family in ("Atkinson Hyperlegible Next", "EB Garamond", "JetBrains Mono"):
            assert page.evaluate(
                """async family => (await document.fonts.load('400 16px "' + family + '"')).length > 0""",
                family,
            )
        assert 2 <= node("#points li").count() <= 5
        contains("#points", "Puerto Cortés")
        contains("#points", "50 percent reduction")
        contains("#projects .studyCard", "Transportation Project")
        assert node("#points li a[href^='https://']").count() >= 2
        assert node(".fundingPlot").evaluate("(img) => img.complete && img.naturalWidth > 0")
        agency = node(".agencyNode").filter(has=node("summary", has_text="Department of State")).first
        agency.locator(":scope > summary").click()
        agency.get_by_text("Federal funding accounts", exact=False).first.click()
        expect(agency.locator("li").first).to_be_visible()
        expect(agency).to_contain_text("Net disbursements")
        expect(agency.locator('li a[href^="https:"]').first).to_be_visible()
        open_section("contributionDetail")
        contains(".contributorSummary", "$89,191,753.00")
        contains(".vintageCheck", "$121,259,455.00")
        contains(".vintageCheck", "$32,067,702.00 lower")
        state_agency = node('[data-contributor-actor="Department of State"]')
        state_agency.click()
        contains(".trendName", "Department of State")
        node(".actorHistory summary").click()
        contains(".actorHistory table", "$12,686,428.00")
        year_menu = node('[data-contributor-filter=year]')
        source_menu = node('[data-contributor-filter=source]')
        source_menu.select_option("greenbook")
        year_menu.select_option("2020")
        node("[data-more-contributors]").click()
        contains(".actorRank", "-$846,603.00")
        source_menu.select_option("ppi")
        contains(".contributorSummary", "1/6 amounts disclosed")
        contains(".actorRank", "Undisclosed")
        year_menu.select_option("2014")
        contains(".actorRank", "Shares require a positive disclosed total")
        node('[data-contributor-filter=scope]').select_option("all")
        source_menu.select_option("funding_agency")
        contains(".contributorSummary", "All atlas recipients")
        source_menu.select_option("exim")
        year_menu.select_option("all")
        contains(".eximDeals", "Named EXIM authorizations")
        contains(".eximDeals .pager", "1–20 of 11,609")
        node('[data-exim-page="1"]').click()
        contains(".eximDeals .pager", "21–40 of 11,609")
        node('[data-exim-page="-1"]').click()
        contains(".eximDeals .pager", "1–20 of 11,609")
        source_menu.select_option("funding_agency")
        contains(".vintageCheck", "$19,878,894,683.00")
        source_menu.select_option("gates")
        contains(".actorRank", "Gates Foundation")
        contains(".actorRank", "100%")
        source_menu.select_option("funding_agency")
        pick("ATA")
        open_section("contributionDetail")
        contains("#contributionView", "No contributor records")
        pick("Honduras")
        node('#funding [data-history="us_sector_review"]').click()
        contains("#drawerBody", "$121,259,455.00")
        node("#closeDrawer").click()
        node('#points [data-record-id="hnd-cost"]').click()
        contains("#drawerBody", "> $15M / year")
        contains("#drawerBody", "Printed p. 20, Puerto Cortés")
        assert node('#drawerBody a[href^="https://"]').count() >= 1
        node("#drawerBody [data-program]").click()
        contains("#drawerTitle", "Program record")
        node("#closeDrawer").click()

        node("[data-jump=Funding]").click()
        expect(node('#ledger-Funding [data-field="source"]')).to_have_value("ppi")
        contains("#ledger-Funding .pager", "1–6 of 6")
        assert set(node(".sourceLine").all_text_contents()) == {"World Bank PPI"}
        node("button.rowlink").first.click()
        contains("#drawerBody", "Instrument")
        contains("#drawerBody", "Record locator")
        node("#closeDrawer").click()
        open_section("ledger-Programs")
        contains("#ledger-Programs .pager", "1–12 of 1,435")
        node('#ledger-Programs [data-page="1"]').click()
        contains("#ledger-Programs .pager", "13–24 of 1,435")
        node('#ledger-Programs [data-field="provider"]').select_option("CHN")
        contains("#ledger-Programs .pager", "1–7 of 7")
        node('#ledger-Programs [data-field="query"]').fill("missing-source-xy123")
        contains("#ledger-Programs .records", "No records match")
        assert page.get_by_text("Trade context", exact=True).count() == 0

        node("#mapMode").select_option("equity")
        contains("#legend", "No paired amounts")
        assert node("path[data-code=BRA]").first.get_attribute("fill") == "#c3ae83"
        assert node("path[data-code=HND]").first.get_attribute("fill") == "#566f71"
        node("path[data-code=BRA]").first.click()
        contains("#countryName", "Brazil")
        open_section("researchArchive")
        contains(".overviewGrid", "$417.63M")
        contains(".overviewGrid", "$1.59B")
        contains(".overviewGrid", "9 of 31 sponsor records")
        node("#zoomIn").click()
        assert "scale(1.7)" in node("#map > g").get_attribute("transform")
        node("#resetMap").click()
        assert "scale(1)" in node("#map > g").get_attribute("transform")
        node("#mapMode").select_option("coverage")

        page.keyboard.press("/")
        expect(node("#search")).to_be_focused()
        node("#search").fill("xyzzy-no-country")
        contains("#matches", "No matching country")
        pick("GIB")
        contains("#countryName", "Gibraltar")
        pick("Kosovo")
        contains("#location", "XKX")
        pick("ATA")
        contains("#points", "Evaluation coverage")
        expect(node("#points li")).to_have_count(2)
        node('#points a[href="#reviewMethods"]').click()
        assert node("#reviewMethods").evaluate("el => el.open && el.closest('#screening').open")
        expect(node(".fundingPlot")).to_have_count(0)
        open_section("ledger-Programs")
        contains("#ledger-Programs .records", "No program records")
        pick("Kenya")
        hhs = node(".agencyNode").filter(has=node(":scope > summary", has_text="Department of Health and Human Services"))
        hhs.locator(":scope > summary").click()
        cdc = hhs.locator(".treeBranches > details").filter(has=node("summary",has_text="Centers for Disease Control and Prevention"))
        cdc.locator("summary").click()
        expect(cdc.locator("li").first).to_be_visible()
        contains(".overviewGrid", "454,243,778.75")
        node("[data-filter=kenya_debt]").click()
        contains("#ledger-Funding .records", "CNY")
        pick("Ethiopia")
        open_section("ledger-Results")
        node('#ledger-Results [data-field="provider"]').select_option("CHN")
        contains("#ledger-Results .records", "Dire Dawa")
        node("button.rowlink").first.click()
        contains("#drawerBody", "4 hours")
        contains("#drawerBody", "Baseline")
        page.keyboard.press("Escape")
        expect(node("#drawer")).not_to_be_visible()
        with page.expect_download() as download:
            node("#download").click()
        exported = json.loads(download.value.path().read_text())
        assert download.value.suggested_filename == "ETH-country-evidence.json"
        assert exported["federal_disbursements"]["annual"] and exported["federal_disbursements"]["programs"]
        assert exported["iso3"] == "ETH" and exported["code_system"] == "ISO 3166-1"
        assert all(r["iso3"] == "ETH" for k in ["program", "result", "finance"] for r in exported[k])
        used = {r["source_id"] for table in ("program",) for r in exported[table]}
        review = exported["post_completion_review"]
        used.update(row["source_id"] for key in ("programs","searches","reports") for row in review[key])
        china=exported["china_post_completion_review"]
        used.update(row["source_id"] for key in ("programs","searches","reports") for row in china[key])
        assert any(r["case_id"]=="hilton-splash" and r["kind"]=="Financing" for r in exported["project_evidence"])
        profile = exported["us_relationship_profile"]
        used.update(row["source_id"] for key in ("relationships","organizations") for row in profile[key])
        assert "goods" not in profile and "trade" not in profile and "context" not in exported
        used.update(r["source"] for r in exported["us_contributors"]["rows"])
        assert used | {"iso","funding_agency"} == {s["source_id"] for s in exported["sources"]}
        assert any(r["source"]=="funding_agency" for r in exported["us_contributors"]["rows"])
        assert any(r["unit"] == "hours" and r["actual"] == 4 and r["provider"] == "CHN" for r in exported["result"])
        node("#sourcesBtn").click()
        contains("#drawerBody", "political influence")
        node("summary", has_text="Country matching exclusions").click()
        assert node("#drawerBody tbody tr").count() == 116
        assert requests == [url], requests

        node("#closeDrawer").click()
        pick("Mozambique")
        open_section("screening")
        contains(".evaluationReview", "1 of 5")
        assert node(".evalProgram").count() == 5
        contains(".evalReport", "62 minutes")
        assert node(".evalMark").count() == 5
        assert node(".evalReport a").first.get_attribute("href").startswith("https://")
        node("#evaluationCountry").select_option("GHA")
        contains(".evalMatrix", "Crop yields overall")
        contains(".evalReport", "starter pack")
        pick("Burkina Faso")
        contains(".evaluationReview", "Published evaluation found; donor or host role unverified")
        contains("#projects", "15.5 percentage points")
        pick("Antarctica")
        contains(".evaluationReview", "No program")
        assert node(".evalProgram").count() == 0
        pick("Honduras")
        open_section("screening")
        node(".evalProgram summary").first.click()
        contains(".evaluationReview", "No qualifying evaluation found")

        # Start a second reader fully offline, including first paint and font loading.
        mobile = browser.new_context(viewport={"width": 390, "height": 844}, offline=True, reduced_motion="reduce")
        phone = mobile.new_page()
        phone.on("pageerror", lambda e: errors.append(str(e)))
        network = []
        phone.on("request", lambda r: network.append(r.url))
        phone.set_content(html.decode("utf-8"), wait_until="load", timeout=45000)
        world_view(phone)
        phone.locator("#search").fill("MOZ")
        phone.locator("#search").press("Enter")
        assert phone.locator("#map").bounding_box()["x"] < phone.locator("#countryName").bounding_box()["x"]
        expect(phone.locator("#selectedProgram")).to_contain_text("62 minutes")
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
        phone.locator("#search").fill("HND")
        phone.locator("#search").press("ArrowDown")
        phone.locator("#search").press("Enter")
        phone.locator("#researchArchive > summary").click()
        phone.locator("#contributionDetail > summary").click()
        expect(phone.locator(".actorRank")).to_contain_text("85.8%")
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
        phone.locator("#ledger-Funding > summary").click()
        phone.locator('#ledger-Funding [data-field="source"]').select_option("ppi")
        phone.locator("button.rowlink").first.click()
        expect(phone.locator("#drawerTitle")).to_have_text("Funding record")
        phone.locator("#closeDrawer").click()
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not [url for url in network if not url.startswith("data:")], network
        assert not errors, errors
        open_section("researchDetail")

        def research(control):
            return node(f'[data-research="{control}"]')

        research("scope").select_option("all")
        expect(research("status")).to_contain_text("817 records")
        research("next").click()
        expect(research("status")).to_contain_text("21–40")
        research("query").fill("AP088920XA")
        research("results").locator("[data-project-search]").first.click()
        expect(research("dataset")).to_have_value("ranked-live-findings")
        expect(research("results")).to_contain_text("787")
        expect(research("results").locator('a[href^="https:"]').first).to_be_visible()
        research("query").clear()
        research("dataset").select_option("catalogue-search-trail")
        expect(research("status")).to_contain_text("4,902")
        research("dataset").select_option("ranked-country-sector-coverage")
        expect(research("charts").locator("figure").last).to_be_visible()
        research("sector").select_option(index=1)
        expect(research("results").locator("tbody tr").first).to_be_visible()
        assert not errors, errors

        # Exercise the materialized dossier for every selectable map jurisdiction.
        codes = node("#map [data-code]").evaluate_all("(els) => [...new Set(els.map(el => el.dataset.code))]")
        for offset in range(0, len(codes), 10):
            counts = page.evaluate("""codes => codes.map(code => {
                document.querySelector('#map [data-code="' + code + '"]').dispatchEvent(new MouseEvent('click'));
                const region = document.querySelector('#location').textContent;
                const chart = document.querySelector('#countryChart svg, #countryChart .noSpending');
                const program = document.querySelector('#programPick option:checked');
                return region.endsWith(code) && !!chart && (program ?
                    document.querySelector('#selectedProgram .impactHeading')?.textContent === 'Impact' :
                    document.querySelector('.programView').textContent.includes('No named program'));
            })""", codes[offset:offset + 10])
            assert all(counts), (codes[offset:offset + 10], counts)
        assert requests == [url], requests
        assert not errors, errors
        mobile.close()
        context.close()
        browser.close()
        server.shutdown()
    print("Chromium desktop and offline mobile checks passed, including shared program and country scales, exact annual and cumulative figures, linked impacts, map layers, all 250 selectors, "
          "financial totals, results, citations, filtering, pagination, country export and missing data.")


if __name__ == "__main__":
    run(Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts/Trade-over-Aid-Atlas.html"))
