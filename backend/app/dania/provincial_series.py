"""Provincial 2024 Pemilu reports from BPS Appendix 81 (source: BAWASLU).

The exact three columns are preserved. Report totals are registered plus
unregistered reports, not BAWASLU findings or confirmed violations. Prefer the
live original publication; a previously inspected public copy is explicitly
identified as a copy, never represented as a live or independently confirmed
official reading.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from . import charts, statistical_leads as leads, statistical_archive as archive

MIRROR = "https://id.scribd.com/document/861081529/statistik-politik-2024"
COPY_BASIS = "PUBLIC_PUBLICATION_COPY"
HEADER = r"lampiran\s+81\s+jumlah pelanggaran pemilu yang ditangani bawaslu menurut provinsi\s*,?\s*2024"
NUM = r"(?:\d+(?:[.,]\d{3})*|[-–—])"
# Exact province names, no guessed labels. The source uses abbreviated names.
PROVINCES = (
    "Aceh","Sumatera Utara","Sumatera Barat","Riau","Jambi","Sumatera Selatan","Bengkulu","Lampung",
    "Kep. Bangka Belitung","Kepulauan Riau","DKI Jakarta","Jawa Barat","Jawa Tengah","D. I. Yogyakarta",
    "Jawa Timur","Banten","Bali","Nusa Tenggara Barat","Nusa Tenggara Timur","Kalimantan Barat",
    "Kalimantan Tengah","Kalimantan Selatan","Kalimantan Timur","Kalimantan Utara","Sulawesi Utara",
    "Sulawesi Tengah","Sulawesi Selatan","Sulawesi Tenggara","Gorontalo","Sulawesi Barat","Maluku",
    "Maluku Utara","Papua","Papua Barat","Papua Selatan","Papua Tengah","Papua Pegunungan","Papua Barat Daya"
)
def _name(label):
    return re.escape(label.casefold()).replace(r"\ ",r"\s+")

def table(source):
    if not charts.eligible(source):return None
    u=source.get("resolved_url") or source.get("url") or ""
    host=urlsplit(u).hostname or ""
    is_original=source.get("type")=="PUBLIC_OFFICIAL" and source.get("read_status")=="READ" and (host=="bps.go.id" or host.endswith(".bps.go.id"))
    is_copy=u==MIRROR and source.get("type")=="PUBLIC_REPORT" and source.get("basis")==COPY_BASIS
    if not (is_original or is_copy):return None
    text=charts.norm(source["excerpt"]).replace("|"," ")
    text=re.sub(r"\s+"," ",text)
    hits=list(re.finditer(HEADER,text))
    for hit in hits:
        block=re.split(r"\blampiran\s+82\b",text[hit.end():hit.end()+10000],1)[0]
        # A table of contents entry is not evidence; the actual header must
        # describe one findings and two report columns in that exact order.
        if not re.search(r"temuan\s+laporan\s+provinsi\s+registrasi\s+registrasi\s+tidak registrasi|provinsi\s+temuan registrasi\s+laporan registrasi\s+laporan tidak registrasi|provinsi\s+temuan\s+laporan\s+registrasi\s+registrasi\s+tidak registrasi",block[:350]):continue
        if not re.search(r"sumber\s*:\s*badan pengawas pemilu",block):continue
        rows={}
        for name in (*PROVINCES,"Jumlah"):
            # Names that are prefixes of other names cannot consume them.
            pattern=(r"(?<!kepulauan )" if name=="Riau" else "")+r"(?<!\w)"+_name(name)+r"\s+("+NUM+r")\s+("+NUM+r")\s+("+NUM+r")(?![\d.,])"
            matches=re.findall(pattern,block)
            if len(matches)!=1:break
            nums=matches[0]
            if all(n in ("-","–","—") for n in nums):rows[name]=None
            elif any(n in ("-","–","—") for n in nums):break
            else:
                values=tuple(charts.number(n) for n in nums)
                if any(v is None or v!=int(v) or v<0 for v in values):break
                rows[name]=tuple(int(v) for v in values)
        if len(rows)!=len(PROVINCES)+1 or rows["Jumlah"] is None:continue
        totals=rows.pop("Jumlah")
        if tuple(sum(v[i] for v in rows.values() if v is not None) for i in range(3))!=totals:continue
        return rows,totals
    return None

def augment(public,question,today):
    if not leads.provincial_reports_request(question) or archive.CURRENT.search(question) or public.get("status") in ("NOT_SELECTED","NOT_NEEDED","SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED"):return public
    # Respect a request for original official-only evidence.
    if re.search(r"\b(?:official (?:sources?|data) only|only official|original (?:source|publication) only|sumber resmi saja|hanya (?:sumber|data) resmi)\b",question,re.I):return public
    rows=public.get("sources") or []
    if any(table(r) for r in rows):return public
    try:
        doc=json.loads(Path(__file__).with_name("provincial_public_copy.json").read_text(encoding="utf-8"))
        if doc["inspected_on"]>str(today)[:10] or doc["copy_url"]!=MIRROR:return public
        source={"id":"WEB-ARCHIVE-BPS-PROVINCE-COPY","type":"PUBLIC_REPORT","title":"Statistik Politik 2024 — publicly accessible copy, Appendix 81 (BPS; data: BAWASLU)","url":MIRROR,"resolved_url":MIRROR,
                "excerpt":doc["excerpt"],"read_status":"SAVED_SNAPSHOT","basis":COPY_BASIS,"published_at":"2024-12-16","consulted_at":doc["inspected_on"],
                "section":"Appendix 81, printed p. 214; public copy, original PDF not independently read",
                "reason":"Previously inspected public reproduction of the BPS table; all three column totals reconcile. Original BPS publication link listed separately.",
                "reliability":"PUBLIC_COPY_NOT_PRIMARY_VERIFIED","duplicate_of":"","document_type":"PUBLIC_STATISTICAL_PUBLICATION_COPY"}
        if not table(source):return public
        index={"id":"WEB-ARCHIVE-BPS-PROVINCE-INDEX","type":"PUBLIC_OFFICIAL","title":"BPS — Statistik Politik 2024 (original publication catalogue)","url":leads._BPS_POLITICS_2024,"resolved_url":leads._BPS_POLITICS_2024,
               "excerpt":"Statistik Politik 2024; catalogue 4601003; publication number 04300.24008; release 2024-12-16; revision 2025-01-14; sources KPU, Bawaslu and DKPP. Appendix 81 is listed at printed page 214 in the publication contents.","read_status":"SAVED_SNAPSHOT","basis":"PUBLIC_CATALOGUE_COPY","published_at":"2024-12-16","consulted_at":doc["inspected_on"],
               "section":"Publication catalogue and contents, not numerical table","reason":"Previously inspected official publication catalogue; does not independently verify the copy's individual figures.","duplicate_of":"","document_type":"OFFICIAL_PUBLICATION_CATALOGUE"}
    except (OSError,ValueError,KeyError,TypeError):return public
    return {**public,"sources":[source,index,*rows],"status":"READ_SOURCES_AVAILABLE" if any(r.get("read_status")=="READ" for r in rows) else "PRIOR_READ_SNAPSHOT",
            "attempts":[*(public.get("attempts") or []),{"phase":"historical public reproduction","status":"PUBLIC_COPY_USED","discovered":2,"leads":[{"url":r["url"],"title":r["title"],"selected":True,"read_status":r["read_status"],"reason":r["reason"]} for r in (source,index)]}]}

def recover(sources,question,language):
    n=leads.provincial_reports_request(question)
    if not n or archive.CURRENT.search(question):return None
    options=[(r,v) for r in sources[:40] if (v:=table(r))]
    if not options:return None
    options.sort(key=lambda pair:pair[0].get("read_status")!="READ")
    source,(rows,totals)=options[0]
    # If two primary readings disagree, don't silently choose an arbitrary one.
    if any(r.get("read_status")=="READ" and v!=(rows,totals) for r,v in options[1:]):return None
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    tr=lambda *args:args[lang]
    items=sorted(((k,v[1]+v[2]) for k,v in rows.items() if v is not None),key=lambda x:(-x[1],x[0]))
    display=items[:n]
    if len(display)<2:return None
    c=" [["+source["id"]+"]]"
    used=[source["id"]]
    title=tr("Reported electoral violations by province","Laporan dugaan pelanggaran Pemilu menurut provinsi","Laporan dakwaan pelanggaran pilihan raya mengikut negeri")
    unit=tr("Reports","Laporan","Laporan")
    counts=", ".join(f"**{k}** ({v:,})" for k,v in display[:3])
    missing=[k for k,v in rows.items() if v is None]
    body=tr(f"BPS's Statistik Politik 2024 (Appendix 81, data attributed to BAWASLU) records **{totals[1]+totals[2]:,} public reports**: {totals[1]:,} registered and {totals[2]:,} not registered. The comparison sums those two report columns for each province and excludes the separate {totals[0]:,} BAWASLU findings.",
            f"Statistik Politik 2024 BPS (Lampiran 81, sumber Bawaslu) mencatat **{totals[1]+totals[2]:,} laporan**: {totals[1]:,} diregistrasi dan {totals[2]:,} tidak diregistrasi. Perbandingan menjumlahkan dua kolom laporan per provinsi, tanpa {totals[0]:,} temuan Bawaslu.",
            f"Statistik Politik 2024 BPS (Lampiran 81, sumber Bawaslu) merekodkan **{totals[1]+totals[2]:,} laporan**: {totals[1]:,} didaftarkan dan {totals[2]:,} tidak didaftarkan. Perbandingan menjumlahkan dua lajur laporan bagi setiap negeri, tanpa {totals[0]:,} penemuan Bawaslu.")+c
    body+="\n\n"+tr(f"Among {len(items)} provinces with numerical observations, the leading provinces are {counts}. Tied values share the same rank. The chart shows the {len(display)} highest observed counts, not the rate of violations or the number of confirmed violations.",
                      f"Dari {len(items)} provinsi dengan angka tersedia, yang tertinggi adalah {counts}. Nilai sama memiliki peringkat yang sama. Grafik menunjukkan {len(display)} jumlah laporan tertinggi, bukan tingkat atau jumlah pelanggaran terbukti.",
                      f"Daripada {len(items)} negeri dengan angka tersedia, yang tertinggi ialah {counts}. Nilai sama berkongsi kedudukan. Carta menunjukkan {len(display)} jumlah laporan tertinggi, bukan kadar atau jumlah pelanggaran disahkan.")+c
    if missing:body+="\n\n"+tr("No figure is shown for: ", "Tidak ada angka untuk: ", "Tiada angka bagi: ")+", ".join(missing)+tr(". These entries are missing, not zero.",". Entri ini kosong, bukan nol.",". Entri ini tiada, bukan sifar.")+c
    if source.get("basis")==COPY_BASIS:
        index=next((r for r in sources if r.get("id")=="WEB-ARCHIVE-BPS-PROVINCE-INDEX"),None)
        if index:used.append(index["id"])
        body+="\n\n"+tr("Source limitation: live access to the original numerical table was unsuccessful. This chart uses a previously inspected public copy of Appendix 81; all three column totals reconcile, but the figures were not independently compared with the original PDF. The original BPS catalogue is linked separately.",
                         "Batasan sumber: akses langsung ke tabel asli belum berhasil. Grafik memakai salinan publik Lampiran 81 yang telah diperiksa; ketiga total kolom sesuai, tetapi angka belum dibandingkan secara independen dengan PDF asli. Katalog BPS asli ditautkan terpisah.",
                         "Had sumber: akses langsung ke jadual asal tidak berjaya. Carta menggunakan salinan awam Lampiran 81 yang telah diperiksa; ketiga-tiga jumlah lajur sepadan, tetapi angka belum dibandingkan secara bebas dengan PDF asal. Katalog BPS asal dipautkan berasingan.")+c+(" [["+index["id"]+"]]" if index else "")
    points=[{"label":k,"value":v,"source_id":source["id"]} for k,v in display]
    chart={"type":"bar","title":title,"unit":unit,"period":"2024","points":points,"language":language,"public_statistical":True,"source_ids":used,"partial_coverage":bool(missing) or source.get("basis")==COPY_BASIS}
    answer={"title":title,"body":body,"source_ids":used,"open_questions":[],"follow_up_suggestions":[],
            "table":{"title":title,"columns":[tr("Province","Provinsi","Negeri"),unit,tr("Source","Sumber","Sumber")],"rows":[[k,str(v),c.strip()] for k,v in display]}}
    return answer,chart
