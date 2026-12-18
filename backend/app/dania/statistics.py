"""DANIA-only statistical research planning and comparable metric identification.

Search hints are not evidence: only actually read, cited observations can be
plotted. No fixed election-year figures or private data are stored here.
"""
import re
from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import urlsplit

YEAR = re.compile(r'\b(?:19|20)\d{2}\b')
# Strong signals for a quantitative question, not just the word 'data' (e.g.
# 'data protection law') or 'compare' (which can mean a legal comparison).
MEASURE = re.compile(r'\b(?:statistics?|statistik|statistical|quantitative|kuantitatif|angka|jumlah|bilangan|how many|berapa(?:kah)?|number of|counts?|percent(?:age)?|persen(?:tase)?|peratus(?:an)?|rates?|kadar|population|populasi|penduduk|turnout|partisipasi|penyertaan|dpt|registered voters|pemilih terdaftar|pengundi berdaftar|revenue|pendapatan|gdp|pdb|inflation|inflasi|unemployment|pengangguran|temperature|suhu|rainfall|curah hujan|hujan|sentiment|sentimen|volume|frequency|frekuensi|trend[s]?|tren|time series|distribusi|distribution|breakdown|grafik|graphs?|charts?|carta|diagram)\b',re.I)
COMPARISON = re.compile(r'\b(?:compar\w*|banding\w*|perbandingan|perbedaan|differences?|trend[s]?|tren|growth|pertumbuhan|perkembangan|development|change|perubahan|kenaikan|penurunan|increase\w*|decrease\w*|higher|lower|naik|turun|meningkat|menurun|lebih (?:tinggi|rendah)|distribusi|distribution|tertinggi|terendah|highest|lowest|breakdown|across|versus|vs|over time|by year|per tahun|mengikut tahun|grafik|graphs?|charts?|carta|diagram)\b',re.I)
LEGAL = re.compile(r'\b(?:pasal|ayat|article|regulation|peraturan|perbawaslu|undang-undang|legislation|law number|statute|legal procedures?|tata cara|prosedur|requirements?|persyaratan|definition|definisi)\b',re.I)


# Opt in only for unattached General Research turns. Private KD and document
# retrieval retain the original detector; workers inherit the request context.
_GENERAL_INTENT = ContextVar("dania_general_statistical_intent", default=False)
_IMPLICIT = re.compile(
    r"\b(?:most\s+(?:frequently\s+(?:discussed|reported|mentioned|recorded|observed)|common|prevalent|popular|reported|mentioned|discussed)"
    r"|least\s+(?:frequently\s+(?:discussed|reported|mentioned|recorded)|common|prevalent|reported)"
    r"|(?:top|bottom)\s+\d{1,2}\s+(?:provinces?|regions?|countries|districts?|categories|types?|topics?|issues?|concerns?|candidates?|parties|cities|areas|sources?)"
    r"|(?:rank|ranking)\s+(?:the\s+)?(?:provinces?|regions?|categories|topics?|issues?|concerns?|candidates?|parties)"
    r"|(?:which|what)\s+[^?\n.]{0,100}\b(?:most|fewest|highest|lowest|largest|smallest)\s+(?:cases?|violations?|reports?|votes?|posts?|mentions?|applications?|disputes?|complaints?)"
    r"|(?:share|proportion)\s+(?:of|by|among|across)|(?:case|vote|voter|population|report|activity)\s+breakdown"
    r"|(?:paling\s+(?:sering\s+(?:dibahas|dilaporkan|disebut|dicatat|diperkatakan)|banyak|sedikit|umum)|terbanyak|tersedikit)"
    r"|(?:peringkat|ranking)\s+\d{1,2}\s+(?:provinsi|daerah|wilayah|kategori|topik|isu)"
    r"|(?:proporsi|peratusan|bahagian)\s+(?:dari|daripada|mengikut|berdasarkan))\b", re.I)
_NON_NUMERICAL = re.compile(r"\b(?:most important|best practices?|key responsibilities|legal framework|prosedur|tata cara|amalan terbaik|paling penting)\b", re.I)

@contextmanager
def general_intent(enabled=True):
    token = _GENERAL_INTENT.set(bool(enabled))
    try:
        yield
    finally:
        _GENERAL_INTENT.reset(token)

def general_intent_enabled():
    return _GENERAL_INTENT.get()

def implicit_requested(question):
    q=question or ""
    return bool(_IMPLICIT.search(q) and not LEGAL.search(q) and not _NON_NUMERICAL.search(q))

def evidence_comparison(question):
    """Weaker analytical language can qualify AFTER data validation.
    Never turn qualitative legal comparisons or unrelated dates into charts.
    """
    q=question or ""
    return bool(_GENERAL_INTENT.get() and not LEGAL.search(q) and not _NON_NUMERICAL.search(q)
                and (COMPARISON.search(q) or implicit_requested(q)))

def years(question):
    return list(dict.fromkeys(YEAR.findall(question or '')))

def requested_years(question):
    """Expand explicit year ranges, not discrete year comparisons."""
    q=question or ''
    targets=years(q)
    for m in re.finditer(r'\b((?:19|20)\d{2})\s*(?:hingga|sampai(?: dengan)?|s\.d\.|to|through|until|[-–—])\s*((?:19|20)\d{2})\b',q,re.I):
        lo,hi=map(int,m.groups())
        if 0<hi-lo<12:
            targets.extend(str(y) for y in range(lo,hi+1))
    return sorted(set(targets)) if len(targets)>1 else targets

def requested(question):
    return bool(MEASURE.search(question or '') or (_GENERAL_INTENT.get() and implicit_requested(question)))

def year_dimensions(question):
    """Limit focused searches; preserve explicitly named election years only."""
    targets=requested_years(question)
    if not requested(question) or len(targets)<2:return []
    return [{"name":"Official comparable statistical observation: "+y,
             "query":(question[:300]+"; focus only on "+y+
             " original official statistical publication data table exact metric, geographic coverage, definition and revision (not another year, a forecast or a different measure)")[:500]}
            for y in targets[:8]]

def official_rank(url,question):
    try:host=(urlsplit(url).hostname or '').lower().rstrip('.')
    except ValueError:return 3
    if requested(question):
        election=bool(re.search(r'\b(?:dpt|pemilu|pemilihan|pilkada|election|voters?|pemilih|pengundi|bawaslu|kpu)\b',question,re.I))
        if election and re.search(r"\b(?:violations?|pelanggaran|pengawasan|oversight|monitoring|pengaduan|complaints?)\b",question,re.I) and (host=="bawaslu.go.id" or host.endswith(".bawaslu.go.id")):return 0
        if election and (host=='kpu.go.id' or host.endswith('.kpu.go.id')):return 0
        if host=='bps.go.id' or host.endswith('.bps.go.id'):return 0 if not election else 1
        if host.endswith('.go.id') or re.search(r'(?:^|\.)gov(?:\.[a-z]{2})?$',host):return 1
    return 3

# Semantically equivalent labels, not numeric values. Specific first to avoid
# conflating a participation rate with the size of a voter register.
_METRICS=(
 ('turnout',r'\b(?:voter turnout|turnout|tingkat partisipasi|partisipasi pemilih|kadar penyertaan|peratus keluar mengundi)\b'),
 ('dpt',r'\b(?:daftar pemilih tetap|dpt|registered voters?|voter register|pemilih terdaftar|pemilih tetap|pengundi berdaftar)\b'),
 ('population',r'\b(?:total population|population|jumlah penduduk|populasi|bilangan penduduk)\b'),
 ('inflation',r'\b(?:inflation|inflasi)\b'),
 ('unemployment',r'\b(?:unemployment|pengangguran)\b'),
 ('gdp',r'\b(?:gross domestic product|gdp|produk domestik bruto|pdb|keluaran dalam negara kasar|kdnk)\b'),
 ('rainfall',r'\b(?:rainfall|curah hujan|jumlah hujan)\b'),
 ('temperature',r'\b(?:temperature|suhu)\b'),
 ('cases',r'\b(?:reported cases|recorded cases|cases|kasus|kes)\b'),
 ('revenue',r'\b(?:revenue|pendapatan)\b'),
)
METRICS={key:re.compile(p,re.I) for key,p in _METRICS}

def metric(text):
    return next((k for k,p in METRICS.items() if p.search(text or '')),None)

def comparable_scope(text,key):
    """Reject provisional/alternate registers, rates and non-total components.

    The literal local span, not the publisher name or search title, controls
    this check. Unknown stage is not treated as a provisional observation.
    """
    t=str(text or '').casefold()
    if re.search(r'\b(?:forecast|projected|projection|estimated|estimates?|proyeksi|perkiraan|ramalan|anggaran|sementara|provisional|preliminary|draft|rancangan)\b',t):return None
    if key=='dpt' and re.search(r'\b(?:dptb|dpk|dpktb|dps|dpshp|dpthp\d*|pengguna hak pilih|voters who voted|valid votes|suara sah)\b',t):return None
    return 'reported'
