"""Official public entry points, never preloaded statistics or citations."""
import re
from . import statistics

_BPS_TABLE="https://www.bps.go.id/id/statistics-table/2/MTk3NSMy/mid-year-population-"
_BPS_2020_24="https://web-api.bps.go.id/download.php?f=7iMOFy8UIO2kbJ0E5biizk1UQnRibForNUpXUGxEZUxaL0JhY09Nb29neFdPTjJVUExYOVFqZUZiNTluZ1JaNmFRZnpENXNCM3hJWHVqSXRmRnZIMzQrQ0NQUUtDcGJQc01sYzY1SWhMenRkVC94Uit1bXNPN25seWFRbkd3OU45UFRRc3BPTzFMNXdpZSswY1licnpFWTQvaW5QMVNjZXg0VVFwMDh4RSsrUlZaVG5Lak42YzNKdzlkZkNwUEpXck1WVEZrNkdYYWVHdVRZV3p5NC9qZThxdjIvTVJ0NEN4bFNXZW5ueWJZblhvS1NoRURVMEJCOXJzN0c2VWlwNll2aU5Ea3I2dG82dGtKc3FONzRKdWtScWVJVytIQk1mN3BPclNRPT0%3D#page=162"
_BPS_2025="https://web-api.bps.go.id/download.php?f=wL73dHqilga3NnXbwNMqkFFQY0Vpa2ZYWVd4akM3T0RuajJnK2JNTnE2dFBwYzlwK0NiTXlUN2hvbU9sR09VZjVmV29OeTJ3b1kyMmM1S3FtNnJ3aXptVlZWMVp0TzBLdkJSTlRrQmRpT2tnWlVpcGhLSFppeC82c0V3eWVBQ3JoZ0tXdDVJK1lyallVaW1BOVVYaWk3WTVWWmNTYUUxNmliM3VRclAwUHA4Nnl2ZWlrUVhPdXNGbUNabGY2M28wbkhlQnJUNHR3MGUrTzU5bFJQRTZpRXFTMDJEbTVIMXNwWVN6dFlybU82QTJoZmR2V0JsYUM3eE9Ub3JFWDF1eHFLY1JzN0pqWURkZzQzMGs%3D#page=177"
_KPU={"2014":("https://www.kpu.go.id/koleksigambar/PPWP_-_Nasional_Rekapitulasi_2014_-_New_-_Final_2014_07_22.pdf#page=5","KPU 2014 presidential election national recap"),
      "2019":("https://www.kpu.go.id/koleksigambar/Rilis_Refleksi_2020.pdf#page=1","KPU Rilis Refleksi 2020"),
      "2024":("https://www.kpu.go.id/berita/baca/11702/d","KPU national DPT announcement")}
_SUBSCOPE=re.compile(r'\b(?:provinsi|province|kabupaten|kota|district|daerah|region|local|candidate|calon|perempuan|laki-laki|male|female|domestic|overseas|dalam negeri|luar negeri|umur|age|kelompok|urban|rural|malaysia|singapura|singapore)\b',re.I)

def national_request(question,key):
    return (statistics.metric(question)==key and 2<=len(statistics.requested_years(question))<=12
            and not statistics.LEGAL.search(question) and not _SUBSCOPE.search(question)
            and bool(re.search(r'\b(?:Indonesia|BPS)\b' if key=='population' else r'\b(?:Indonesia|KPU|nasional|national|Pemilu)\b',question,re.I)))

def leads(question):
    targets=statistics.requested_years(question)
    rows=[]
    if national_request(question,'population') and re.search(r'\bBPS\b',question,re.I):
        rows=[(_BPS_TABLE,"BPS mid-year population table")]
        if any(2020<=int(y)<=2024 for y in targets):rows.append((_BPS_2020_24,"BPS statistical publication 2020–2024"))
        if '2025' in targets:rows.append((_BPS_2025,"BPS statistical publication 2025"))
    elif national_request(question,'dpt') and re.search(r'\bKPU\b',question,re.I):
        rows=[_KPU[y] for y in targets if y in _KPU]
    return [{"url":url,"title":title,"indonesia_only":True,"official_entry_point":True} for url,title in rows]
