"""Stage-specific official public evidence recovery; no network or live private data in tests."""
from unittest.mock import patch
from app.dania.knowledge import orchestrator as o

TOPIC=o.ELECTION_DUTIES_TOPIC_ID
CREDS=("key","model","base")
PRE="Pengawas melakukan pengawasan pemutakhiran daftar pemilih dan Coklit."
VOTE="Petugas mengawasi pemungutan dan penghitungan suara di TPS."
POST="Pengawas Pemilu sesuai dengan kewenangan melakukan pengawasan tahapan rekapitulasi hasil penghitungan perolehan suara dan penetapan hasil Pemilu."
VIOLATION="Penanganan dugaan pelanggaran Pemilu dilakukan berdasarkan laporan hasil pengawasan."
PPID="Layanan informasi publik mengatur permohonan informasi dan batas waktu."
def row(id_,text):
    return {"id":id_,"group":"WEB","title":"Synthetic public source","url":"https://bawaslu.go.id/synthetic/"+id_,"excerpt":text}

def finding(s):
    return {"group":"WEB","text":s["excerpt"],"evidence":[{"id":s["id"],"quote":s["excerpt"]}]}

def public_section(question,group,rows,*args):
    assert group=="WEB"
    return [finding(s) for s in rows],True


def test_1993_post_election_is_not_counted_as_polling_or_voter_recapitulation():
    assert o.election_stage_coverage([{"text":POST}])=={2}
    assert o.election_stage_coverage([{"text":"Pengawasan pemutakhiran daftar pemilih dan rekapitulasi DPT."}])=={0}
    assert o.election_stage_coverage([{"text":VOTE}])=={1}
    combined={"text":POST+" "+PRE,"evidence":[{"id":"D1","quote":POST},{"id":"W1","quote":PRE}]}
    assert o.election_web_stage_evidence([combined])=={0:{"W1"}}


def test_1993_live_indonesian_question_recovers_missing_stage_with_focused_official_sources():
    calls=[];initial=[row("pre",PRE),row("vote",VOTE),row("violation",VIOLATION)]
    # A broad search may contain many duplicative documents and exhaust its
    # initial twelve read-page slots. Missing-stage evidence must get a slot.
    initial += [row(str(i),PPID) for i in range(9)]
    def read(query,*args):
        calls.append(query)
        assert o.safe_for_public(query) and not o.DOC_HINT.search(query) and not o.PRIVATE_HINT.search(query)
        assert ".docx" not in query
        if query==TOPIC:return {"status":"READ_SOURCES_AVAILABLE","sources":initial,"warnings":[]}
        assert query==o.election_stage_public_query(TOPIC,2)
        assert "rekapitulasi" in query and "JDIH BPK" in query and "dalam bahasa Indonesia" in query
        return {"status":"READ_SOURCES_AVAILABLE","sources":[row("post",POST)],"warnings":[]}
    with patch.object(o,"supplementary_evidence",read),patch.object(o,"mixed_section",public_section),patch.object(o,"election_registry_source",side_effect=AssertionError("No registry fallback needed")):
        status,rows,findings,covered,_=o.supplementary_findings(TOPIC,lambda *a:None,CREDS)
    assert len(calls)==2 and status=="READ_SOURCES_AVAILABLE" and covered
    assert set(o.election_web_stage_evidence(findings))=={0,1,2,3}
    assert len(rows)==4 and len({s["id"] for s in rows})==4
    assert all(e["quote"] in next(s["excerpt"] for s in rows if s["id"]==e["id"]) for f in findings for e in f["evidence"])
    assert not any(PPID in f["text"] for f in findings)


def test_1993_official_registry_abstract_is_live_read_not_title_or_snippet():
    url=o._ELECTION_STAGE_REGISTRY[2]
    assert url=="https://peraturan.bpk.go.id/Details/294178/peraturan-bawaslu-no-4-tahun-2024"
    def page(source):
        assert source["url"]==url
        return {"url":url,"title":"Registry test","read_status":"READ","excerpt":POST+" Status Berlaku."}
    with patch.object(o.web,"read_page",page):
        actual=o.election_registry_source(2)
    assert actual["url"]==url and POST in actual["excerpt"]
    for meta in ({"read_status":"SNIPPET_ONLY","excerpt":POST},
                 {"read_status":"READ","excerpt":"Judul: Pengawasan Rekapitulasi Hasil Pemilu. Nomor 4 Tahun 2024."},
                 {"read_status":"READ","excerpt":POST+" Status Tidak Berlaku."}):
        with patch.object(o.web,"read_page",lambda source:dict(meta,url=url,title="Registry test")):
            assert o.election_registry_source(2) is None


def test_1993_registry_recovers_when_discovery_returns_no_useful_sources():
    initial=[row("pre",PRE),row("vote",VOTE),row("violation",VIOLATION)]
    def read(query,*args):
        return {"status":"READ_SOURCES_AVAILABLE" if query==TOPIC else "NO_READABLE_PAGES","sources":initial if query==TOPIC else [],"warnings":[]}
    registry=row("post",POST);registry["url"]=o._ELECTION_STAGE_REGISTRY[2]
    with patch.object(o,"supplementary_evidence",read),patch.object(o,"mixed_section",public_section),patch.object(o,"election_registry_source",lambda stage:registry if stage==2 else None):
        _,rows,findings,covered,_=o.supplementary_findings(TOPIC,lambda *a:None,CREDS)
    assert covered and set(o.election_web_stage_evidence(findings))=={0,1,2,3}
    assert any(s["url"]==registry["url"] for s in rows)


def test_1993_never_claim_coverage_when_sources_cannot_be_read_or_verified():
    initial=[row("pre",PRE),row("vote",VOTE),row("violation",VIOLATION)]
    def read(query,*args):
        return {"status":"READ_SOURCES_AVAILABLE" if query==TOPIC else "NO_READABLE_PAGES","sources":initial if query==TOPIC else [],"warnings":[]}
    with patch.object(o,"supplementary_evidence",read),patch.object(o,"mixed_section",public_section),patch.object(o,"election_registry_source",lambda stage:None):
        _,_,findings,covered,_=o.supplementary_findings(TOPIC,lambda *a:None,CREDS)
    assert not covered and set(o.election_web_stage_evidence(findings))=={0,1,3}


def test_1993_full_indonesian_docx_answer_includes_post_vote_web_and_no_coverage_notice():
    from contextlib import ExitStack
    from types import SimpleNamespace
    import app.access as access
    from app.dania.knowledge import chat,governance
    filename="BAWASLU_Election_Supervision_Reference.docx"
    question=f"Berdasarkan {filename}, jelaskan tanggung jawab utama petugas BAWASLU sebelum, selama, dan setelah pemilihan. Berikan penjelasan yang rinci beserta contoh praktis."
    vid="11111111-1111-4111-8111-111111111111"
    doc_texts=["Petugas mengawasi pemutakhiran daftar pemilih dan kampanye.","Petugas mengawasi pemungutan dan penghitungan suara di TPS.",
               "Petugas mengawasi rekapitulasi dan penetapan hasil Pemilu.","Petugas menangani dugaan pelanggaran Pemilu sesuai kewenangan."]
    docs=[{"version_id":vid,"document_id":vid,"chunk_id":str(i),"title":"Synthetic election supervision reference","filename":filename,
           "issuer":"Synthetic issuer","document_number":"","version_label":"v1","effective_date":None,"expires_on":None,
           "locator_kind":"SECTION","section_label":"Section "+str(i),"review_status":"APPROVED","authority_rank":1,
           "scope":"NATIONAL","file_format":"DOCX","pages":1,"readable_pages":1,"text_content":t}
          for i,t in enumerate(doc_texts,1)]
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    events=[]
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        events.append("authorization" if verify_only else "DOCX")
        return [] if verify_only else docs
    def read(query,*args):
        assert "DOCX" in events and filename not in query
        if query==TOPIC:
            events.append("WWW")
            return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[row("pre",PRE),row("vote",VOTE),row("violation",VIOLATION)]}
        assert query==o.election_stage_public_query(TOPIC,2)
        events.append("WWW_POST")
        return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[row("post",POST)]}
    def model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            return {"findings":[dict(finding(s),group="DOCUMENTS") for s in packet["sources"]],"limitations":[]}
        if name=="dania_mixed_section_answer":
            return {"findings":[{"text":p["text"],"passage_ids":[p["id"]]} for p in packet["passages"]]}
        if name=="dania_mixed_section_review":
            return {"reviews":[{"id":f["id"],"supported":True} for f in packet["candidates"]],"complete":True}
        if name=="dania_combined_dania_unified_answer":
            # Deliberately return the verified document and public findings
            # rather than inventing a legal synthesis for synthetic fixtures.
            return {"findings":[dict(finding(s),group=s["group"]) for s in packet["sources"]],"limitations":[]}
        if name in ("dania_unified_review","dania_combined_dania_unified_review"):return {"supported":True,"reason":"synthetic"}
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_answer_presentation":return None
        raise AssertionError(name)
    with ExitStack() as stack:
        for target,key,value in ((governance,"retrieve",retrieve),(access,"profile",lambda *a:grant),
                                 (o,"processing_allowed",lambda:True),(o,"_credentials",lambda **kw:CREDS),(o,"supplementary_evidence",read)):
            stack.enter_context(patch.object(target,key,value))
        result=o.answer(SimpleNamespace(rollback=lambda:None,expire_all=lambda:None),SimpleNamespace(id=1),grant,
            {"question":question,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
            {},lambda db:None,call=model,automatic_query=chat.pdf_public_query(question,[{"filename":filename}]))
    assert events.count("DOCX")==1 and events.count("WWW")==1 and events.count("WWW_POST")==1
    assert result["status"]=="COMPLETE" and not result["public_stage_gap"] and result["public_missing_stages"]==[]
    assert set(o.election_web_stage_evidence(result["presentation_findings"]))=={0,1,2,3}
    post_rows=[f for f in result["presentation_findings"] if 2 in o.election_stage_coverage([f])]
    assert any(o.has_document_evidence(f) for f in post_rows)
    assert any(o.has_web_evidence(f) for f in post_rows)
    assert len({f["paragraph"] for f in post_rows})==1
