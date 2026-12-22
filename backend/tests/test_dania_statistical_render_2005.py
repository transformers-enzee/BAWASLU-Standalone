"""Regression for actual official publication evidence and the two live QA questions."""
import io
import uuid
from types import SimpleNamespace
import httpx
from app.dania import api, charts, engine, statistical_archive as archive, statistical_reader, statistical_series, web
from app.dania.knowledge import api as knowledge_api

POP = 'Analisis perkembangan jumlah penduduk Indonesia berdasarkan statistik resmi BPS dari tahun 2020 hingga 2025.'
DPT = 'Bandingkan jumlah pemilih terdaftar pada Pemilu 2014, 2019 dan 2024 berdasarkan data resmi KPU. Jelaskan trennya.'
TODAY = '2026-12-17'
POP_VALUES = [270203900, 272679200, 275719900, 278696200, 281603800, 284438800]
DPT_VALUES = [190307698, 192770611, 204807222]

def public(rows=(), status='NO_READABLE_PAGES'):
    return {'status':status,'sources':list(rows),'as_of':TODAY,'attempts':[]}

def live_dpt():
    return {'id':'WEB-LIVE-KPU-2019','type':'PUBLIC_OFFICIAL','title':'KPU 2019 DPT','url':'https://www.kpu.go.id/koleksigambar/Rilis_Refleksi_2020.pdf','read_status':'READ',
            'excerpt':'Tahun | DPT nasional | Dalam negeri | Luar negeri :: 2019 | 192.770.611 | 190.779.466 | 1.991.145'}

def test_historical_population_publication_line_uses_actual_table_units():
    p=archive.augment(public(),POP,TODAY)
    assert p['status']=='PRIOR_READ_SNAPSHOT'
    assert len(p['sources'])==2
    recovered=statistical_series.population(p['sources'],POP,TODAY,'Indonesian')
    a=recovered[0]
    chart=statistical_series.chart_for_answer(a,recovered,POP,'Indonesian')[0]
    assert chart['type']=='line' and [x['value'] for x in chart['points']]==POP_VALUES
    archive.note(a,p['sources'],'Indonesian')
    assert 'arsip publikasi resmi' in a['body'] and '14.234.900' in a['body']
    assert all(s['read_status']=='SAVED_SNAPSHOT' and s['basis']==archive.BASIS for s in p['sources'])
    assert all('.bps.go.id/' in s['url'] for s in p['sources'])

def test_kpu_missing_years_only_archive_live_2019_wins():
    p=archive.augment(public([live_dpt()],'READ_SOURCES_AVAILABLE'),DPT,TODAY)
    assert [x['archive_periods'] for x in p['sources'] if x.get('basis')==archive.BASIS]==[['2014'],['2024']]
    a=charts.recover_national_dpt(p['sources'],DPT,'Indonesian')
    c=charts.build(a,p['sources'],DPT,'Indonesian')[0]
    assert c['type']=='bar' and [v['value'] for v in c['points']]==DPT_VALUES
    assert c['points'][1]['source_id']=='WEB-LIVE-KPU-2019'
    assert '14.499.524' in a['body'] and 'Pilpres 2014' in a['body']

def test_archive_never_overwrites_conflicts_or_current_or_private_modes():
    q=DPT
    live=live_dpt()
    conflict={**live,'id':'WEB-LIVE-CONFLICT','excerpt':live['excerpt'].replace('192.770.611','193.770.611')}
    p=archive.augment(public([live,conflict],'READ_SOURCES_AVAILABLE'),q,TODAY)
    a=charts.recover_national_dpt(p['sources'],q,'Indonesian')
    v=charts.build(a,p['sources'],q,'Indonesian')[0]
    assert v['missing_periods']==['2019'] and [p['label'] for p in v['points']]==['2014','2024']
    for status in ('PUBLIC_QUERY_BLOCKED','SEARCH_DISABLED','SEARCH_NOT_CONFIGURED','NOT_SELECTED'):
        assert not archive.augment(public(status=status),POP,TODAY)['sources']
    for query in (POP+' data terbaru', POP.replace('Indonesia','Malaysia'), POP+' per provinsi', DPT+' pileg', DPT+' hipotetis', POP.replace('2025','2026')):
        assert not archive.augment(public(),query,TODAY)['sources']

def test_bps_stable_landing_resolves_current_download_and_preserves_locator(monkeypatch):
    from reportlab.pdfgen import canvas
    buf=io.BytesIO();doc=canvas.Canvas(buf)
    doc.drawString(40,720,'Indonesia mid-year population 2020: 270203900 people.')
    doc.showPage();doc.save()
    landing='https://www.bps.go.id/id/publication/2025/06/20/synthetic'
    download='https://web-api.bps.go.id/download.php?f=synthetic-public-link-123456789012345'
    seen=[]
    monkeypatch.setattr(statistical_reader.shared,'addresses',lambda _:['8.8.8.8'])
    def handler(request):
        seen.append(request.headers['Host'])
        if request.headers['Host']=='www.bps.go.id':
            return httpx.Response(200,headers={'Content-Type':'text/html'},content=f'<a href="{download}">Unduh publikasi</a>'.encode())
        return httpx.Response(200,headers={'Content-Type':'application/pdf'},content=buf.getvalue())
    row=statistical_reader.read({'url':landing,'page_hints':[1]},POP,lambda:httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen==['www.bps.go.id','web-api.bps.go.id']
    assert row['read_status']=='READ' and '270203900' in row['excerpt'] and row['resolved_url']==landing
    assert statistical_reader._bps_download(b'<a href="https://evil.test/download.php?f=12345678901234567890">x</a>',landing) is None
    assert statistical_reader._bps_download(f'<a href="{download}">x</a>'.encode(),'https://example.com/publication/x') is None

def request(monkeypatch,question,rows=(),status='NO_READABLE_PAGES'):
    grant={'role':'National Leadership','status':'Active','geographic_scope':'Nationwide','permissions':{'view_intelligence':True}}
    monkeypatch.setattr(api,'profile',lambda *_:grant)
    monkeypatch.setattr(api,'has',lambda *_:True)
    monkeypatch.setattr(knowledge_api,'knowledge_enabled',lambda:False)
    monkeypatch.setenv('OPENAI_API_KEY','synthetic')
    monkeypatch.setenv('BAWASLU_ASSISTANT_WEB_SEARCH','true')
    calls=[]
    def research(*args):
        calls.append(args[0])
        return public(rows,status)
    monkeypatch.setattr(web,'research',research)
    def general_model(cfg,history,sources,*_):
        public_read=[s for s in sources if s.get('read_status')=='READ' and s.get('id')]
        ids=[s['id'] for s in public_read]
        if ids:
            body='The supplied 2019 KPU source records 192.770.611 registered voters. [['+ids[0]+']]'
        else:
            body='No independently read public observations were provided for this numerical request.'
        return {'body':body,'source_ids':ids,'table':{}},'COMPLETE'
    monkeypatch.setattr(engine,'generate',general_model)
    monkeypatch.setattr(engine,'ensure_general_answer_quality',lambda raw,status,*_:(raw,status,[]))
    monkeypatch.setattr(engine,'general_quality_issues',lambda *_:[])
    monkeypatch.setattr(engine,'review_scope',lambda *_:{'status':'COVERED','items':[],'missing_requests':[]})
    reply=api.chat({'question':question,'sourceMode':'WEB_ONLY','conversationId':str(uuid.uuid4())},SimpleNamespace(id=927005),object())
    assert calls==[question]
    return reply

def test_api_bps_question_does_not_invent_archived_statistics_without_read_sources(monkeypatch):
    reply=request(monkeypatch,POP)
    assert reply['synthesis_status']=='COMPLETE' and reply['source_mode']=='WEB_ONLY'
    a=reply['answer']
    assert a['body'] and not a.get('charts')
    assert not a.get('source_ids')
    assert '14.234.900' not in a['body']
    assert reply['research_trail']['read_public_count']==0

def test_api_kpu_question_preserves_read_source_without_forced_chart_or_missing_year(monkeypatch):
    reply=request(monkeypatch,DPT,[live_dpt()],'READ_SOURCES_AVAILABLE')
    a=reply['answer']
    assert reply['synthesis_status']=='COMPLETE'
    assert not a.get('charts')
    assert reply['research_trail']['read_public_count']==1
    assert '192.770.611' in a['body'] and '14.499.524' not in a['body']
    assert 'WEB-LIVE-KPU-2019' in a['source_ids']
    reply=request(monkeypatch,DPT+' Tanpa grafik.',[live_dpt()],'READ_SOURCES_AVAILABLE')
    assert not reply['answer'].get('charts')
    assert '192.770.611' in reply['answer']['body']
