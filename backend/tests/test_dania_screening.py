"""Deterministic content screening contract tests. Model responses are simulated."""
import io
import pytest
from reportlab.pdfgen import canvas
from fastapi import HTTPException
from app.dania.knowledge import screening,ingestion

def pdf(content):
    stream=io.BytesIO();c=canvas.Canvas(stream)
    for page in content:
        c.drawString(40,700,page);c.showPage()
    c.save();return stream.getvalue()

@pytest.mark.parametrize("filename,content,outcome,category",[
 ("generic.pdf","BAWASLU supervisors have authority to monitor campaign compliance.","RELEVANT","LEGAL"),
 ("sop.pdf","BAWASLU officers must record election supervision incidents using this procedure.","RELEVANT","SOP"),
 ("BAWASLU_HR.pdf","Private unrelated company employee salary, leave and attendance policy.","IRRELEVANT","UNKNOWN"),
 ("commercial.pdf","Retail furniture catalogue with seasonal discounts and shipping prices.","IRRELEVANT","UNKNOWN"),
 ("election.pdf","General election observation framework without a BAWASLU oversight connection.","UNCERTAIN","GUIDANCE"),
 ("ambiguous.pdf","Election oversight study; jurisdiction and intended authority are unclear.","UNCERTAIN","REPORT"),
])
def test_content_routing(filename,content,outcome,category):
    doc=ingestion.extract_document(filename,pdf([content]))
    calls=[]
    def model(system,payload,schema,name,credentials):
        calls.append((system,payload))
        source=payload["passages"][0]
        assert content in source["text"]
        assert filename not in str(payload)
        return {"outcome":outcome,"category":category,"confidence":"HIGH","summary":content,"reason":"Synthetic assessment","indicators":["Institutional context"],"evidence":[{"id":source["id"],"quote":content}]}
    status,assessment=screening.assess(doc["chunks"],model,("fake","test","none"))
    assert status==outcome
    assert assessment["category"]==("OTHER" if category=="UNKNOWN" else category)
    assert screening.complete(status,assessment)
    assert assessment["coverage"]["analysed"]==len(doc["chunks"])
    assert len(calls)==2 and calls[0][0]!=calls[1][0] and calls[0][1]==calls[1][1]
    assert assessment["evidence"][0]["locator"]=="Page 1"

def test_uncertain_on_disagreement_or_fake_evidence():
    text="BAWASLU supervision authority under electoral regulations."
    chunks=ingestion.extract_document("generic.pdf",pdf([text]))["chunks"]
    def model(system,payload,*args):
        return {"outcome":"IRRELEVANT" if "Primary assessor" in system else "RELEVANT","category":"LEGAL","confidence":"HIGH","summary":text,"reason":"Synthetic","indicators":[],"evidence":[{"id":"P1","quote":text}]}
    assert screening.assess(chunks,model,("fake","test","none"))[0]=="UNCERTAIN"
    def fabricated(*args):
        return {"outcome":"IRRELEVANT","category":"UNKNOWN","confidence":"HIGH","summary":text,"reason":"Synthetic","indicators":[],"evidence":[{"id":"P1","quote":"not in the source text"}]}
    with pytest.raises(ValueError,match="Both independent screening passes failed"):
        screening.assess(chunks,fabricated,("fake","test","none"))
    assert not screening.complete("UNCERTAIN",{**fabricated(),"evidence":[]})

def test_all_passages_are_scanned_and_model_failure_is_not_irrelevance():
    chunks=[{"page":i,"locator_kind":"PDF_PAGE","section_label":"","text_content":"passage number "+str(i)+" "+("x"*1500)} for i in range(1,21)]
    covered={"primary":set(),"verifier":set()}
    def model(system,payload,*args):
        key="primary" if "Primary assessor" in system else "verifier"
        if "passages" in payload:
            covered[key].update(p["id"] for p in payload["passages"])
            p=payload["passages"][0]
            quote=p["text"][:25];pid=p["id"]
        else:
            p=payload["sections"][0]["evidence"][0];quote=p["quote"];pid=p["id"]
        return {"outcome":"RELEVANT","category":"GUIDANCE","confidence":"HIGH","summary":"Synthetic","reason":"Synthetic","indicators":[],"evidence":[{"id":pid,"quote":quote}]}
    assert screening.assess(chunks,model,("fake","test","none"))[0]=="RELEVANT"
    assert covered["primary"]==covered["verifier"]=={"P"+str(i) for i in range(1,21)}
    with pytest.raises(ValueError):screening.assess(chunks,lambda *args:None,("fake","test","none"))

def test_corrupt_pdf_is_not_sent_to_model():
    with pytest.raises(HTTPException):ingestion.extract_document("corrupt.pdf",b"%PDF-invalid")

def test_primary_and_independent_verifier_run_concurrently():
    from threading import Barrier
    barrier=Barrier(2,timeout=3)
    content="BAWASLU officers supervise electoral compliance."
    chunks=ingestion.extract_document("screen.pdf",pdf([content]))["chunks"]
    def model(system,payload,*args):
        barrier.wait()
        passage=payload["passages"][0]
        return {"outcome":"RELEVANT","category":"LEGAL","confidence":"HIGH",
                "summary":"Synthetic assessment","reason":"Synthetic agreement",
                "indicators":[],"evidence":[{"id":passage["id"],"quote":content}]}
    status,assessment=screening.assess(chunks,model,("fake","test","none"))
    assert status=="RELEVANT"
    assert assessment["verification"]["outcome"]=="RELEVANT"

@pytest.mark.parametrize("status",["QUEUED","RUNNING","ERROR","INCOMPLETE","BLOCKED"])
def test_noncomplete_states_never_ready(status):
    assert not screening.complete(status,{"category":"LEGAL","summary":"Grounded summary","evidence":[{"quote":"Source excerpt"}]})

def test_completion_requires_category_summary_and_evidence():
    assessment={"category":"LEGAL","summary":"Grounded summary","evidence":[{"quote":"Source excerpt"}]}
    assert screening.complete("RELEVANT",assessment)
    for key,value in (("category","UNKNOWN"),("summary"," "),("evidence",[])):
        assert not screening.complete("RELEVANT",{**assessment,key:value})
