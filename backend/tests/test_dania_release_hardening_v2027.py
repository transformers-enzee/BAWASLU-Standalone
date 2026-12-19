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


def test_existing_ai5_contract_stays_identical():
    from app.ai5 import engine as ai5
    assert engine.SYSTEM==ai5.SYSTEM.replace("You are AI-5:","You are DANIA AI:",1)
    presentation=quality.presentation_guidance(cfg())
    assert "do not create a second table" in presentation
    assert "Never impose a fixed word count" in presentation
