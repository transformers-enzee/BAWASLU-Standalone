"""DANIA-owned AI-5-style synthesis parity. No AI-5 production module touched."""
import json
from app.dania import ai5_brain as brain, engine, research_budget as budget

EVIDENCE=[{"id":"WEB-QA-ONE","type":"PUBLIC_OFFICIAL",
           "read_status":"READ","url":"https://bawaslu.go.id/berita/test",
           "excerpt":("Materi publik menerangkan penerimaan laporan, pencatatan bukti, "
                      "pemeriksaan awal dan tindak lanjut sesuai kewenangan Bawaslu."),
           "title":"Keterangan tentang tugas pengawasan"}]
CFG={"question":"Apa tugas Bawaslu dalam menangani pelanggaran Pemilu?",
     "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
     "response_language":"Indonesian","today":"2026-12-18",
     "action_mode":"MANAGEMENT","_dania_ai5_brain_active":True}
SHORT={"title":"","draft":"","table":{"title":"","columns":[],"rows":[]},
       "body":"Bawaslu menerima laporan dan menelaah dugaan pelanggaran sebelum ditindaklanjuti. [[WEB-QA-ONE]]",
       "source_ids":["WEB-QA-ONE"],"open_questions":[],"follow_up_suggestions":[]}
LONG={**SHORT,"body":(
    "Bawaslu perlu menerima laporan dugaan pelanggaran dan memastikan informasi "
    "awal dicatat dengan jelas sebagai dasar pemeriksaan. Pemeriksaan memerlukan "
    "bukti yang mendukung dan identifikasi tahapan serta kewenangan yang sesuai. "
    "Temuan pengawasan perlu dibedakan dari laporan masyarakat agar tindak lanjut "
    "tidak salah arah. Petugas harus menelaah fakta yang tersedia sebelum "
    "menyimpulkan suatu kegiatan memerlukan pemeriksaan lebih lanjut. "
    "Pencatatan bukti membantu menjaga akuntabilitas karena setiap tindak lanjut "
    "dapat ditelusuri dari informasi sumber sampai langkah yang dipilih. "
    "Kesesuaian kewenangan menjadi penting supaya penanganan tidak diarahkan "
    "kepada unit yang tidak berwenang. "
    "Dalam hal fakta belum lengkap, penilaian awal sebaiknya membedakan apa "
    "yang telah didokumentasikan dan apa yang masih memerlukan verifikasi "
    "tambahan. Penjelasan ini merupakan penerapan umum dari materi yang dikutip "
    "dan tidak menggantikan pemeriksaan peraturan dan prosedur yang berlaku. "
    "[[WEB-QA-ONE]]"
)}

def test_brain_depth_is_adaptive_and_topic_neutral():
    assert brain.plan(CFG)["depth"]=="explanation"
    assert brain.plan({**CFG,"question":"Compare election disputes in 2019 and 2024"})["depth"]=="analysis"
    assert brain.plan({**CFG,"question":"Apa itu pemilu?"})["depth"]=="direct"
    assert brain.plan({**CFG,"question":"Explain why coastal drainage matters"})["depth"]=="analysis"
    assert brain.plan({**CFG,"question":"Compare population counts and display a bar chart"})["numeric"]
    assert brain.plan({**CFG,"question":"Bagaimana jika terdapat laporan yang belum lengkap?"})["scenario"]
    assert "source IDs only when supplied" in brain.prompt(CFG)
    assert "DANIA's source access" in brain.prompt(CFG)


def test_brain_depth_rewrites_only_supported_brief_www_answers(monkeypatch):
    captured={}
    def model_call(cfg,fn,args,default):
        captured["cfg"]=cfg
        return LONG,"COMPLETE"
    monkeypatch.setattr(budget,"model_call",model_call)
    out,status,issues=engine.ensure_general_answer_quality(
        SHORT,"COMPLETE",dict(CFG),[],EVIDENCE,"READ_SOURCES_AVAILABLE",{},
        "key","model","https://api.example.invalid")
    assert out["body"]==LONG["body"] and status=="COMPLETE" and not issues
    assert any("disproportionately brief" in x for x in captured["cfg"]["answer_quality_requirements"])
    assert "[[WEB-QA-ONE]]" in out["body"]


def test_brain_keeps_original_on_depth_retry_failure(monkeypatch):
    monkeypatch.setattr(budget,"model_call",lambda *args:(None,"MODEL_TIMEOUT"))
    out,status,issues=engine.ensure_general_answer_quality(
        SHORT,"COMPLETE",dict(CFG),[],EVIDENCE,"READ_SOURCES_AVAILABLE",{},
        "key","model","https://api.example.invalid")
    assert out==SHORT and status=="COMPLETE"
    assert issues and "available evidence does not establish" not in out["body"].lower()


def test_brain_does_not_rewrite_charts_or_other_modes():
    for cfg in [
        {**CFG,"source_mode":"WEB_SMARTRADAR"},
        {**CFG,"source_mode":"SMARTRADAR_ONLY"},
        {**CFG,"mode":"BAWASLU_ACTION"},
        {**CFG,"_dania_ai5_brain_active":False},
        {**CFG,"chart_intent":True},
        {**CFG,"question":"Bandingkan jumlah pemilih dan tampilkan bar chart"},
    ]:
        assert not brain.depth_issues(SHORT,cfg,EVIDENCE)
    assert not brain.depth_issues(SHORT,CFG,[{**EVIDENCE[0],"read_status":"INACCESSIBLE"}])
    assert not brain.depth_issues(SHORT,CFG,[{**EVIDENCE[0],"duplicate_of":"WEB-DUPLICATE"}])


def test_brain_prompt_integrates_into_dania_model_request_without_ai5_api(monkeypatch):
    sent=[]
    class Reply:
        status_code=200
        def json(self):
            return {"status":"completed","output":[{"type":"message","content":[{"type":"output_text",
                "text":json.dumps(SHORT)}]}]}
    class Client:
        def __init__(self,**kwargs):self.kwargs=kwargs
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def post(self,url,json,headers):
            sent.append({"url":url,"body":json,"headers":headers})
            return Reply()
    monkeypatch.setattr(engine.httpx,"Client",Client)
    answer,status=engine.generate(dict(CFG),[],EVIDENCE,
        "READ_SOURCES_AVAILABLE",{},"test-key","test-model","https://api.example.invalid")
    assert status=="COMPLETE" and answer["body"]==SHORT["body"]
    assert sent and sent[0]["body"]["model"]=="test-model"
    system=sent[0]["body"]["input"][0]["content"]
    assert system.startswith("You are DANIA AI")
    assert "DANIA reasoning discipline" in system
    assert "Use source IDs only when supplied" in system
    context=json.loads(sent[0]["body"]["input"][1]["content"])
    assert context["dania_reasoning_plan"]["depth"]=="explanation"
    assert context["source_mode"]=="WEB_ONLY"
    assert context["sources"][0]["eligible"] is True
    assert "ai5_open_ended_answer" not in str(sent[0]["body"])


def test_brain_no_fake_citations_or_padding_when_no_evidence():
    assert not brain.depth_issues(SHORT,CFG,[])
    invalid={**SHORT,"body":"Only one brief unsupported claim. [[FAKE-0001]]"}
    assert not brain.depth_issues(invalid,CFG,EVIDENCE)
