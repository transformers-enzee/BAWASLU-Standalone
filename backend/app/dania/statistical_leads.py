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
# Original, independently identified government publication locators. A URL
# is only a lead; live retrieval and the existing evidence checks still apply.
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

def violation_request(question):
    """Only unambiguous national historical Pemilu measures; no nearby-topic substitution."""
    if (not statistics.requested(question) or not re.search(r"\bbawaslu\b",question,re.I)
        or not re.search(r"\b(?:general election|pemilu|pilihan raya umum)\b",question,re.I)
        or not re.search(r"\b(?:violations?|pelanggaran)\b",question,re.I)
        or _SUBSCOPE.search(question) or statistics.LEGAL.search(question)
        or re.search(r"\b(?:pilkada|pemilihan kepala daerah|local elections?|money politics|vote buying|politik uang|politik wang|hypothetical|fictional|simulasi|rekaan|latest|current|today|terbaru|terkini|semasa|investigat\w*|followed up|follow.up|tindak lanjut|ditindaklanjuti|disiasat|penyelidikan|penyidikan|confirmed violations?|court convictions?|campaign|kampanye|kempen|online|social media|media sosial|by month|monthly|bulanan|daily|harian|by day|by week|mingguan|by province|causes?|why|reasons?|impacts?|recommendations?|mengapa|penyebab|faktor|dampak|cadangan|tindakan pencegahan|prevention|pencegahan)\b",question,re.I)):
        return None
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
    kind=violation_request(question)
    if kind:
        rows=[_BAWASLU_VIOLATIONS,_BAWASLU_CIMAHI]
        if kind!="trend":
            rows.insert(0,_BAWASLU_VIOLATION_XLSX["intake" if kind=="registration" else kind])
            rows.append((_BAWASLU_DATASET,"Satu Data Bawaslu — national Pemilu 2024 dataset catalogue"))
    elif bawaslu_prevention_request(question):rows=[_BAWASLU_PREVENTION]
    elif national_request(question,'population') and re.search(r'\bBPS\b',question,re.I):
        rows=[(_BPS_TABLE,"BPS mid-year population table")]
        if any(2020<=int(y)<=2024 for y in targets):rows.append((_BPS_2020_24,"BPS statistical publication 2020–2024"))
        if '2025' in targets:rows.append((_BPS_2025,"BPS statistical publication 2025"))
    elif national_request(question,'dpt') and re.search(r'\bKPU\b',question,re.I):
        rows=[_KPU[y] for y in targets if y in _KPU]
    return [{"url":url,"title":title,"indonesia_only":True,"official_entry_point":True} for url,title in rows]
