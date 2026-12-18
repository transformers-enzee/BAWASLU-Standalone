"""Dev3 202.6: BAWASLU Web Only final answer must cite real read sources.

No external HTTP, registry access, AI-5 changes or KD access. Synthetic
responses reproduce the short, uncited Indonesian answer seen in live QA.
"""
from app.dania import adaptive_www as adaptive, ai5_brain, web
from app.dania import www_response_quality as quality

Q=("Bagaimana Bawaslu mengawasi kampanye Pemilu di media sosial untuk "
   "mencegah penyebaran hoaks, ujaran kebencian, dan pelanggaran kampanye?")
CFG={"question":Q,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
     "today":"2026-12-18","recent":False,"response_language":"Indonesian",
     "_dania_ai5_brain_active":True,"_dania_bawaslu_web_required":True}
UNCITED={"body":("Bawaslu mengawasi kampanye Pemilu di media sosial melalui "
         "pencegahan dan literasi, pemantauan siber, penerimaan laporan "
         "dan koordinasi penindakan. Informasi teknis harus diverifikasi."),
         "draft":"","table":{},"source_ids":[]}
READ=[
 {"id":"WEB-OFFICIAL-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
  "url":"https://beltimkab.bawaslu.go.id/berita/patroli-siber",
  "excerpt":("Bawaslu Kabupaten Belitung Timur melaksanakan patroli siber "
             "untuk mengawasi kampanye media sosial. Tim memantau Facebook, "
             "Instagram dan TikTok, termasuk konten dugaan hoaks serta "
             "ujaran kebencian. "*14)},
 {"id":"WEB-OFFICIAL-2","type":"PUBLIC_OFFICIAL","read_status":"READ",
  "url":"https://tikep.bawaslu.go.id/berita/pengawasan-media-sosial",
  "excerpt":("Bawaslu Kota Tidore Kepulauan melakukan pengawasan digital "
             "dan pemeriksaan dugaan pelanggaran kampanye di media sosial. "
             "Informasi yang berpotensi melanggar ditindaklanjuti melalui "
             "prosedur dan koordinasi sesuai kewenangan. "*14)}
]
PUBLIC={"status":"READ_SOURCES_AVAILABLE","sources":READ}
CRED=("synthetic-key","synthetic-model","https://invalid.example/v1")


def test_normal_bawaslu_question_requires_readable_citations_without_user_prompt():
    assert web.bawaslu_official_question(Q)
    reasons=ai5_brain.depth_issues(UNCITED,CFG,READ)
    assert reasons and "cite" in reasons[0].lower()
    assert ai5_brain.depth_issues(UNCITED,{**CFG,
           "_dania_bawaslu_web_required":False},READ)==[]


def test_short_uncited_indonesian_result_is_replaced_by_source_grounded_sections(monkeypatch):
    verified={"findings":[
        {"source_id":"WEB-OFFICIAL-1","finding":"Pemantauan dilakukan sebagai bagian dari patroli siber."},
        {"source_id":"WEB-OFFICIAL-2","finding":"Temuan dugaan pelanggaran memerlukan pemeriksaan sesuai aturan."}],
        "overview":"Bawaslu mengawasi media sosial melalui patroli dan pengawasan kampanye.",
        "sections":[
            {"heading":"Pemantauan kampanye digital",
             "explanation":"Patroli siber memeriksa konten kampanye, memilah dugaan informasi menyesatkan, serta mengidentifikasi materi untuk pemeriksaan.",
             "source_ids":["WEB-OFFICIAL-1"]},
            {"heading":"Pemeriksaan dan tindak lanjut",
             "explanation":"Dugaan pelanggaran diperiksa sebelum tindakan lebih lanjut diambil, dengan koordinasi institusi dan perhatian terhadap kewenangan.",
             "source_ids":["WEB-OFFICIAL-2"]}],
        "conclusion":"Pengawasan siber membutuhkan pencatatan dan pemeriksaan bukti."}
    monkeypatch.setattr(quality,"research",lambda *args,**kwargs:verified)
    answer,status,trace=adaptive.finalize(UNCITED,CFG,PUBLIC,READ,"COMPLETE",CRED)
    assert status=="PARTIAL"  # Recovery must not pretend the original passed.
    assert trace["quality_gate"]=="SOURCED_RECOVERY"
    assert "Pemantauan kampanye digital" in answer["body"]
    assert "[[WEB-OFFICIAL-1]]" in answer["body"]
    assert "[[WEB-OFFICIAL-2]]" in answer["body"]
    assert "Bawaslu mengawasi kampanye Pemilu di media sosial melalui pencegahan" not in answer["body"]


def test_unverified_source_free_answer_is_not_published_as_completed(monkeypatch):
    monkeypatch.setattr(quality,"research",lambda *args,**kwargs:None)
    answer,status,trace=adaptive.finalize(UNCITED,CFG,PUBLIC,READ,"COMPLETE",CRED)
    assert status=="PARTIAL"
    assert trace["type"]=="OFFICIAL_WWW_ANSWER_UNVERIFIED"
    assert trace["quality_gate"]=="NO_VERIFIED_CITATIONS"
    assert answer["source_ids"]==[]
    assert "Bawaslu mengawasi kampanye Pemilu di media sosial melalui" not in answer["body"]
    assert "belum berhasil disusun" in answer["body"]


def test_one_shallow_citation_is_retained_as_partial_not_complete(monkeypatch):
    monkeypatch.setattr(quality,"research",lambda *args,**kwargs:None)
    answer={**UNCITED,"body":"Patroli siber dilakukan untuk memantau kampanye. [[WEB-OFFICIAL-1]]",
            "source_ids":["WEB-OFFICIAL-1"]}
    actual,status,trace=adaptive.finalize(answer,CFG,PUBLIC,READ,"COMPLETE",CRED)
    assert status=="PARTIAL"
    assert trace["type"]=="OFFICIAL_WWW_INCOMPLETE"
    assert "[[WEB-OFFICIAL-1]]" in actual["body"]


def test_sufficiently_developed_cited_answer_is_not_overwritten(monkeypatch):
    monkeypatch.setattr(quality,"research",lambda *args,**kwargs:
                        (_ for _ in ()).throw(AssertionError("Unnecessary rewrite")))
    body=("**Pemantauan siber**\n\nBawaslu mendokumentasikan kampanye digital "
          "dan mengidentifikasi dugaan hoaks berdasarkan materi yang ditemukan. "
          "Setiap unggahan perlu dinilai dari tanggal, konteks, dan status "
          "faktanya. [[WEB-OFFICIAL-1]]\n\n"
          "**Penanganan laporan**\n\nLaporan atau temuan pengawasan harus "
          "diperiksa sebelum dinyatakan sebagai pelanggaran. Proses tersebut "
          "mencakup penilaian bukti dan koordinasi sesuai tugas serta "
          "kewenangan lembaga terkait. [[WEB-OFFICIAL-2]]\n\n")*4
    answer={**UNCITED,"body":body,"source_ids":[x["id"] for x in READ]}
    final,status,trace=adaptive.finalize(answer,CFG,PUBLIC,READ,"COMPLETE",CRED)
    assert status=="COMPLETE" and trace is None and final is answer


def test_non_bawaslu_web_questions_keep_original_depth_contract(monkeypatch):
    other={**CFG,"_dania_bawaslu_web_required":False,
           "question":"What is a watershed?"}
    original={"body":"A watershed drains runoff to a common watercourse.",
              "source_ids":[]}
    monkeypatch.setattr(quality,"research",lambda *args,**kwargs:
                        (_ for _ in ()).throw(AssertionError("Unexpected rewrite")))
    final,status,_=adaptive.finalize(original,other,PUBLIC,READ,"COMPLETE",CRED)
    assert final is original and status=="COMPLETE"


def test_source_prefs_still_honor_alternative_publishers_and_cross_country():
    assert not web.bawaslu_official_question(
        "Bagaimana tugas Bawaslu menurut Kompas?")
    assert not web.bawaslu_official_question(
        "Compare Bawaslu responsibilities with neighboring countries")
    assert web.bawaslu_official_entry_points(Q)[0]["url"].startswith(
        "https://beltimkab.bawaslu.go.id/")


def test_last_api_boundary_blocks_uncited_answer_after_recovery_error():
    answer,status,trace=adaptive.official_answer_gate(
        UNCITED,CFG,READ,"COMPLETE")
    assert status=="PARTIAL" and trace["result"]=="BLOCKED_UNCITED_ANSWER"
    assert not answer["source_ids"]
    assert "Bawaslu mengawasi kampanye Pemilu di media sosial melalui" not in answer["body"]
    assert trace["readable_sources"]==2


def test_last_api_boundary_syncs_visible_citations_to_verified_source_ids():
    body=("Bawaslu melakukan patroli siber dalam pengawasan kampanye. "
          "[[WEB-OFFICIAL-1]] "+("Pengawasan dilakukan secara terukur dan "
          "terbatas pada kewenangan hukum yang relevan. "*22)+
          "[[WEB-OFFICIAL-2]]")
    answer={**UNCITED,"body":body,"source_ids":[]}
    checked,status,summary=adaptive.official_answer_gate(
        answer,CFG,READ,"COMPLETE")
    assert status=="COMPLETE"
    assert summary["result"]=="PASSED"
    assert checked["source_ids"]==["WEB-OFFICIAL-1","WEB-OFFICIAL-2"]


def test_last_api_boundary_rejects_hallucinated_tags_and_accepts_original_scoping():
    modified={**UNCITED,"body":"Unverified claim [[WEB-FAKE-CITATION]]",
              "source_ids":["WEB-FAKE-CITATION"]}
    blocked,status,summary=adaptive.official_answer_gate(
        modified,CFG,READ,"COMPLETE")
    assert status=="PARTIAL" and not blocked["source_ids"]
    assert summary["cited_readable_sources"]==0
    other={**CFG,"_dania_bawaslu_web_required":False}
    original,status,summary=adaptive.official_answer_gate(
        modified,other,READ,"COMPLETE")
    assert original is modified and status=="COMPLETE" and summary is None
