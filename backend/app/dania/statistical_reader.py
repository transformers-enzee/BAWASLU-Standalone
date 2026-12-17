"""Bounded, read-only public statistical publications for DANIA (not AI-5).

Reuses the public reader's URL/DNS checks and pinned HTTPS pattern. Unlike the
normal article reader this retains short numeric table cells and page/sheet
locations. No spreadsheet formulas, external links or macros are executed.
"""
import csv
import html
import io
import re
import zipfile
import zlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
import httpx
from app.unified_ai import web as shared
from . import statistics,statistical_leads,research_budget as budget

MAX_BYTES=2_000_000
MAX_PDF_BYTES=20_000_000
_PARSE_SLOTS=threading.BoundedSemaphore(1)
PDF_PAGES=12
PDF_OUTPUT_BYTES=400_000
MAX_TEXT=18_000

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth=0;self.row=None;self.cell=None;self.rows=[];self.skip=0;self.header=None;self.table=0;self.row_index=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if self.skip:return
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table+=1;self.header=None;self.row_index=0
        elif self.depth and tag=='tr':self.row=[]
        elif self.row is not None and tag in ('td','th'):self.cell=[]
    def handle_data(self,data):
        if self.cell is not None and not self.skip:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style') and self.skip:self.skip-=1;return
        if self.skip:return
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split())[:240]);self.cell=None
        elif tag=='tr' and self.row is not None:
            if self.row and len(self.rows)<700:
                self.row_index+=1
                cells=' | '.join(self.row[:24])
                if self.header is None:self.header=cells
                self.rows.append(f'[Table {self.table} row {self.row_index}] '+(self.header+' :: ' if self.row_index>1 else '')+cells)
            self.row=None;self.cell=None
        elif tag=='table':self.depth=max(0,self.depth-1)


def _select(blocks,question,limit=MAX_TEXT):
    """Retain actual rows/contiguous pages, including their original location."""
    targets=statistics.requested_years(question)
    terms={w.casefold() for w in re.findall(r'[A-Za-zÀ-ÿ]{4,}',question)
           if w.casefold() not in ('data','statistics','official','focus','only','tahun','year','original','table')}
    scored=[]
    for index,block in enumerate(blocks):
        score=5*sum(y in block for y in targets)+sum(w in block.casefold() for w in terms)
        score+=min(4,len(re.findall(r'\d[\d.,]{2,}',block)))
        scored.append((score,index,block))
    chosen=[];used=0
    # Preserve the opening header and then the most relevant complete blocks.
    for _,index,block in sorted(scored,key=lambda x:(x[1]!=0,-x[0],x[1])):
        if used+len(block)+1>limit:continue
        chosen.append((index,block));used+=len(block)+1
        if used>=limit-100:break
    return '\n'.join(block for _,block in sorted(chosen))


def parse(raw,kind,url,question,page_hints=()):
    """Return text from actual publication bytes, never provider snippets."""
    title=urlsplit(url).path.rsplit('/',1)[-1][:170] or 'Statistical publication'
    info={"title":title,"published_at":"","updated_at":""}
    try:
        if 'html' in kind:
            base=shared.parse_html(raw,url) or {}
            parser=Tables();parser.feed(raw.decode('utf-8',errors='replace'))
            tables=_select(parser.rows,question,MAX_TEXT-9000)
            excerpt='\n'.join(x for x in (str(base.get('excerpt',''))[:9000],tables) if x)
            if len(excerpt)<35:return None
            return {**info,**base,"excerpt":excerpt,"document_type":"HTML_STATISTICAL_TABLES"}
        if 'pdf' in kind:
            # Native text extraction in an isolated, resource-bounded child.
            # pypdf decompressed entire untrusted streams before the old size
            # test; several parallel year searches could kill the web worker.
            tool=shutil.which('pdftotext')
            if not tool:return None
            hints=list(dict.fromkeys(int(x) for x in page_hints if str(x).isdigit() and 1<=int(x)<=5000))[:2]
            windows=[(max(1,p-2),p+2) for p in hints] or [(1,PDF_PAGES)]
            blocks=[]
            with tempfile.TemporaryDirectory(prefix='dania-public-stat-') as folder:
                output=Path(folder)/'text.txt'
                launcher=('import os,resource,sys; resource.setrlimit(resource.RLIMIT_AS,(134217728,134217728)); '
                          'resource.setrlimit(resource.RLIMIT_CPU,(4,4)); resource.setrlimit(resource.RLIMIT_FSIZE,(400000,400000)); '
                          'os.execv(sys.argv[1],sys.argv[1:])')
                for first,last in windows:
                    timeout=budget.remaining(5)
                    if timeout<0.1:break
                    cmd=[sys.executable,'-c',launcher,tool,'-f',str(first),'-l',str(last),'-layout',
                         str(raw) if isinstance(raw,Path) else '-',str(output)]
                    try:
                        subprocess.run(cmd,**({} if isinstance(raw,Path) else {"input":raw}),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=timeout,check=True)
                        with output.open('rb') as stream:text=stream.read(PDF_OUTPUT_BYTES+1)
                        if len(text)>PDF_OUTPUT_BYTES:continue
                        blocks.extend(f'[Page {i}]\n{value.strip()[:7500]}' for i,value in enumerate(text.decode('utf-8',errors='replace').split('\f')[:last-first+1],first) if value.strip())
                    except (OSError,subprocess.SubprocessError):continue
            if hints:
                blocks.sort(key=lambda block:min(abs(int(re.match(r'\[Page (\d+)\]',block)[1])-h) for h in hints))
            excerpt=_select(blocks,question)
            if len(excerpt)<35:return None
            return {**info,"excerpt":excerpt,"document_type":"PDF_STATISTICAL_TARGETED_PAGES" if hints else "PDF_STATISTICAL_FIRST_12_PAGES"}
        if 'csv' in kind or 'tab-separated' in kind:
            delimiter='\t' if 'tab-separated' in kind else ','
            data=csv.reader(io.StringIO(raw.decode('utf-8-sig',errors='replace')),delimiter=delimiter)
            blocks=[];header=None
            for i,row in enumerate(data,1):
                if i>4000:break
                cells=' | '.join(str(v)[:240] for v in row[:24])
                if header is None:header=cells
                blocks.append(f'[Row {i}] '+(header+' :: ' if i>1 else '')+cells)
            excerpt=_select(blocks,question)
            return {**info,"excerpt":excerpt,"document_type":"PUBLIC_STATISTICAL_CSV_PARTIAL"} if len(excerpt)>=35 else None
        if 'spreadsheetml' in kind:
            from openpyxl import load_workbook
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                items=z.infolist()
                if len(items)>250 or sum(x.file_size for x in items)>8_000_000:return None
            wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True,keep_links=False)
            blocks=[]
            try:
                for sheet in wb.worksheets[:8]:
                    header=None
                    for i,row in enumerate(sheet.iter_rows(max_row=500,max_col=24,values_only=True),1):
                        if any(v is not None for v in row):
                            cells=' | '.join('' if v is None else str(v)[:240] for v in row)
                            if header is None:header=cells
                            blocks.append(f'[{sheet.title[:80]} row {i}] '+(header+' :: ' if i>1 else '')+cells)
            finally:wb.close()
            excerpt=_select(blocks,question)
            return {**info,"excerpt":excerpt,"document_type":"PUBLIC_STATISTICAL_XLSX_PARTIAL"} if len(excerpt)>=35 else None
    except Exception:
        # Invalid/untrusted document content fails closed.
        return None
    return None


def _bps_download(raw,url):
    """Resolve a BPS publication's current download link, not an expired token."""
    host=(urlsplit(url).hostname or "").lower()
    if not (host=="bps.go.id" or host.endswith(".bps.go.id")) or "/publication/" not in urlsplit(url).path:
        return None
    markup=html.unescape(raw.decode("utf-8",errors="replace")).replace(r"\/", "/")
    match=re.search(r'https://web-api\.bps\.go\.id/download\.php\?f=[A-Za-z0-9%_+\-/=]{20,1800}',markup)
    return match[0] if match and shared.safe_url(match[0]) else None


def _satu_data_download(raw,url,question):
    """Follow actual Satu Data spreadsheet links only, with an unambiguous
    match. Do not treat a catalogue page as the numerical dataset itself.
    """
    origin=urlsplit(url)
    if origin.hostname not in ("satudata.bawaslu.go.id","www.satudata.bawaslu.go.id") or not origin.path.startswith("/dataset/detail/"):return None
    class Links(HTMLParser):
        def __init__(self):super().__init__(convert_charrefs=True);self.urls=[]
        def handle_starttag(self,tag,attrs):
            if tag!="a":return
            path=dict(attrs).get("href")
            if not path:return
            target=urljoin(url,path)
            p=urlsplit(target)
            if p.hostname not in ("satudata.bawaslu.go.id","www.satudata.bawaslu.go.id") or not p.path.startswith("/uploads/datasets/") or not re.search(r"\.(?:xlsx|csv)$",p.path,re.I):return
            if shared.safe_url(target) and target not in self.urls:self.urls.append(target)
    parser=Links()
    try:parser.feed(raw.decode("utf-8",errors="replace"))
    except (ValueError,TypeError):return None
    if statistical_leads.monthly_request(question):
        # Only a resource explicitly named as monthly is a direct
        # monthly download candidate. Never pick annual totals by keyword.
        monthly=[u for u in parser.urls if re.search(r"(?:bulanan|per[_-]bulan|monthly)",urlsplit(u).path,re.I)]
        return monthly[0] if len(monthly)==1 else None
    if len(parser.urls)==1:return parser.urls[0]
    # English, Indonesian and Malay query terms map to actual Indonesian
    # resource names. A tie is deliberately not guessed.
    concepts=(
        (r"\b(?:violation types?|types? of .*violations?|by violation type|jenis pelanggaran|kategori pelanggaran)\b","jenis_pelanggaran"),
        (r"\b(?:handling outcomes?|hasil penanganan|bukan pelanggaran|non.violations?)\b","hasil_penanganan"),
        (r"\b(?:reports?|findings?|laporan|temuan|registrasi|registration|registered)\b","laporan_temuan"),
        (r"\b(?:criminal judgments?|court convictions?|putusan pidana)\b","putusan_pidana"),
    )
    selected=[u for u in parser.urls if any(re.search(pattern,question,re.I) and token in urlsplit(u).path.lower() for pattern,token in concepts)]
    return selected[0] if len(selected)==1 else None


def read(source,question,client_factory=None):
    url=source['url'];current=url
    result={"url":url,"title":str(source.get('title') or '')[:170],"snippet":str(source.get('snippet') or '')[:500],
            "excerpt":"","read_status":"INACCESSIBLE","published_at":"","updated_at":"","document_type":"","reason":"Public statistical publication unavailable"}
    deadline=time.monotonic()+budget.remaining(12)
    for _ in range(4):
        remaining=min(deadline-time.monotonic(),budget.remaining(12))
        if remaining<0.1:break
        # Only government statistical publications; redirects must remain safe
        # and on a recognised public authority. No private URLs or credentials.
        if not shared.safe_url(current) or statistics.official_rank(current,question)>=3:break
        p=urlsplit(current);ips=shared.addresses(p.hostname)
        if not ips:break
        address=ips[0];host=p.hostname;authority='['+address+']' if ':' in address else address
        pinned='https://'+authority+(p.path or '/')+('?' +p.query if p.query else '')
        try:
            factory=client_factory or (lambda:httpx.Client(timeout=httpx.Timeout(remaining,connect=min(3,remaining)),trust_env=False,follow_redirects=False))
            with factory() as client:
                req=client.build_request('GET',pinned,headers={'Host':host,'Accept':'text/html,application/pdf,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','User-Agent':'DANIA-Public-Statistical-Research/1.0','Accept-Encoding':'gzip, deflate'},extensions={'sni_hostname':host})
                response=client.send(req,stream=True,follow_redirects=False)
                try:
                    if response.status_code in (301,302,303,307,308):
                        location=response.headers.get('location');current=urljoin(current,location) if location else '';continue
                    if response.status_code!=200:
                        result["reason"]=f"Official publication returned HTTP {response.status_code}";break
                    kind=response.headers.get('content-type','').lower()
                    generic=not kind or 'octet-stream' in kind or 'download' in kind
                    if not generic and not any(x in kind for x in ('html','pdf','csv','tab-separated','spreadsheetml')):break
                    limit=MAX_PDF_BYTES if generic or 'pdf' in kind else MAX_BYTES
                    size=response.headers.get('content-length')
                    if size and int(size)>limit:result['reason']='Publication exceeds bounded size';break
                    encoding=response.headers.get('content-encoding','identity').lower()
                    if encoding not in ('','identity','gzip','deflate'):break
                    consumed=response.is_stream_consumed
                    decoder=(zlib.decompressobj(31 if encoding=='gzip' else zlib.MAX_WBITS)
                             if not consumed and encoding in ('gzip','deflate') else None)
                    with tempfile.TemporaryDirectory(prefix='dania-public-download-') as folder:
                        path=Path(folder)/'publication'
                        total=0;wire=0
                        with path.open('wb') as stream:
                            iterator=response.iter_bytes(chunk_size=8192) if consumed else response.iter_raw(chunk_size=8192)
                            for chunk in iterator:
                                if time.monotonic()>=deadline or budget.remaining()<0.1:raise TimeoutError('source deadline')
                                wire+=len(chunk)
                                if wire>limit:raise ValueError('source too large')
                                if decoder:
                                    chunk=decoder.decompress(chunk,limit-total+1)
                                    if decoder.unconsumed_tail:raise ValueError('expanded source too large')
                                total+=len(chunk)
                                if total>limit:raise ValueError('source too large')
                                stream.write(chunk)
                            if decoder and (not decoder.eof or decoder.unused_data):raise ValueError('invalid compressed source')
                        with path.open('rb') as stream:prefix=stream.read(20)
                        if prefix.startswith(b'%PDF-'):kind='application/pdf'
                        elif generic or 'pdf' in kind:
                            if prefix.startswith(b'PK\x03\x04') and re.search(r'\.xlsx(?:$|[?";\s])',current+' '+response.headers.get('content-disposition',''),re.I):kind='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                            else:break
                        if 'pdf' not in kind and total>MAX_BYTES:break
                        if 'html' in kind:
                            raw_html=path.read_bytes()
                            download=_bps_download(raw_html,current) or _satu_data_download(raw_html,current,question)
                            if download and download!=current:
                                current=download
                                continue
                        acquired=_PARSE_SLOTS.acquire(timeout=max(0,min(deadline-time.monotonic(),budget.remaining(5))))
                        if not acquired:break
                        try:
                            hints=source.get('page_hints',[])
                            payload=path if 'pdf' in kind else path.read_bytes()
                            with budget.limit(max(0,deadline-time.monotonic())):content=parse(payload,kind,current,question,hints)
                        finally:_PARSE_SLOTS.release()
                        if content:
                            resolved=(url if '/publication/' in urlsplit(url).path and (urlsplit(url).hostname or '').endswith('bps.go.id') else current+('#page='+str(hints[0]) if hints and 'pdf' in kind else ''))
                            if resolved==url and current!=url and 'pdf' in kind:
                                content["title"]=result["title"] or content["title"]
                                if hints:content["section"]="PDF pages around "+", ".join(map(str,hints))
                            result.update(content,read_status='READ',resolved_url=resolved,reason='Public statistical publication retrieved; excerpt is bounded')
                    break
                finally:response.close()
        except (httpx.HTTPError,OSError,ValueError,UnicodeError,TypeError,AttributeError,zlib.error):break
    if result['read_status']!='READ' and result['snippet']:result['read_status']='SNIPPET_ONLY'
    result.update(type='PUBLIC_OFFICIAL',basis='LIVE_PUBLIC_LOOKUP',location_verified=False)
    return result
