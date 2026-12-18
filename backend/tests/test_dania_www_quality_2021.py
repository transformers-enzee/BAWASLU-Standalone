"""Build 202.1: WWW-only source-backed research depth and visible-answer QA.

All articles below are synthetic, openly marked test fixtures; these tests
exercise DANIA's actual answer formatting/API path but do not claim live WWW
provider access or establish substantive legal/electoral facts.
"""
from types import SimpleNamespace
import uuid
import re
import pytest
from app.dania import adaptive_www as adaptive, www_response_quality as quality
from app.dania import web, api, engine, sentiment
from app.dania.knowledge import api as kd

TODAY="2026-12-18"
KEYS=("synthetic-test-key","test-model","https://api.test.invalid")
Q_DUTIES="Apa tugas Bawaslu dalam menangani pelanggaran Pemilu?"
Q_INTEGRITY="Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage."
Q_CLIMATE="Jelaskan bagaimana kota pesisir Indonesia dapat mengurangi risiko banjir dan dampaknya terhadap masyarakat."
PERIOD={"start":"2026-11-19","end":TODAY,"kind":"DEFAULT_30_DAYS"}

def page(prefix,n,title,text,*,official=True):
    host=("bawaslu"+str(n)+".go.id" if official else "berita"+str(n)+".co.id")
    return {"id":f"WEB-{prefix}{n}","type":"PUBLIC_OFFICIAL" if official else "PUBLIC_REPORT",
        "url":f"https://{host}/research/{prefix.lower()}{n}",
        "title":title,"published_at":"2026-12-12",
        "read_status":"READ","excerpt":text,"sentiment_article_text":text}

DUTIES=[
 page("B",1,"Pengawasan laporan masyarakat",
      "Materi pengawasan menyebut Bawaslu menerima laporan dugaan pelanggaran Pemilu, mencatat materi laporan, dan memeriksa informasi pendukung sebelum tindak lanjut."),
 page("B",2,"Pemeriksaan awal dugaan pelanggaran",
      "Pedoman pengawas membedakan temuan pengawasan dari laporan masyarakat dan menjelaskan perlunya pemeriksaan atas dugaan pelanggaran sesuai kewenangan."),
 page("B",3,"Koordinasi penanganan dugaan pelanggaran",
      "Uraian kelembagaan menjelaskan tindak lanjut dan koordinasi penanganan dugaan pelanggaran sesuai tahapan, yurisdiksi, dan ketentuan yang berlaku."),
]
INTEGRITY=[
 page("E",1,"Laporan tentang netralitas petugas pemilihan",
      "Sebuah pemberitaan mengutip perhatian masyarakat terhadap netralitas aparat dalam penyelenggaraan dan pengawasan pemilihan.",official=False),
 page("E",2,"Ulasan transparansi penghitungan suara",
      "Pemberitaan lain membahas pentingnya keterbukaan pencatatan serta pemeriksaan hasil penghitungan suara.",official=False),
 page("E",3,"Wawancara mengenai politik uang",
      "Liputan wawancara memuat pernyataan tentang kekhawatiran atas politik uang dan keadilan kegiatan kampanye.",official=False),
 page("E",4,"Penanganan laporan dan proses pemeriksaan",
      "Pembaruan kelembagaan menguraikan bahwa penanganan dugaan pelanggaran membutuhkan catatan fakta dan pemeriksaan bukti.",official=True),
]
CLIMATE=[
 page("C",1,"Pengelolaan drainase perkotaan",
      "Dokumen penelitian perkotaan menjelaskan peran drainase dan pemeliharaan saluran air untuk mengurangi genangan dan gangguan akses warga."),
 page("C",2,"Perlindungan kawasan pesisir",
      "Kajian kawasan pesisir menguraikan bahwa vegetasi mangrove dapat melindungi sebagian pesisir dan mendukung pemulihan lingkungan setempat."),
 page("C",3,"Peringatan dini banjir",
      "Panduan kesiapsiagaan menjelaskan pentingnya peringatan dini, jalur evakuasi, dan koordinasi warga ketika kondisi banjir memburuk."),
]

def fixture_model(system,payload,schema,name,creds):
    assert name=="dania_www_research_quality_2021"
    sources=payload["sources"]
    english=payload["answer_language"]=="English"
    items=[]
    for source in sources:
        quote=source["text"].split(". ")[0].rstrip(".")+"."
        items.append({"source_id":source["source_id"],"quote":quote,
            "finding":quote})
    if english:
        overview=("The retrieved reporting describes distinct election-integrity concerns "
                  "around institutional neutrality, transparency of vote counting, "
                  "campaign fairness and how allegations are reviewed. These are "
                  "documented themes in the cited articles, not a measured national "
                  "ranking of the most common opinions.")
        sections=[
          {"heading":"Institutional neutrality and accountability",
           "explanation":("One report raises questions about how the election administration "
               "maintains institutional neutrality. This matters because public confidence "
               "depends on decisions being attributable to evidence and official responsibilities."),
           "source_ids":[sources[0]["source_id"]]},
          {"heading":"Transparency of the counting process",
           "explanation":("The counting-related report focuses on transparent recording and "
               "checking of results. The relevant oversight issue is whether information "
               "can be compared and reviewed, rather than whether a news allegation alone "
               "proves that counting was incorrect."),
           "source_ids":[sources[1]["source_id"]]},
          {"heading":"Campaign fairness and complaint handling",
           "explanation":("Reporting about money politics highlights public worries about "
               "campaign fairness, while institutional reporting highlights evidence checks "
               "when handling allegations. They address distinct points in the electoral "
               "oversight process and should not be combined into a single verified incident."),
           "source_ids":[sources[2]["source_id"],sources[3]["source_id"]]},
        ]
        conclusion=("Across these sources, officers can distinguish reported public concerns "
                    "from formally verified incidents and prioritize checking the original "
                    "evidence, applicable procedures and the date of each account.")
    else:
        if "Bawaslu" in payload["question"]:
            overview=("Bawaslu bertugas melakukan pengawasan terhadap dugaan pelanggaran Pemilu, "
                     "termasuk menerima informasi atau laporan, menelaah fakta yang disampaikan, "
                     "dan memastikan tindak lanjut melalui prosedur serta kewenangan yang berlaku. "
                     "Pengawasan dan penanganan dugaan pelanggaran harus dibedakan dari putusan "
                     "bahwa suatu pelanggaran telah terbukti.")
            sections=[
              {"heading":"Penerimaan laporan dan pengumpulan informasi",
               "explanation":("Materi pengawasan menjelaskan peran penerimaan laporan dugaan pelanggaran "
                  "beserta pencatatan informasi dan bukti pendukungnya. Tahap ini penting untuk "
                  "memastikan pengaduan memiliki jejak administrasi yang dapat diperiksa oleh petugas."),
               "source_ids":[sources[0]["source_id"]]},
              {"heading":"Pemeriksaan awal dan verifikasi dugaan",
               "explanation":("Pedoman pengawas membedakan temuan yang diperoleh petugas dari laporan "
                  "yang masuk dari masyarakat. Setiap dugaan memerlukan pemeriksaan yang sesuai "
                  "dengan kewenangan dan dasar faktualnya sebelum diputuskan penanganan lebih lanjut."),
               "source_ids":[sources[1]["source_id"]]},
              {"heading":"Tindak lanjut dan koordinasi",
               "explanation":("Bahan kelembagaan mengaitkan tindak lanjut penanganan dugaan pelanggaran "
                  "dengan tahapan dan wilayah kewenangan yang tepat. Koordinasi perlu ditelusuri "
                  "melalui dokumen penanganan agar perkembangan laporan dapat diawasi secara akuntabel."),
               "source_ids":[sources[2]["source_id"]]},
            ]
            conclusion=("Dalam praktik pengawasan, petugas perlu membedakan dugaan dari hasil "
                "pemeriksaan serta mendokumentasikan alasan dan bukti untuk setiap tindak lanjut.")
        else:
            overview=("Kota pesisir dapat mengurangi dampak banjir melalui kombinasi pembenahan "
                "drainase, perlindungan lingkungan pesisir, serta kesiapsiagaan masyarakat. "
                "Setiap pendekatan menangani risiko yang berbeda sehingga diperlukan penyesuaian "
                "dengan kondisi wilayah dan kemampuan pelaksana setempat.")
            sections=[
              {"heading":"Pengelolaan saluran air",
               "explanation":("Penelitian perkotaan menjelaskan bahwa perawatan saluran dan pengelolaan "
                 "drainase membantu membatasi genangan yang menghambat kegiatan warga. "
                 "Kebutuhan penanganan bergantung pada kondisi infrastruktur dan lokasi permukiman."),
               "source_ids":[sources[0]["source_id"]]},
              {"heading":"Perlindungan wilayah pesisir",
               "explanation":("Kajian pesisir mengaitkan vegetasi mangrove dengan perlindungan sebagian "
                 "kawasan dan pemulihan lingkungan. Namun manfaat tersebut perlu dipertimbangkan "
                 "bersama kondisi pantai dan tekanan lingkungan yang berbeda di setiap lokasi."),
               "source_ids":[sources[1]["source_id"]]},
              {"heading":"Kesiapsiagaan dan peringatan dini",
               "explanation":("Panduan kesiapsiagaan menekankan peringatan dini, kesiapan jalur evakuasi "
                 "dan koordinasi warga. Pendekatan ini bertujuan mengurangi risiko terhadap "
                 "keselamatan ketika banjir terjadi meskipun perlindungan fisik telah disiapkan."),
               "source_ids":[sources[2]["source_id"]]},
            ]
            conclusion=("Pemilihan tindakan paling tepat memerlukan penilaian kondisi drainase, "
                        "kerentanan pesisir dan kapasitas evakuasi di wilayah yang bersangkutan.")
    return {"findings":items,"overview":overview,"sections":sections,"conclusion":conclusion}

def qa_result(monkeypatch,question,sources,language,special=None):
    monkeypatch.setattr(sentiment,"_model",fixture_model)
    cfg={"question":question,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
         "today":TODAY,"response_language":language}
    original={"body":"Jawaban awal masih singkat." if language=="Indonesian" else "Initial short response.",
              "source_ids":[],"table":{},"open_questions":[]}
    result,status,trace=adaptive.finalize(original,cfg,
        {"status":"READ_SOURCES_AVAILABLE"},sources,"PARTIAL",KEYS,
        special=special,metrics={"status":"CLASSIFIER_UNAVAILABLE"} if special else None,
        period=PERIOD if special else None)
    assert status=="PARTIAL"
    assert trace["type"]=="WWW_DEEP_RESEARCH"
    assert trace["sections"]>=3
    assert len(result["source_ids"])>=3
    assert len(result["body"].split())>140
    assert not re.search(r"(?i)research basis|dasar analisis|asas analisis|verification is pending",result["body"])
    for sid in result["source_ids"]:
        assert f"[[{sid}]]" in result["body"]
    return result

def test_qa_bawaslu_duties_with_detailed_answer(monkeypatch):
    result=qa_result(monkeypatch,Q_DUTIES,DUTIES,"Indonesian")
    assert "Penerimaan laporan" in result["body"] and "Pemeriksaan awal" in result["body"]
    print("\n=== QA 1 WWW BAWASLU DUTIES (SYNTHETIC VERIFIED-PASSAGE FIXTURE) ===\n"+
          result["body"]+"\n=== END QA 1 ===")

def test_qa_election_integrity_research_and_citations(monkeypatch):
    result=qa_result(monkeypatch,Q_INTEGRITY,INTEGRITY,"English",special="discourse")
    assert "Campaign fairness" in result["body"] and "Transparency" in result["body"]
    assert "not a measured national" in result["body"]
    print("\n=== QA 2 WWW ELECTION INTEGRITY (SYNTHETIC VERIFIED-PASSAGE FIXTURE) ===\n"+
          result["body"]+"\n=== END QA 2 ===")

def test_qa_general_research_non_electoral_topic(monkeypatch):
    result=qa_result(monkeypatch,Q_CLIMATE,CLIMATE,"Indonesian")
    assert "drainase" in result["body"] and "Kesiapsiagaan" in result["body"]
    print("\n=== QA 3 WWW COASTAL CLIMATE (SYNTHETIC VERIFIED-PASSAGE FIXTURE) ===\n"+
          result["body"]+"\n=== END QA 3 ===")

def test_unknown_citations_and_invented_figures_are_rejected(monkeypatch):
    def unsafe(system,payload,schema,name,creds):
        x=fixture_model(system,payload,schema,name,creds)
        x["findings"].append({"source_id":"WEB-FAKE","quote":"invented","finding":"Wrong claim"})
        x["sections"][0]["source_ids"]=["WEB-FAKE"]
        x["sections"][1]["explanation"]+=" 99999 violations were established."
        return x
    monkeypatch.setattr(sentiment,"_model",unsafe)
    result=quality.research(INTEGRITY,Q_INTEGRITY,"English",KEYS,TODAY,period=PERIOD)
    assert "WEB-FAKE" not in [x["source_id"] for x in result["findings"]]
    assert all("WEB-FAKE" not in x["source_ids"] for x in result["sections"])
    assert not any("99999" in x["explanation"] for x in result["sections"])

def test_default_mode_permissions_and_simple_question_are_untouched(monkeypatch):
    cfg={"question":Q_DUTIES,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY"}
    assert adaptive.applies(cfg,[],True)
    assert not adaptive.applies({**cfg,"source_mode":"WEB_SMARTRADAR"},[],True)
    assert not adaptive.applies({**cfg,"source_mode":"SMARTRADAR_ONLY"},[],True)
    assert not adaptive.applies({**cfg,"reference_turn_id":"a"*32},[],True)
    assert quality.depth("What is a watershed?")==0
    assert quality.depth(Q_DUTIES)>0

def test_no_internally_worded_fallback_without_sources(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",lambda *a:None)
    cfg={"question":Q_DUTIES,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
         "today":TODAY,"response_language":"Indonesian"}
    a,_,trace=adaptive.finalize({"body":"","source_ids":[]},cfg,
        {"status":"TIMEOUT","sources":[]},[],"PARTIAL",KEYS)
    assert trace and not a["source_ids"]
    assert "Telaah pertanyaan" not in a["body"]
    assert "Dasar analisis:" not in a["body"]
    assert "Belum dapat memberikan jawaban" in a["body"]
