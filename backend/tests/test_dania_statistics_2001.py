"""Synthetic regressions for the Dev3 statistical research/chart failure."""
from copy import deepcopy
import io
from app.dania import charts, statistics, web, export
from app.dania.statistical_reader import parse
from docx import Document
from pypdf import PdfReader


def source(year,value,sid,extra=''):
    return {"id":sid,"type":"PUBLIC_OFFICIAL","read_status":"READ","title":f"Synthetic national register {year}","url":"https://kpu.go.id/synthetic/"+sid,
            "excerpt":f"Pada Pemilu {year}, jumlah Daftar Pemilih Tetap (DPT) tingkat nasional sebanyak {value} pemilih. {extra}"}


def sample():
    s1=source(2019,'192.100.000','WEB-STAT-19')
    s2=source(2024,'204.200.000','WEB-STAT-24')
    q='Bandingkan jumlah pemilih terdaftar dalam Pemilu 2014, 2019 dan 2024 dan jelaskan tren.'
    a={"body":"Jumlah pemilih terdaftar meningkat dari 192.100.000 pada Pemilu 2019 menjadi 204.200.000 pada Pemilu 2024. [[WEB-STAT-19]] [[WEB-STAT-24]] Data tahun 2014 belum dapat dipastikan.",
       "table":{"title":"Perbandingan jumlah pemilih terdaftar berdasarkan data KPU","columns":["Pemilu","Jumlah pemilih terdaftar/DPT","Rincian"],"rows":[["2014","Belum dapat dipastikan",""],["2019","192.100.000",""],["2024","204.200.000",""]]}}
    return [s1,s2],a,q


def test_missing_year_cross_source_table_and_invalid_model_chart():
    sources,a,q=sample()
    visuals=charts.build(a,sources,q,'Indonesian',candidates=[{"type":"line","points":[]}])
    assert len(visuals)==1, visuals
    v=visuals[0]
    assert v['type']=='bar' and v['missing_periods']==['2014']
    assert [(p['label'],p['value'],p['source_id']) for p in v['points']]==[('2019',192100000,'WEB-STAT-19'),('2024',204200000,'WEB-STAT-24')]
    charts.explain_annual(a,visuals,'Indonesian')
    assert '12.100.000' in a['body'] and '6,3%' in a['body']
    assert '[[WEB-STAT-19]] [[WEB-STAT-24]]' in a['body']
    a['charts']=visuals
    turn={'answer':a,'sources':sources,'turn_id':'b'*32}
    doc=Document(io.BytesIO(export.create_docx(turn)))
    assert len(doc.inline_shapes)==1
    assert any('2014' in p.text and 'tidak ditampilkan' in p.text for p in doc.paragraphs)
    pdf=PdfReader(io.BytesIO(export.create_pdf(turn)))
    assert any(list(p.images) for p in pdf.pages)


def test_annual_prose_without_table_and_explicit_no_chart():
    sources,a,q=sample();a.pop('table')
    v=charts.build(a,sources,q,'Indonesian')
    assert v and [p['value'] for p in v[0]['points']]==[192100000,204200000]
    assert charts.build(a,sources,q+' tanpa grafik','Indonesian')==[]
    assert charts.build(a,sources,'Apa prosedur pemungutan suara menurut peraturan?','Indonesian')==[]


def test_third_verified_year_is_included_not_fabricated():
    sources,a,q=sample();s=source(2014,'185.100.000','WEB-STAT-14');sources.append(s)
    a['table']['rows'][0]=['2014','185.100.000','[[WEB-STAT-14]]']
    a['body']='Pada Pemilu 2014 DPT nasional 185.100.000 pemilih. [[WEB-STAT-14]] '+a['body'].replace(' Data tahun 2014 belum dapat dipastikan.','')
    v=charts.build(a,sources,q,'Indonesian')[0]
    assert [p['label'] for p in v['points']]==['2014','2019','2024']
    assert not v['missing_periods']


def test_scope_metric_and_read_status_mismatch_do_not_plot():
    sources,a,q=sample()
    for bad in ('Pada Pemilu 2024 DPT sementara nasional sebanyak 204.200.000 pemilih.',
                'Pada Pemilu 2024 DPT dalam negeri sebanyak 204.200.000 pemilih.',
                'Pada Pemilu 2024 jumlah pengguna hak pilih nasional sebanyak 204.200.000 pemilih.',
                'Pada Pemilu 2019 jumlah Daftar Pemilih Tetap nasional sebanyak 204.200.000 pemilih.'):
        bad_sources=deepcopy(sources);bad_sources[1]['excerpt']=bad
        assert charts.build(a,bad_sources,q,'Indonesian')==[],bad
    sources[1]['read_status']='SNIPPET_ONLY'
    assert charts.build(a,sources,q,'Indonesian')==[]
    assert charts.number('12.34,56') is None
    assert charts.number('192.100.000')==192100000
    assert charts.number('6,24')==6.24


def test_year_targeted_retrieval_and_missing_year_followup(monkeypatch):
    _,_,q=sample();queries=[]
    monkeypatch.setattr(web,'plan_dimensions',lambda *_:[{'name':'Trend','query':q}])
    def discover(query,*args):
        queries.append(query)
        focus=next((y for y in ('2014','2019','2024') if 'focus only on '+y in query),None)
        if not focus:return {'status':'FOUND','rows':[]}
        if focus=='2014' and 'alternate official' not in query:return {'status':'FOUND','rows':[]}
        return {'status':'FOUND','rows':[{'url':'https://kpu.go.id/reports/'+focus,'title':'Synthetic '+focus,'indonesia_only':True}]}
    monkeypatch.setattr(web,'discover',discover)
    def read(row,*_):
        year=int(row['url'].rsplit('/',1)[-1])
        return dict(row,**{k:v for k,v in source(year,'100.000.000','WEB-STAT-'+str(year)).items() if k not in ('url','title','id')})
    monkeypatch.setattr(web,'read_statistical_page',read)
    def coverage(dims,pages,*_):
        return [{'name':d['name'],'status':'MISSING' if d['name'].endswith('2014') and not any(p['url'].endswith('2014') for p in pages) else 'COVERED','reason':'Synthetic evidence'} for d in dims]
    monkeypatch.setattr(web,'evaluate_coverage',coverage)
    result=web.research(q,'synthetic','model','https://example.invalid','2026-12-17',recent=False)
    assert len([d for d in result['dimensions'] if 'statistical observation' in d['name']])==3
    assert any('focus only on 2014' in x and 'alternate official' in x for x in queries)
    assert {row['url'].rsplit('/',1)[-1] for row in result['sources']}=={'2014','2019','2024'}
    assert all(x['read_status']=='READ' for x in result['sources'])
    assert all(x['status']=='COVERED' for x in result['coverage'])
    assert statistics.year_dimensions('Explain procedures under regulations 2019 and 2024')==[]


def test_reader_preserves_short_numeric_cells_and_spreadsheet_values():
    html=b'<html><title>Statistical data</title><table><tr><th>Year</th><th>Population</th></tr><tr><td>2019</td><td>1234567</td></tr><tr><td>2024</td><td>2345678</td></tr></table></html>'
    result=parse(html,'text/html','https://bps.go.id/synthetic','Compare population 2019 and 2024')
    assert '2019 | 1234567' in result['excerpt'] and 'Year | Population' in result['excerpt']
    csv=parse(b'Year,Population\n2019,1234567\n2024,2345678\n','text/csv','https://bps.go.id/synthetic.csv','Compare population')
    assert '2024 | 2345678' in csv['excerpt']
    from openpyxl import Workbook
    w=Workbook();w.active.append(['Year','Population']);w.active.append([2024,2345678]);buf=io.BytesIO();w.save(buf);w.close()
    xlsx=parse(buf.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','https://bps.go.id/synthetic.xlsx','Population')
    assert '2024 | 2345678' in xlsx['excerpt']


def test_other_statistical_subject_and_unrelated_procedure():
    q='Compare population in Indonesia in 2019 and 2024.'
    def tab(y,v):
        data=parse(f'Year,Indonesia population\n{y},{v}\n'.encode(),'text/csv','https://bps.go.id/synthetic.csv',q)
        return {**data,'title':'Synthetic Indonesia population data','id':f'WEB-POP-{y}','url':f'https://bps.go.id/synthetic-{y}.csv','type':'PUBLIC_OFFICIAL','read_status':'READ'}
    sources=[tab(2019,1234567),tab(2024,2345678)]
    a={'body':'Indonesia population increased from 1,234,567 in 2019 to 2,345,678 in 2024. [[WEB-POP-2019]] [[WEB-POP-2024]]',
       'table':{'title':'Indonesia population comparison','columns':['Year','Population'], 'rows':[['2019','1,234,567 [[WEB-POP-2019]]'],['2024','2,345,678 [[WEB-POP-2024]]']]}}
    v=charts.build(a,sources,q)
    assert v and [p['value'] for p in v[0]['points']]==[1234567,2345678]
    assert charts.build(a,sources,'Explain legal procedures for census registration.')==[]
    # A different population scope in a different source is not a comparison.
    sources[1]['excerpt']=sources[1]['excerpt'].replace('Indonesia population','Malaysia population')
    sources[1]['title']='Synthetic Malaysia population data'
    assert charts.build(a,sources,q)==[]
