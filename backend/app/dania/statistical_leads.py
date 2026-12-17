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

_BAWASLU_PREVENTION = ("https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=13", "Perbawaslu 3/2025 Renstra: Tabel 5–6, prevention activities Pemilu 2024")
def bawaslu_prevention_request(question):
    """Strict national 2024 oversight/prevention category request, not violations."""
    return (statistics.years(question)==["2024"] and bool(re.search(r"\bbawaslu\b",question,re.I))
            and bool(re.search(r"\b(?:monitoring activit(?:y|ies)|oversight activit(?:y|ies)|prevention|pencegahan|kegiatan pengawasan|aktiviti pemantauan|aktiviti pencegahan)\b",question,re.I))
            and bool(re.search(r"\b(?:general election|pemilu|pilihan raya umum)\b",question,re.I))
            and not _SUBSCOPE.search(question) and not statistics.LEGAL.search(question)
            and not re.search(r"\b(?:pilkada|pemilihan kepala daerah|local elections?|hypothetical|fictional|simulasi|rekaan|confirmed violations?|pelanggaran terbukti|latest|current|terbaru|terkini|semasa)\b",question,re.I))

def national_request(question,key):
    return (statistics.metric(question)==key and 2<=len(statistics.requested_years(question))<=12
            and not statistics.LEGAL.search(question) and not _SUBSCOPE.search(question)
            and bool(re.search(r'\b(?:Indonesia|BPS)\b' if key=='population' else r'\b(?:Indonesia|KPU|nasional|national|Pemilu)\b',question,re.I)))

def leads(question):
    targets=statistics.requested_years(question)
    rows=[]
    if bawaslu_prevention_request(question):rows=[_BAWASLU_PREVENTION]
    elif national_request(question,'population') and re.search(r'\bBPS\b',question,re.I):
        rows=[(_BPS_TABLE,"BPS mid-year population table")]
        if any(2020<=int(y)<=2024 for y in targets):rows.append((_BPS_2020_24,"BPS statistical publication 2020–2024"))
        if '2025' in targets:rows.append((_BPS_2025,"BPS statistical publication 2025"))
    elif national_request(question,'dpt') and re.search(r'\bKPU\b',question,re.I):
        rows=[_KPU[y] for y in targets if y in _KPU]
    return [{"url":url,"title":title,"indonesia_only":True,"official_entry_point":True} for url,title in rows]
