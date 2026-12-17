"""DANIA Dev3 research routing and source-policy acceptance contracts."""
import unittest
from app.dania import research_policy as policy
from app.dania.knowledge import public_plan


class ResearchPolicyTests(unittest.TestCase):
    def test_legal_priority_and_spoofing(self):
        urls = ["https://example.org", "https://kpu.go.id/rules",
                "https://peraturan.bpk.go.id/rule", "https://www.bawaslu.go.id/law",
                "https://jdih.bawaslu.go.id/rule", "https://jdih.bawaslu.go.id.example.org/rule"]
        self.assertEqual([policy.official_legal_rank(u) for u in urls], [4,3,2,1,0,4])
        self.assertTrue(policy.legal_topic("What are BAWASLU rules?"))
        self.assertFalse(policy.legal_topic("Tell me about coffee"))

    def test_default_and_explicit_weights(self):
        self.assertEqual(policy.DEFAULT_WEIGHTS, {"WWW":80,"KD":10,"SMARTRADAR":10})
        self.assertEqual(policy.source_weights(), {"WWW":100,"KD":0,"SMARTRADAR":0})
        self.assertEqual(policy.source_weights(document=True)["KD"],80)
        self.assertEqual(policy.source_weights(monitoring=True)["WWW"],90)
        for mode,key in [("PDF_ONLY","KD"),("WWW_ONLY","WWW"),("SMARTRADAR_ONLY","SMARTRADAR")]:
            weights=policy.source_weights(explicit=mode)
            self.assertEqual(weights[key],100)
            self.assertEqual(sum(weights.values()),100)

    def test_default_only_routes_relevant_monitoring(self):
        self.assertTrue(policy.default_monitoring("Analyse saved SmartRadar records"))
        self.assertTrue(policy.default_monitoring("Analisis data pemantauan"))
        self.assertFalse(policy.default_monitoring("What is social listening?"))
        self.assertFalse(policy.default_monitoring("What are BAWASLU legal duties?"))

    def test_document_public_plan_never_exports_private_text(self):
        token="PRIVATE_USER_XYZ_987654"
        result=public_plan.plan("Public authoritative guidance on institutional procedures",
            "Based on "+token+".pdf explain digital evidence verification",
            [{"excerpt":"BAWASLU digital evidence, verification and screenshots; "+token}])
        self.assertTrue(result)
        text=" ".join(query for _,query in result)
        self.assertNotIn(token,text)
        self.assertIn("jdih.bawaslu.go.id",text)
        self.assertIn("bukti elektronik",text)


if __name__=="__main__":
    unittest.main()


def test_explicit_source_only_does_not_cross_source_boundary(monkeypatch):
    import uuid
    import pytest
    from fastapi import HTTPException
    from app.dania import api, state
    from app.dania.knowledge import chat as knowledge_chat
    grant = {"role":"National Leadership","status":"Active","geographic_scope":"Nationwide",
             "permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *a:grant)
    monkeypatch.setattr(api,"has",lambda *a:True)
    monkeypatch.setattr(knowledge_chat,"maybe_answer",lambda *a,**k:None)
    user=type("User",(),{"id":843})()
    cid=str(uuid.uuid4())
    calls=[]
    def research(*a):
        calls.append("web")
        return {"status":"NO_READABLE_PAGES","sources":[],"as_of":None,"attempts":[]}
    monkeypatch.setattr(api.web,"research",research)
    monkeypatch.setattr(state,"attachments_for",lambda *a:[])
    with pytest.raises(HTTPException) as exc:
        api.chat({"question":"Explain this PDF only","sourceMode":"DEFAULT","conversationId":cid},user,object())
    assert exc.value.status_code==422
    assert not calls
    monkeypatch.setattr(state,"attachments_for",lambda *a:[{"id":"PDF-ABC","type":"ATTACHMENT_PDF","title":"Synthetic confidential PDF","excerpt":"Private content"}])
    packets=[]
    def generate(cfg,history,sources,*a):
        packets.append((cfg,history,sources))
        return {"body":"Synthetic answer","draft":"","source_ids":[],"table":{"title":"","columns":[],"rows":[]},"open_questions":[],"follow_up_suggestions":[]},"COMPLETE"
    monkeypatch.setattr(api.engine,"generate",generate)
    api.chat({"question":"Explain the topic WWW only","sourceMode":"DEFAULT","conversationId":cid},user,object())
    assert calls==["web"]
    assert packets[-1][2]==[]
    api.chat({"question":"Explain the topic PDF only","sourceMode":"DEFAULT","conversationId":cid},user,object())
    assert calls==["web"]
    assert packets[-1][0]["source_weights"]["KD"]==100
    assert packets[-1][1]==[]
    assert [row["id"] for row in packets[-1][2]]==["PDF-ABC"]
