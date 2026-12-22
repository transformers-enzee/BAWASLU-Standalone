"""Synthetic offline QA for direct official sources and annual chart recovery."""
import gzip
import io
from copy import deepcopy
import httpx
from app.dania import charts,statistics,statistical_leads,statistical_reader,statistical_series,web
from app.dania import research_budget as budget

Q='Analisis perkembangan jumlah penduduk Indonesia berdasarkan statistik resmi BPS dari tahun 2020 hingga 2025.'
DPT='Bandingkan jumlah pemilih terdaftar pada Pemilu 2014, 2019 dan 2024 berdasarkan data resmi KPU. Jelaskan trennya.'
YEARS=[str(n) for n in range(2020,2026)]
# Entirely synthetic test values; no preloaded official statistics.
HTML=('<html><title>Synthetic national population</title><table><tr><th>Metric</th>'+
      ''.join(f'<th>{y}</th>' for y in YEARS)+'</tr><tr><td>Jumlah penduduk pertengahan tahun Indonesia (ribu jiwa)</td>'+
      ''.join(f'<td>{250+n}.000,0</td>' for n in range(6))+'</tr></table></html>').encode()

def pop_source():
    content=statistical_reader.parse(HTML,'text/html','https://bps.go.id/synthetic',Q)
    return {**content,'id':'WEB-SYNTHETIC-POP','url':'https://bps.go.id/synthetic','type':'PUBLIC_OFFICIAL','read_status':'READ'}

def test_expand_range_and_keep_discrete_elections():
    assert statistics.requested_years(Q)==YEARS
    assert statistics.requested_years(DPT)==['2014','2019','2024']
    assert len(statistics.year_dimensions(Q))==6
    assert not statistical_leads.leads('Apa peraturan BAWASLU tentang pemungutan suara?')
    assert not statistical_leads.leads('Bandingkan jumlah penduduk Malaysia 2020 hingga 2025 berdasarkan BPS')
    assert len(statistical_leads.leads(Q))>=3
    assert len(statistical_leads.leads(DPT))==3

def test_verified_population_has_six_real_chart_points():
    source=pop_source()
    recovered=statistical_series.population([source],Q,'2026-12-17','Indonesian')
    assert recovered and not recovered[2]
    answer=recovered[0]
    chart=statistical_series.chart_for_answer(answer,recovered,Q,'Indonesian')[0]
    assert chart['type']=='line'
    assert [p['value'] for p in chart['points']]==[250000000+n*1000000 for n in range(6)]
    assert '5.000.000' in answer['body'] and '2,00%' in answer['body']
    assert not statistical_series.chart_for_answer(answer,recovered,Q+' tanpa grafik','Indonesian')
    answer['table']['rows'][0][-1]=''
    assert not statistical_series.chart_for_answer(answer,recovered,Q,'Indonesian')

def test_population_nonofficial_unread_conflicting_values_not_plotted():
    source=pop_source()
    for field,value in [('url','https://example.com/'),('read_status','SNIPPET_ONLY')]:
        bad={**source,field:value}
        assert statistical_series.population([bad],Q,'2026-12-17','Indonesian') is None
    conflict={**source,'id':'WEB-CONFLICT','excerpt':source['excerpt'].replace('251.000,0','259.000,0')}
    recovered=statistical_series.population([source,conflict],Q,'2026-12-17','Indonesian')
    assert recovered and recovered[2]==['2021']
    assert statistical_series.chart_for_answer(recovered[0],recovered,Q,'Indonesian')[0]['type']=='bar'

def test_targeted_pdf_late_page_and_octet_stream(monkeypatch):
    from reportlab.pdfgen import canvas
    buf=io.BytesIO();doc=canvas.Canvas(buf)
    for i in range(1,18):
        doc.drawString(40,700,'Synthetic report page '+str(i) if i!=16 else 'Synthetic mid-year population table: 250000000 people in 2020.')
        doc.showPage()
    doc.save()
    monkeypatch.setattr(statistical_reader.shared,'addresses',lambda _:['8.8.8.8'])
    def handler(request):
        return httpx.Response(200,headers={'Content-Type':'application/octet-stream'},content=buf.getvalue())
    source={'url':'https://bps.go.id/download','title':'Synthetic','page_hints':[16]}
    out=statistical_reader.read(source,Q,lambda:httpx.Client(transport=httpx.MockTransport(handler)))
    assert out['read_status']=='READ' and '[Page 16]' in out['excerpt']
    assert '250000000' in out['excerpt'] and out['resolved_url'].endswith('#page=16')

def test_compressed_official_html_and_size_limit(monkeypatch):
    monkeypatch.setattr(statistical_reader.shared,'addresses',lambda _:['8.8.8.8'])
    class Raw(httpx.SyncByteStream):
        def __init__(self,raw):self.raw=raw
        def __iter__(self):yield self.raw
    def client(content):
        return httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,headers={'Content-Type':'text/html','Content-Encoding':'gzip'},stream=Raw(gzip.compress(content)))))
    row={'url':'https://bps.go.id/synthetic','title':'Synthetic'}
    assert statistical_reader.read(row,Q,lambda:client(HTML))['read_status']=='READ'
    monkeypatch.setattr(statistical_reader,'MAX_BYTES',1000)
    assert statistical_reader.read(row,Q,lambda:client(b'x'*10000))['read_status']!='READ'

def test_page_fragment_retained_only_for_statistics():
    rows=[{'url':'https://bps.go.id/synthetic.pdf#page=15'},{'url':'https://bps.go.id/synthetic.pdf#page=25'}]
    selected=web._select_candidates([('first',rows)],set(),5,True)
    assert len(selected)==1 and selected[0]['page_hints']==[15,25]
    assert 'page_hints' not in web._select_candidates([('first',rows)],set(),5)[0]

def test_general_www_does_not_inject_statistical_archives_after_provider_failure(monkeypatch):
    seen=[]
    def read(items,*_):
        seen.extend(items)
        return [{**item,'type':'PUBLIC_OFFICIAL','read_status':'READ','excerpt':'Synthetic read evidence.'} for item in items]
    monkeypatch.setattr(web,'_read_batch',read)
    monkeypatch.setattr(web,'scoped_discover',lambda *_:{'status':'TIMEOUT','rows':[]})
    monkeypatch.setattr(web,'evaluate_coverage',lambda dims,*_:[{'name':d['name'],'status':'MISSING','reason':'Synthetic'} for d in dims])
    result=web.research(Q,'synthetic','model','https://example.invalid','2026-12-17',recent=False)
    assert result['status'] in ('TIMEOUT','NO_READABLE_PAGES')
    assert not any(s.get('page_hints') for s in seen)
    assert not any(s.get('basis')=='OFFICIAL_HISTORICAL_ARCHIVE' for s in result['sources'])
    assert all(a['phase']!='statistical archive' for a in result['attempts'])

def test_kpu_national_recap_reconciles_components():
    source={'id':'WEB-SYNTHETIC-DPT','url':'https://www.kpu.go.id/synthetic.pdf','type':'PUBLIC_OFFICIAL','read_status':'READ',
            'excerpt':'[Page 5]\nDalam Pemilu Presiden dan Wakil Presiden Tahun 2014\nLuar Negeri  Jumlah Akhir  Dalam Negeri\nJumlah pemilih terdaftar dalam Daftar Pemilih Tetap (DPT)\nLK  500.000  90.500.000  90.000.000\nPR  600.000  91.600.000  91.000.000\nJML  1.100.000  182.100.000  181.000.000'}
    assert charts._dpt_recap_total(source,'2014')==182100000
    assert charts._metric_observation(source,'2014',182100000,'dpt',DPT)=='national-dpt'
    assert charts._dpt_recap_total(source,'2019') is None
    bad={**source,'excerpt':source['excerpt'].replace('182.100.000','183.100.000')}
    assert charts._dpt_recap_total(bad,'2014') is None
