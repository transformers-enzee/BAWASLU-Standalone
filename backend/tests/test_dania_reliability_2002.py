"""Offline regression of slow statistical research and optional charts."""
import io
import threading
import time
import uuid
from types import SimpleNamespace
from app.dania import api,engine,charts,web,research_budget as budget,statistical_reader
from app.dania.knowledge import api as knowledge_api
from test_dania_statistics_2001 import sample,source


def test_bounded_phase_returns_completed_results_and_drops_late_worker():
    release=threading.Event()
    try:
        def work(item):
            if item=='slow':release.wait(2)
            return item
        start=time.monotonic()
        with budget.limit(.3):
            result=budget.ordered(['fast','slow'],work,lambda _: 'UNAVAILABLE',.2,'synthetic')
        assert result==['fast','UNAVAILABLE']
        assert time.monotonic()-start<.8
    finally:release.set()


def test_failed_reader_does_not_abort_other_official_results(monkeypatch):
    rows=[{'url':'https://kpu.go.id/2019','title':'Synthetic 2019','search_dimensions':['2019']}, {'url':'https://kpu.go.id/2024','title':'Synthetic 2024','search_dimensions':['2024']}]
    def read(item,*_):
        if item['url'].endswith('2019'):raise RuntimeError('synthetic corrupt publication')
        return {**item,'read_status':'READ','type':'PUBLIC_OFFICIAL','excerpt':'Synthetic official numerical observation.'}
    monkeypatch.setattr(web,'read_page',read)
    with budget.limit(1):out=web._read_batch(rows,'Bandingkan jumlah pemilih Pemilu 2019 dan 2024')
    assert out[0]['read_status']=='INACCESSIBLE' and not out[0]['excerpt']
    assert out[1]['read_status']=='READ'


def test_pdf_native_bounded_extraction(monkeypatch):
    from reportlab.pdfgen import canvas
    data=io.BytesIO();doc=canvas.Canvas(data)
    doc.drawString(45,700,'Synthetic national DPT statistics 2019: 192100000 registered voters.')
    doc.showPage();doc.save()
    assert statistical_reader.shutil.which('pdftotext'), 'Install poppler-utils for native DANIA PDF regression'
    result=statistical_reader.parse(data.getvalue(),'application/pdf','https://kpu.go.id/synthetic.pdf','Compare registered voters 2019 and 2024')
    assert result and '192100000' in result['excerpt'] and '[Page 1]' in result['excerpt']
    def timeout(*a,**k):raise statistical_reader.subprocess.TimeoutExpired('synthetic',1)
    monkeypatch.setattr(statistical_reader.subprocess,'run',timeout)
    assert statistical_reader.parse(data.getvalue(),'application/pdf','https://kpu.go.id/synthetic.pdf','Compare registered voters') is None


def test_missing_native_pdf_reader_is_safe(monkeypatch):
    monkeypatch.setattr(statistical_reader.shutil,'which',lambda _:None)
    calls=[]
    monkeypatch.setattr(statistical_reader.subprocess,'run',lambda *a,**k:calls.append(a))
    assert statistical_reader.parse(b'%PDF synthetic','application/pdf','https://kpu.go.id/synthetic.pdf','Compare registered voters') is None
    assert calls==[]


def test_degraded_dpt_answer_only_matches_actual_read_official_sources():
    sources,_,q=sample();a=charts.recover_national_dpt(sources,q,'Indonesian')
    assert a and '192.100.000' in a['body'] and '204.200.000' in a['body'] and '2014' in a['body']
    assert charts.build(a,sources,q,'Indonesian')[0]['missing_periods']==['2014']
    sources.append(source(2024,'205.100.000','WEB-CONFLICT-24'))
    a=charts.recover_national_dpt(sources,q,'Indonesian')
    assert '204.200.000' not in a['body'] and '205.100.000' not in a['body']
    assert charts.build(a,sources,q,'Indonesian')==[]
    for s in sources:s['read_status']='SNIPPET_ONLY'
    assert charts.recover_national_dpt(sources,q,'Indonesian') is None


def _request(monkeypatch,generated,*,research_failure=False,chart_failure=False):
    sources,a,q=sample()
    grant={'role':'National Leadership','status':'Active','geographic_scope':'Nationwide','permissions':{'view_intelligence':True}}
    monkeypatch.setattr(api,'profile',lambda *_:grant);monkeypatch.setattr(api,'has',lambda *_:True)
    monkeypatch.setattr(knowledge_api,'knowledge_enabled',lambda:False);monkeypatch.setenv('OPENAI_API_KEY','synthetic')
    def research(*args):
        if research_failure:raise RuntimeError('synthetic research failure')
        return {'status':'READ_SOURCES_AVAILABLE','sources':sources,'as_of':'2026-12-17','attempts':[]}
    monkeypatch.setattr(web,'research',research)
    monkeypatch.setattr(engine,'generate',lambda *args:({**a,'source_ids':[s['id'] for s in sources]},'COMPLETE') if generated else (None,'MODEL_TIMEOUT'))
    monkeypatch.setattr(engine,'review_scope',lambda *_:{'status':'COVERED','missing_requests':[],'items':[]})
    monkeypatch.setattr(engine,'ensure_general_answer_quality',lambda raw,status,*args:(raw,status,[]))
    if chart_failure:
        def fail(*a,**k):raise RuntimeError('synthetic chart failure')
        monkeypatch.setattr(charts,'build',fail)
    return api.chat({'question':q,'sourceMode':'WEB_ONLY','conversationId':str(uuid.uuid4())},SimpleNamespace(id=927004),object())


def test_model_timeout_does_not_force_an_uncited_statistics_template(monkeypatch):
    reply=_request(monkeypatch,False)
    assert reply['synthesis_status']=='PARTIAL'
    assert reply['answer']['body']
    assert '192.100.000' not in reply['answer']['body']
    assert not reply['answer'].get('charts')
    assert not any(str(s).startswith('WEB-ARCHIVE-') for s in reply['answer'].get('source_ids',[]))


def test_optional_chart_exception_retains_complete_answer(monkeypatch):
    reply=_request(monkeypatch,True,chart_failure=True)
    assert reply['synthesis_status']=='COMPLETE'
    assert '192.100.000' in reply['answer']['body']
    assert not reply['answer'].get('charts')


def test_all_research_unavailable_returns_structured_response_not_500(monkeypatch):
    reply=_request(monkeypatch,False,research_failure=True)
    assert reply['synthesis_status']=='PARTIAL'
    assert reply['research_trail']['adaptive_www']['presentation']['original_synthesis_status']=='MODEL_TIMEOUT'
    assert reply['answer']['body'] and reply['research_trail']['sources']==[]
    assert not reply['answer'].get('charts')
