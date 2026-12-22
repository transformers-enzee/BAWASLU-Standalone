"""Release hardening: anchored news follow-ups and nonduplicative presentation.

Synthetic offline evidence only. AI-5's reasoning instruction and legal
retrieval route are intentionally untouched.
"""
from app.dania import api,engine,research_quality as quality


PRIORITIZE="Dari ini, berita mana yang BAWASLU officer perlu prioritaskan untuk diamati"
NEWS="Are there any other recent news that Bawaslu officers should know?"


def prior_news():
    def row(i):
        return {"id":f"WEB-X{i}","type":"PUBLIC_OFFICIAL","read_status":"READ",
                "title":f"Fictional news event {i}","published_at":"2026-12-17",
                "url":f"https://example.go.id/berita/{i}",
                "excerpt":f"A synthetic Bawaslu news report about issue {i} and regional supervision."}
    return {"question":NEWS,"source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
            "used_saved":False,"used_attachment":False,
            "research_trace":{"recent_news":{"status":"READ_SOURCES_AVAILABLE"}},
            "sources":[row(1),row(2),row(3)],
            "answer":{"body":"Report one [[WEB-X1]] and report two [[WEB-X2]] were discussed.",
                      "source_ids":["WEB-X1","WEB-X2"]},
            "searched_at":"2026-12-19T01:00:00Z"}


def cfg(question=PRIORITIZE):
    return {"question":question,"source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
            "recent":False,"reference_turn_id":None,"today":"2026-12-19",
            "response_language":"Indonesian"}


def test_anchored_followup_reuses_only_news_previously_cited():
    old=prior_news()
    assert quality.anchored_news_priority(PRIORITIZE)
    selected=quality.restrict_prior_news(cfg(),[old],[])
    assert selected["_dania_anchored_news"] is True
    assert [s["id"] for s in selected["sources"]]==["WEB-X1","WEB-X2"]
    assert api._prior_public_followup_turn(cfg(),[old],[])["sources"]==selected["sources"]
    assert api.needs_tools(cfg(),selected,[]) is False
    assert "Do not introduce additional articles" in quality.anchored_news_guidance(
        {"_dania_anchored_news":True})
    assert quality.anchored_news_guidance(cfg())==""
    assert not quality.anchored_news_priority("Which new Bawaslu news surfaced today?")


def test_anchored_followup_scope_does_not_cross_permissions_or_topics():
    old=prior_news()
    assert quality.restrict_prior_news(cfg(),[{**old,"used_saved":True}],[]) is None
    assert quality.restrict_prior_news(cfg(),[{**old,"used_attachment":True}],[]) is None
    assert quality.restrict_prior_news(cfg(),[{**old,"source_mode":"SMARTRADAR_ONLY"}],[]) is None
    assert quality.restrict_prior_news(cfg(),[old],[{"id":"FILE-1"}]) is None
    assert quality.restrict_prior_news({**cfg(),"source_mode":"WEB_SMARTRADAR"},[old],[]) is None
    assert quality.restrict_prior_news(cfg(),[{**old,"sources":[{**old["sources"][0],"read_status":"SNIPPET_ONLY"}]}],[]) is None
    assert quality.restrict_prior_news(cfg(),[{**old,"answer":{"body":"An uncited paragraph","source_ids":[]}}],[]) is None
    assert quality.restrict_prior_news(cfg(),[{**old,"question":"What is the capital of France?",
          "research_trace":{}}],[]) is None
    # Explicitly asking for new/current reports restores fresh retrieval.
    new=cfg("From these news items, prioritize but also find new recent news.")
    assert api._prior_public_followup_turn(new,[old],[]) is None
    assert api.needs_tools(new,old,[]) is True


def test_redundant_table_is_hidden_only_if_body_contains_same_rows_and_citations():
    body=(
        "| Category | Handling route |\n"
        "|---|---|\n"
        "| Administrative | Bawaslu decides [[WEB-X1]] |\n"
        "| Criminal | Gakkumdu review [[WEB-X2]] |\n"
        "| Ethics | DKPP referral [[WEB-X3]] |\n"
        "| Dispute | Mediation [[WEB-X4]] |")
    duplicate={"body":body,"table":{"title":"Same categories",
        "columns":["Category","Handling route"],
        "rows":[["Administrative","Bawaslu decides [[WEB-X1]]"],
                ["Criminal","Gakkumdu review [[WEB-X2]]"],
                ["Ethics","DKPP referral [[WEB-X3]]"],
                ["Dispute","Mediation [[WEB-X4]]"]]}}
    assert quality.redundant_structured_table(duplicate,cfg()) is True
    # Keep structured rows intact for exports; only the API hides second display.
    assert len(duplicate["table"]["rows"])==4
    assert quality.redundant_structured_table(duplicate,{**cfg(),"chart_intent":True}) is False
    assert quality.redundant_structured_table(
        {**duplicate,"body":"The categories follow distinct routes."},cfg()) is False
    changed={**duplicate,"table":{**duplicate["table"],
                                 "rows":[["Other A","new"],["Other B","new"],["Other C","new"]]}}
    assert not quality.redundant_structured_table(changed,cfg())
    new_citation={**duplicate,"table":{**duplicate["table"],
                "rows":[["Administrative","[[WEB-UNKNOWN]]"],*duplicate["table"]["rows"][1:]]}}
    assert not quality.redundant_structured_table(new_citation,cfg())


def test_historical_dania_contract_does_not_modify_ai5():
    from app.ai5 import engine as ai5
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert engine.SYSTEM!=ai5.SYSTEM.replace("You are AI-5:","You are DANIA AI:",1)
    presentation=quality.presentation_guidance(cfg())
    assert "do not create a second table" in presentation
    assert "Never impose a fixed word count" in presentation



def test_actual_indonesian_from_these_overrides_generic_recent_news_routing():
    # The production validator marks "berita" recent. Previously that stopped
    # prior-source reuse, invoked fresh WWW search and introduced extra items.
    actual=engine.validate({"question":PRIORITIZE,
        "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"},
        {"role":"Provincial Officer"})
    assert actual["recent"] is True
    old=prior_news()
    turn=api._prior_public_followup_turn(actual,[old],[])
    assert turn is not None and turn["_dania_anchored_news"]
    assert [x["id"] for x in turn["sources"]]==["WEB-X1","WEB-X2"]
    assert api.needs_tools(actual,turn,[]) is False


def test_anchored_news_does_not_promote_unused_sources():
    old=prior_news()
    old["answer"]["source_ids"]=["WEB-X1","WEB-X2","WEB-X3"]
    scoped=quality.restrict_prior_news(cfg(),[old],[])
    assert [r["id"] for r in scoped["sources"]]==["WEB-X1","WEB-X2"]
    assert quality.news_expansion_requested(
        "From these news, prioritize but also find new recent news.")
    assert not quality.news_expansion_requested(PRIORITIZE)
    assert quality.restrict_prior_news(
        cfg("From these news, prioritize but also find new recent news."),
        [old],[]) is None


def test_repetitive_detailed_narrative_collapses_table_without_deleting_rows():
    body=(
        "1. Prioritas sangat tinggi: celah penanganan dugaan pelanggaran "
        "pasca-tahapan. Analisis tahun berjalan berfokus pada registrasi "
        "dan kewenangan institusi yang sesuai. [[WEB-X1]]\\n\\n"
        "2. Prioritas tinggi: netralitas ASN, politik uang, data pemilih "
        "dan tindak lanjut rekomendasi. Pengawasan perlu membedakan "
        "allegation, temuan, laporan dan sanksi. [[WEB-X2]]\\n\\n"
        "3. Prioritas tinggi operasional: penguatan penelusuran dan dokumentasi "
        "dalam program MINGGAR NTT. Bukti dan kronologi harus dicatat "
        "tanpa menganggap pelatihan sebagai perkara nyata. [[WEB-X3]]\\n\\n"
        "4. Prioritas strategis: revisi UU Pemilu dan usulan perubahan "
        "kewenangan. Proposal belum menjadi hukum yang berlaku. [[WEB-X4]]\\n\\n"
        "5. Prioritas kondisional: studi kasus sengketa dukungan calon "
        "perseorangan. Pelajari metode verifikasi ulang dan tenggat yang "
        "benar-benar berlaku. [[WEB-X5]]\\n\\n"
        "Untuk setiap kasus, officer harus memastikan wilayah, tahapan, "
        "identitas, bukti dan jalur pemeriksaan berdasarkan aturan. "
        "Rangkuman ini merupakan prioritas evaluasi, bukan putusan."
    )
    rows=[
        ["1","Celah penanganan dugaan pelanggaran pasca-tahapan; Kalsel","Tinggi"],
        ["2","Netralitas ASN politik uang dan data pemilih; Tangsel","Tinggi"],
        ["3","Penguatan penelusuran dan dokumentasi; NTT","Tinggi"],
        ["4","Revisi UU Pemilu dan usulan perubahan kewenangan","Strategis"],
        ["5","Studi kasus sengketa dukungan calon perseorangan","Kondisional"],
    ]
    response={"body":body,"table":{"columns":["Rank","Berita","Urgensi"],"rows":rows}}
    assert quality.narrative_repeats_table(response,cfg())
    assert len(response["table"]["rows"])==5  # extra detail always retained
    assert not quality.narrative_repeats_table(
        response,cfg("Buat tabel prioritas dari berita ini."))
    assert not quality.narrative_repeats_table(
        {**response,"body":"This is a short overview only."},cfg())
    assert not quality.narrative_repeats_table(
        {**response,"table":{"columns":["Event","Data"],"rows":[
            ["Unknown A","unique"],["Unknown B","unique"],
            ["Unknown C","unique"],["Unknown D","unique"]]}},cfg())
    assert not quality.narrative_repeats_table(response,{**cfg(),"chart_intent":True})
