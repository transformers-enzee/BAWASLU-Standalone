"""Conservative national population extraction from actually retrieved BPS tables.

No built-in figures. Every point is backed by the original row and an eligible
official source; conflicting values stay unverified. Other metrics use DANIA's
existing synthesis and chart validator.
"""
import re
from decimal import Decimal,InvalidOperation
from urllib.parse import urlsplit
from . import statistics,statistical_leads

MIDYEAR=re.compile(r'\b(?:jumlah penduduk pertengahan tahun|mid[- ]year population)\b',re.I)
NATIONAL=re.compile(r'\b(?:pendapatan nasional indonesia|national income of indonesia|jumlah penduduk pertengahan tahun indonesia|indonesia mid[- ]year population|mid[- ]year population of indonesia)\b',re.I)
THOUSAND=re.compile(r'\b(?:ribu (?:jiwa|orang|penduduk)|thousand (?:people|persons|population))\b',re.I)
OTHER=re.compile(r'\b(?:per kapita|per capita|persen|percent|growth|pertumbuhan|laju|ratio|rasio|female|male|laki-laki|perempuan|umur|age group)\b',re.I)
VAL=re.compile(r'(?<!\w)\d+(?:[.,]\d+)*(?!\w)')

def _official(source):
    try:host=(urlsplit(source.get('resolved_url') or source.get('url') or '').hostname or '').lower()
    except ValueError:return False
    return (host=='bps.go.id' or host.endswith('.bps.go.id')) and source.get('type')=='PUBLIC_OFFICIAL' and (source.get('read_status')=='READ' or (source.get('read_status')=='SAVED_SNAPSHOT' and source.get('basis')=='VERIFIED_PUBLIC_ARCHIVE')) and source.get('id') and not source.get('duplicate_of')

def _count(value,thousands):
    # Indonesian publication punctuation; grouped thousands and decimal comma,
    # or ungrouped decimal dot in a spreadsheet. Do not guess a missing unit.
    value=value.strip()
    if not re.fullmatch(r'\d+(?:[.,]\d+)*',value):return None
    if ',' in value and '.' in value:
        sep=',' if value.rfind(',')>value.rfind('.') else '.'
        value=value.replace('.' if sep==',' else ',','').replace(sep,'.')
    elif ',' in value or '.' in value:
        sep=',' if ',' in value else '.'
        pieces=value.split(sep)
        if len(pieces)>1 and all(len(x)==3 for x in pieces[1:]) and len(pieces[0])<=3:value=''.join(pieces)
        elif len(pieces)==2:value=value.replace(',','.')
        else:return None
    try:n=Decimal(value)*(1000 if thousands else 1)
    except InvalidOperation:return None
    return int(n) if 100_000_000<=n<=1_000_000_000 and n==n.to_integral_value() else None

def observation_values(source,targets):
    if not _official(source):return {}
    raw=str(source.get('excerpt') or '')[:18000]
    found={}
    def add(year,cells,thousands):
        if len(year)!=len(cells) or len(set(year))!=len(year):return
        for y,cell in zip(year,cells):
            n=_count(cell,thousands)
            if n is not None and y in targets:found.setdefault(y,set()).add(n)
    for page in re.split(r'(?m)^\[Page \d+\]\s*$',raw):
        lines=page.splitlines()
        # Provincial yearbook tables may contain a single explicitly labelled
        # Indonesia total followed by growth-rate columns. Only take the first
        # population columns when the header and row are both present.
        if re.search(r'\b(?:penduduk\s*\(ribu\)|population\s*\(thousand\))',page,re.I) and re.search(r'\b(?:pertengahan tahun|mid[- ]year|proyeksi penduduk indonesia|indonesia population projection)\b',raw,re.I):
            header=None
            for i,line in enumerate(lines):
                if re.search(r'\b(?:penduduk\s*\(ribu\)|population\s*\(thousand\))',line,re.I):
                    for h in lines[i+1:i+7]:
                        ys=re.findall(r'(?<![0-9])((?:19|20)[0-9]{2})(?:[123456789¹²³⁴⁵⁶⁷⁸⁹])?(?![0-9])',h)
                        if len(ys)>=2 and len(set(ys[:3]))==3:
                            header=ys[:3];break
                if header and re.match(r'^\s*Indonesia\s{2,}',line,re.I):
                    cells=re.split(r'\s{2,}',line.strip())[1:]
                    if len(cells)>=len(header) and all(_count(c,True) is not None for c in cells[:len(header)]):
                        add(header,cells[:len(header)],True)
                        header=None
        for i,line in enumerate(lines):
            if ' :: ' in line:
                header,row=line.split(' :: ',1)
                header=re.sub(r'^\[[^\]]+\]\s*','',header)
                cols=[c.strip() for c in header.split('|')]
                cells=[c.strip() for c in row.split('|')]
                if len(cols)!=len(cells):continue
                label=cells[0]
                near='\n'.join(lines[max(0,i-6):i+1])
                context=header+' '+label
                if OTHER.search(context):continue
                # Explicit national row, or a national mid-year metric label.
                if not (MIDYEAR.search(label) and (NATIONAL.search(page) or re.search(r'\bIndonesia\b',label,re.I)) or re.fullmatch(r'Indonesia',label,re.I) and MIDYEAR.search(near)):continue
                unit=THOUSAND.search(context) or THOUSAND.search(near)
                if not unit and not re.search(r'\b(?:jiwa|orang|persons|people)\b',context,re.I):continue
                positions=[(j,statistics.YEAR.findall(c)) for j,c in enumerate(cols) if j>0]
                positions=[(j,ys[0]) for j,ys in positions if len(ys)==1]
                add([y for _,y in positions],[cells[j] for j,_ in positions],bool(unit))
            elif MIDYEAR.search(line) and NATIONAL.search(page):
                # PDF layout: actual series header on the same page; line may
                # wrap into bilingual unit label. Match exact column cardinality.
                context=' '.join(lines[max(0,i-1):i+3])
                if OTHER.search(line) or not THOUSAND.search(context):continue
                header=None
                for prev in reversed(lines[max(0,i-24):i]):
                    ys=statistics.YEAR.findall(prev)
                    remaining=statistics.YEAR.sub('',prev)
                    if len(ys)>=2 and len(set(ys))==len(ys) and not re.search(r'\d',remaining) and len(re.findall(r'[A-Za-z]{3,}',remaining))<=3:
                        header=ys;break
                if not header:continue
                for candidate in lines[i:i+3]:
                    # Numeric table cells are separated from the label by
                    # layout spacing; exclude numbered list labels.
                    cols=re.split(r'\s{2,}',candidate.strip())
                    cells=[c.strip().rstrip('*') for c in cols if re.fullmatch(r'\d+(?:[.,]\d+)*\s*\**',c.strip()) and len(c.strip())>=5]
                    if len(cells)==len(header):add(header,cells,True);break
    return found

def observations(source,targets):
    return {y:next(iter(v)) for y,v in observation_values(source,targets).items() if len(v)==1}

_COMPLEX=re.compile(r'\b(?:causes?|why|policy|recommendations?|impacts?|reasons?|mengapa|penyebab|kebijakan|rekomendasi|dampak|faktor|forecast|predict|ramalan|prediksi)\b',re.I)

def population(rows,question,today,language):
    if not statistical_leads.national_request(question,'population') or _COMPLEX.search(question):return None
    targets=[y for y in statistics.requested_years(question) if y<=str(today)[:4]]
    found={}
    for source in rows[:40]:
        for year,values in observation_values(source,targets).items():
            for value in values:
                found.setdefault(year,{}).setdefault(value,[]).append(source['id'])
    points=[(year,next(iter(values)),next(iter(values.values()))[0]) for year,values in sorted(found.items()) if len(values)==1]
    if len(points)<2:return None
    lang={'English':0,'Indonesian':1,'Malay':2}.get(language,0)
    title=('Indonesia mid-year population','Jumlah penduduk pertengahan tahun Indonesia','Jumlah penduduk pertengahan tahun Indonesia')[lang]
    unit=('People','Jiwa','Orang')[lang]
    def fmt(n):return f'{n:,}'.replace(',','.') if lang==1 else f'{n:,}'
    def cite(sid):return '[['+sid+']]'
    a,b=points[0],points[-1]
    delta=b[1]-a[1];pct=f'{abs(delta/a[1]*100):.2f}'.replace('.',',') if lang==1 else f'{abs(delta/a[1]*100):.2f}'
    verb=(('increased','decreased','was unchanged'),('meningkat','menurun','tidak berubah'),('meningkat','menurun','tidak berubah'))[lang][0 if delta>0 else 1 if delta<0 else 2]
    templates=(
      "**Indonesia's mid-year population {verb} from {a} in {ay} to {b} in {by}.** The measured difference is {d} people ({p}%). {refs}",
      "**Jumlah penduduk pertengahan tahun Indonesia {verb} dari {a} jiwa pada {ay} menjadi {b} jiwa pada {by}.** Selisih terukur sebesar {d} jiwa ({p}%). {refs}",
      "**Jumlah penduduk pertengahan tahun Indonesia {verb} daripada {a} orang pada {ay} kepada {b} orang pada {by}.** Perbezaan terukur ialah {d} orang ({p}%). {refs}")
    body=templates[lang].format(verb=verb,a=fmt(a[1]),ay=a[0],b=fmt(b[1]),by=b[0],d=fmt(abs(delta)),p=pct,refs=' '.join(dict.fromkeys([cite(a[2]),cite(b[2])])))
    consecutive=[(y,x,x[1]-y[1]) for y,x in zip(points,points[1:]) if int(x[0])-int(y[0])==1]
    if consecutive:
        first,last,change=max(consecutive,key=lambda t:abs(t[2]))
        body+='\n\n'+("The largest absolute year-to-year change among the verified adjacent observations was {d} people ({a}–{b}).","Perubahan tahunan absolut terbesar di antara periode berurutan yang terverifikasi adalah {d} jiwa ({a}–{b}).","Perubahan tahunan mutlak terbesar dalam tempoh berturutan yang disahkan ialah {d} orang ({a}–{b}).")[lang].format(d=fmt(abs(change)),a=first[0],b=last[0])+' '+' '.join(dict.fromkeys([cite(first[2]),cite(last[2])]))
    body+='\n\n'+("These are published mid-year population figures, which may include official population estimates or projections rather than annual census counts. Revisions and provisional publication status may affect comparability.","Angka tersebut merupakan jumlah penduduk pertengahan tahun yang dipublikasikan; dapat mencakup estimasi atau proyeksi resmi, bukan hasil sensus setiap tahun. Revisi dan status sementara publikasi dapat memengaruhi keterbandingan.","Angka tersebut merupakan jumlah penduduk pertengahan tahun yang diterbitkan; ia mungkin merangkumi anggaran atau unjuran rasmi, bukan bancian tahunan. Semakan dan status sementara penerbitan boleh menjejaskan perbandingan.")[lang]+' '+' '.join(dict.fromkeys(cite(s) for _,_,s in points))
    missing=sorted(set(statistics.requested_years(question))-{y for y,_,_ in points})
    if missing:body+='\n\n'+("Periods not verified; no estimates inserted: ","Periode yang belum terverifikasi; tidak ada angka rekaan: ","Tempoh belum disahkan; tiada angka rekaan: ")[lang]+', '.join(missing)+'.'
    return {'title':title,'body':body,'draft':'','table':{'title':title,'columns':[('Year','Tahun','Tahun')[lang],title+' ('+unit+')',('Source','Sumber','Sumber')[lang]],'rows':[[y,fmt(v),cite(s)] for y,v,s in points]},'source_ids':list(dict.fromkeys(s for _,_,s in points)),'open_questions':[],'follow_up_suggestions':[]},points,missing

def chart_for_answer(answer,recovered,question,language):
    from . import charts
    if charts.NO_CHART.search(question):return []
    _,points,missing=recovered
    rows=(answer.get('table') or {}).get('rows') or []
    if not all(any(str(r[0])==y and charts.number(charts.CITE.sub('',str(r[1])).strip())==v and '[['+sid+']]' in ' '.join(map(str,r)) for r in rows if len(r)>=3) for y,v,sid in points):return []
    title=answer['table']['title'];continuous=not missing and len(points)>=3 and all(int(b[0])-int(a[0])==1 for a,b in zip(points,points[1:]))
    return [{'type':'line' if continuous else 'bar','title':title,'unit':answer['table']['columns'][1],'period':'','points':[{'label':y,'value':v,'source_id':s} for y,v,s in points],'missing_periods':missing,'annual_series':True,'language':language}]
