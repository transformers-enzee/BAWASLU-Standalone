"""Official public entry points, never preloaded statistics or citations."""
import re
from . import statistics

_BPS_TABLE="https://www.bps.go.id/id/statistics-table/2/MTk3NSMy/mid-year-population-"
_BPS_2020_24="https://www.bps.go.id/id/publication/2025/06/20/63d723755172c429560055db/pendapatan-nasional-indonesia-2020-2024#page=162"
_BPS_2025="https://aceh.bps.go.id/id/publication/2025/02/28/7f5ac7bf4db9fde8b4644778/provinsi-aceh-dalam-angka-2025.html#page=682"
_KPU={"2014":("https://www.kpu.go.id/koleksigambar/PPWP_-_Nasional_Rekapitulasi_2014_-_New_-_Final_2014_07_22.pdf#page=5","KPU 2014 presidential election national recap"),
      "2019":("https://www.kpu.go.id/koleksigambar/Rilis_Refleksi_2020.pdf#page=1","KPU Rilis Refleksi 2020"),
      "2024":("https://www.kpu.go.id/dmdocument/170125731628.%20Rilis%20Update%20Pemenuhan%20Logistik%20Pemilu%20Tahun%202024-Masukan%20Sekjen_rev.pdf#page=2","KPU national DPT and election logistics release")}
_SUBSCOPE=re.compile(r'\b(?:provinsi|province|kabupaten|kota|district|daerah|region|local|candidate|calon|perempuan|laki-laki|male|female|domestic|overseas|dalam negeri|luar negeri|umur|age|kelompok|urban|rural|malaysia|singapura|singapore)\b',re.I)

_BAWASLU_DISPUTES = ("https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=16", "Perbawaslu 3/2025 Renstra: Tabel 9, election-process dispute applications and resolution outcomes")

_BAWASLU_PREVENTION = ("https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=13", "Perbawaslu 3/2025 Renstra: Tabel 5–6, prevention activities Pemilu 2024")
# Original, independently identified government publication locators. A URL
# is only a lead; live retrieval and the existing evidence checks still apply.
_BPS_POLITICS_2024 = "https://www.bps.go.id/id/publication/2024/12/16/f81b8e7187d78d5463726e27/statistik-politik-2024.html"
_BAWASLU_DATASET = "https://satudata.bawaslu.go.id/dataset/detail/kompilasi-data-penanganan-pelanggaran-pemilu-2024"
_BAWASLU_VIOLATIONS = (
    "https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=14",
    "Perbawaslu 3/2025 Renstra: Tabel 7, national Pemilu 2019 and 2024 violations")
_BAWASLU_VIOLATION_XLSX = {
    "types": ("https://satudata.bawaslu.go.id/uploads/datasets/1754908959_Jumlah_Kasus_Pelanggaran_Pemilu_2024_Berdasarkan_Jenis_Pelanggaran.xlsx", "Satu Data Bawaslu — national Pemilu 2024 violation types"),
    "intake": ("https://satudata.bawaslu.go.id/uploads/datasets/1754901244_Jumlah_Laporan_Temuan_Pelanggaran_Pemilu_2024.xlsx", "Satu Data Bawaslu — national Pemilu 2024 reports and findings"),
    "outcomes": ("https://satudata.bawaslu.go.id/uploads/datasets/1754902272_Jumlah_Kasus_Pelanggaran_Pemilu_2024_Berdasarkan_Hasil_Penanganan_Pelanggaran.xlsx", "Satu Data Bawaslu — national Pemilu 2024 handling outcomes"),
}
_BAWASLU_CIMAHI = ("https://cimahikota.bawaslu.go.id/berita/bawaslu-rilis-data-penanganan-pelanggaran-pemilu-dan-pemilihan-tahun-2019-2024-apa-jenis", "Bawaslu Cimahi — national handling data published May 2025")

# A month-by-month question is not an election-period total. Recognize
# both natural-language month ranges and explicit monthly measurements.
MONTH_NAMES=(
    ("january","januari","jan"),("february","februari","feb"),
    ("march","maret","mac","mar"),("april","apr"),("may","mei"),
    ("june","juni","jun"),("july","juli","jul"),("august","agustus","ogos","aug","agu"),
    ("september","sep","sept"),("october","oktober","oct","okt"),
    ("november","nov"),("december","desember","disember","dec","des","dis"),
)
MONTH_NUMBER={name:i for i,names in enumerate(MONTH_NAMES,1) for name in names}
_MONTH_WORD=re.compile(r"\b(?:"+"|".join(MONTH_NUMBER)+r")\b",re.I)
_MONTHLY=re.compile(r"\b(?:monthly|by month|per month|month.by.month|bulanan|per bulan|setiap bulan|mengikut bulan)\b",re.I)
def monthly_period(question):
    return bool(_MONTHLY.search(question) or len(_MONTH_WORD.findall(question))>=2)

def monthly_request(question):
    """A historical national Bawaslu Pemilu time series, never Pilkada or private data."""
    years=statistics.requested_years(question)
    if (len(years)!=1 or not monthly_period(question) or not statistics.requested(question)
        or not re.search(r"\bbawaslu\b",question,re.I)
        or not re.search(r"\b(?:elections?|pemilu|pilihan raya umum)\b",question,re.I)
        or _SUBSCOPE.search(question) or statistics.LEGAL.search(question)
        or re.search(r"\b(?:pilkada|pemilihan kepala daerah|local elections?|money politics|vote buying|politik uang|politik wang|campaign|kampanye|kempen|social media|media sosial|hypothetical|fictional|simulasi|rekaan|latest|current|today|terbaru|terkini|semasa|weekly|daily|harian|mingguan|by type|jenis pelanggaran|registered|registration|registrasi|investigat\w*|followed up|tindak lanjut)\b",question,re.I)):
        return None
    metric=("violations" if re.search(r"\b(?:violations?|pelanggaran)\b",question,re.I)
            else "monitoring" if re.search(r"\b(?:monitoring activit(?:y|ies)|oversight activit(?:y|ies)|kegiatan pengawasan|aktiviti pemantauan)\b",question,re.I) else None)
    if not metric:return None
    months=[MONTH_NUMBER[m.lower()] for m in _MONTH_WORD.findall(question)]
    if len(months)>=2:
        # Inclusive range, not an inferred cross-year range.
        if months[0]>months[-1]:return None
        lo,hi=months[0],months[-1]
    elif len(months)==1:return None
    else:lo,hi=1,12
    if lo==hi:return None
    return metric,years[0],lo,hi

def monthly_dimensions(question):
    scope=monthly_request(question)
    if not scope:return []
    metric,year,lo,hi=scope
    measure="jumlah kasus pelanggaran Pemilu" if metric=="violations" else "jumlah kegiatan pengawasan Pemilu"
    base=f"Bawaslu RI nasional Indonesia {measure} {year} per bulan data non kumulatif tabel statistik XLSX CSV"
    # Keep the existing total search/time limits. One national dataset
    # query and one query focused on the requested date span.
    id_months=("Januari","Februari","Maret","April","Mei","Juni","Juli","Agustus","September","Oktober","November","Desember")
    span=f"{id_months[lo-1]} hingga {id_months[hi-1]}"
    return [{"name":"Official monthly dataset","query":base+" Satu Data Bawaslu PPID"},
            {"name":"Official monthly reporting period","query":base+" "+span+" laporan bulanan nasional bukan Pilkada"}]

# Generic instructions to explain findings do not change the measured
# registration/intake/category definition. Keep actual findings requests.
def _metric_question(question):
    return re.sub(r"\b(?:explain|describe|summari[sz]e|analy[sz]e|interpret)\s+(?:the\s+)?findings\b|\b(?:jelaskan|uraikan|huraikan)\s+(?:hasil|temuan|dapatan)\b","",question,flags=re.I)

def violation_request(question):
    """Only unambiguous national historical Pemilu measures; no nearby-topic substitution."""
    if (monthly_period(question) or not statistics.requested(question) or not re.search(r"\bbawaslu\b",question,re.I)
        or not re.search(r"\b(?:general election|pemilu|pilihan raya umum)\b",question,re.I)
        or not re.search(r"\b(?:violations?|pelanggaran)\b",question,re.I)
        or _SUBSCOPE.search(question) or statistics.LEGAL.search(question)
        or re.search(r"\b(?:pilkada|pemilihan kepala daerah|local elections?|money politics|vote buying|politik uang|politik wang|hypothetical|fictional|simulasi|rekaan|latest|current|today|terbaru|terkini|semasa|investigat\w*|followed up|follow.up|tindak lanjut|ditindaklanjuti|disiasat|penyelidikan|penyidikan|confirmed violations?|court convictions?|campaign|kampanye|kempen|online|social media|media sosial|by month|monthly|bulanan|daily|harian|by day|by week|mingguan|by province|causes?|why|reasons?|impacts?|recommendations?|mengapa|penyebab|faktor|dampak|cadangan|tindakan pencegahan|prevention|pencegahan)\b",question,re.I)):
        return None
    question=_metric_question(question)
    years=statistics.requested_years(question)
    if years==["2019","2024"]:
        if re.search(r"\b(?:trend[s]?|tren|compar\w*|banding\w*|perbandingan|perkembangan|perubahan)\b",question,re.I) and not re.search(r"\b(?:type[s]?|jenis|kategori|registered|registration|registrasi|diregistrasi|laporan|temuan|reports|findings|allegations?|dugaan|percentage|percent|persen|peratus)\b",question,re.I):
            return "trend"
        return None
    if years!=["2024"]:return None
    if re.search(r"\b(?:registered|registration|registrasi|diregistrasi|terdaftar|berdaftar)\b",question,re.I):
        return "registration" if not re.search(r"\b(?:type[s]?|jenis|laporan|reports|findings|temuan|allegations?)\b",question,re.I) else None
    if re.search(r"\b(?:non.violations?|not violations?|bukan pelanggaran|hasil penanganan|handling outcomes)\b",question,re.I):return "outcomes"
    if re.search(r"\b(?:type[s]?|jenis|kategori|categor[yi]\w*|breakdown)\b",question,re.I) and not re.search(r"\b(?:allegations?|dugaan|reports|laporan|findings|temuan)\b",question,re.I):
        return "types"
    if re.search(r"\b(?:reports?|laporan)\b",question,re.I) and re.search(r"\b(?:findings?|temuan)\b",question,re.I):return "intake"
    return None

def bawaslu_prevention_request(question):
    """Strict national 2024 oversight/prevention category request, not violations."""
    return (not monthly_period(question) and statistics.years(question)==["2024"] and bool(re.search(r"\bbawaslu\b",question,re.I))
            and bool(re.search(r"\b(?:monitoring activit(?:y|ies)|oversight activit(?:y|ies)|prevention|pencegahan|kegiatan pengawasan|aktiviti pemantauan|aktiviti pencegahan)\b",question,re.I))
            and bool(re.search(r"\b(?:general election|pemilu|pilihan raya umum)\b",question,re.I))
            and not _SUBSCOPE.search(question) and not statistics.LEGAL.search(question)
            and not re.search(r"\b(?:pilkada|pemilihan kepala daerah|local elections?|hypothetical|fictional|simulasi|rekaan|confirmed violations?|pelanggaran terbukti|latest|current|terbaru|terkini|semasa)\b",question,re.I))

def national_request(question,key):
    return (statistics.metric(question)==key and 2<=len(statistics.requested_years(question))<=12
            and not statistics.LEGAL.search(question) and not _SUBSCOPE.search(question)
            and bool(re.search(r'\b(?:Indonesia|BPS)\b' if key=='population' else r'\b(?:Indonesia|KPU|nasional|national|Pemilu)\b',question,re.I)))

def provincial_reports_request(question):
    """2024 Pemilu public reports across provinces, distinct from findings,
    classified violations, registration-only and the local elections."""
    if (statistics.requested_years(question)!=["2024"] or not statistics.requested(question)
        or not re.search(r"\b(?:provinc(?:e|es|ial)|provinsi|negeri)\b",question,re.I)
        or not re.search(r"\b(?:general elections?|pemilu|pilihan raya umum)\b",question,re.I)
        or not re.search(r"\b(?:Indonesia|Bawaslu|Indonesian)\b",question,re.I)
        or not re.search(r"\b(?:violations?|pelanggaran)\b",question,re.I)
        or not re.search(r"\b(?:reports?|reported|laporan|dilaporkan)\b",question,re.I)
        or monthly_period(question) or statistics.LEGAL.search(question)
        or re.search(r"\b(?:pilkada|local elections?|pemilihan kepala daerah|registered|registration|registrasi|temuan|findings|classified|confirmed|criminal|pidana|money politics|politik uang|campaign|kampanye|social media|media sosial|per capita|rates?|percentage|persen|peratus|hypothetical|fictional|simulasi|latest|current|today|terbaru|terkini|lowest|terendah|weekly|daily|district|kabupaten|kota)\b",question,re.I)):
        return None
    # Avoid overriding a question about a named subset of provinces.
    if re.search(r"\b(?:aceh|sumatera|sumatra|jawa|java|papua|bali|riau|jambi|bengkulu|lampung|banten|kalimantan|sulawesi|maluku|gorontalo|jakarta|yogyakarta|nusa tenggara)\b",question,re.I):
        return None
    m=re.search(r"\b(?:top|teratas)\s*(\d{1,2})\b|\b(\d{1,2})\s+(?:highest|tertinggi)\b",question,re.I)
    n=int(m[1] or m[2]) if m else 38
    return n if 2<=n<=38 else None


def provincial_dimensions(question):
    if not provincial_reports_request(question):return []
    return [{"name":"Pemilu 2024 reports by province","query":"BPS Statistik Politik 2024 Lampiran 81 jumlah pelanggaran Pemilu yang ditangani Bawaslu menurut provinsi laporan registrasi tidak registrasi halaman 214"},
            {"name":"Provincial Pemilu reports dataset","query":"Bawaslu Pemilu 2024 laporan dugaan pelanggaran menurut provinsi laporan registrasi dan tidak registrasi tabel nasional 38 provinsi bukan Pilkada"}]


def dispute_request(question):
    """A narrow official-publication lead, never a numeric answer template."""
    return (statistics.general_intent_enabled() and statistics.requested(question)
        and statistics.requested_years(question)==["2019","2024"]
        and not statistics.LEGAL.search(question) and not _SUBSCOPE.search(question)
        and bool(re.search(r"\bBAWASLU\b",question,re.I))
        and bool(re.search(r"\b(?:election(?:[- ](?:related|process))? disputes?|disputes?[^?.]{0,80}elections?|sengketa proses pemilu|pertikaian pilihan raya)\b",question,re.I))
        and not re.search(r"\b(?:pilkada|regional elections?|monthly|bulanan|weekly|mingguan|current|latest|terkini|terbaru)\b",question,re.I))

def leads(question):
    targets=statistics.requested_years(question)
    rows=[]
    kind=violation_request(question)
    monthly=monthly_request(question)
    if provincial_reports_request(question):
        rows=[(_BPS_POLITICS_2024+"#page=238","BPS Statistik Politik 2024, Lampiran 81, p. 214 (BAWASLU provincial reports)")]
    elif monthly and monthly[0]=="violations" and monthly[1]=="2024":
        rows=[(_BAWASLU_DATASET,"Satu Data Bawaslu — Pemilu 2024 dataset catalogue (verify monthly coverage)")]
    elif kind:
        rows=[_BAWASLU_VIOLATIONS,_BAWASLU_CIMAHI]
        if kind!="trend":
            rows.insert(0,_BAWASLU_VIOLATION_XLSX["intake" if kind=="registration" else kind])
            rows.append((_BAWASLU_DATASET,"Satu Data Bawaslu — national Pemilu 2024 dataset catalogue"))
    elif dispute_request(question):rows=[_BAWASLU_DISPUTES]
    elif bawaslu_prevention_request(question):rows=[_BAWASLU_PREVENTION]
    elif national_request(question,'population') and re.search(r'\bBPS\b',question,re.I):
        rows=[(_BPS_TABLE,"BPS mid-year population table")]
        if any(2020<=int(y)<=2024 for y in targets):rows.append((_BPS_2020_24,"BPS statistical publication 2020–2024"))
        if '2025' in targets:rows.append((_BPS_2025,"BPS statistical publication 2025"))
    elif national_request(question,'dpt') and re.search(r'\bKPU\b',question,re.I):
        rows=[_KPU[y] for y in targets if y in _KPU]
    return [{"url":url,"title":title,"indonesia_only":True,"official_entry_point":True} for url,title in rows]
