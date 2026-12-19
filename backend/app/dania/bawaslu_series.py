"""National 2024 prevention categories from official Bawaslu Table 5.
No other election, geography, metric or private source is substituted.
"""
import re
from urllib.parse import urlsplit
from . import charts, statistical_archive as archive, statistical_leads as leads

LABELS = (
    ("Identifikasi Kerawanan","Risk identification","Pengenalpastian risiko"),
    ("Pendidikan","Education","Pendidikan"),
    ("Partisipasi Masyarakat","Public participation","Penyertaan masyarakat"),
    ("Kerja sama","Cooperation","Kerjasama"),
    ("Publikasi","Publications","Penerbitan"),
    ("Naskah Dinas","Official correspondence","Surat rasmi"),
    ("Kegiatan Lainnya","Other activities","Aktiviti lain"),
)
HEADER = re.compile(r"\bBentuk\s*(?:\|\s*|\s+)Pemilu\s+2024\s*(?:\|\s*|\s+)Pemilihan\s+2024\b",re.I)
TOTAL_HEADER = re.compile(r"\bJenis\s+Pemilihan\s*(?:\|\s*|\s+)Pemilu\s+2024\s*(?:\|\s*|\s+)Pemilihan\s+2024\b",re.I)
NUM=r"[0-9]+(?:[.,][0-9]{3})*"

def observations(row):
    if not charts.eligible(row) or row.get("type")!="PUBLIC_OFFICIAL":return {},None
    try:host=(urlsplit(row.get("resolved_url") or row.get("url") or "").hostname or "").lower()
    except ValueError:return {},None
    if not (host=="bawaslu.go.id" or host.endswith(".bawaslu.go.id")):return {},None
    if row.get("read_status")!="READ" and row.get("basis")!=archive.BASIS:return {},None
    excerpt=str(row.get("excerpt") or "")[:18000]
    table=re.search(r"\bTabel\s*5\s*[:.]?\s*Jumlah\s+Bentuk\s+Pencegahan\s+Bawaslu\b",excerpt,re.I)
    if not table:return {},None
    header=HEADER.search(excerpt,table.end())
    if not header or header.start()-table.end()>400:return {},None
    rest=excerpt[header.end():header.end()+4200]
    cutoff=re.search(r"\bTabel\s*6\b",rest,re.I)
    block=rest[:cutoff.start()] if cutoff else rest
    values={}
    for label,_,_ in LABELS:
        matches=re.findall(r"(?im)^\s*(?:\|\s*)?"+re.escape(label)+r"\s*(?:\|\s*|\s{2,})("+NUM+r")\s*(?:\|\s*|\s{2,})("+NUM+r")\s*\|?\s*$",block)
        if not matches:
            # Native PDF layout may collapse whitespace to single spaces.
            matches=re.findall(r"(?im)^\s*"+re.escape(label)+r"\s+("+NUM+r")\s+("+NUM+r")\s*$",block)
        counts={charts.number(x[0]) for x in matches}
        if len(counts)==1:
            count=next(iter(counts))
            if count is not None and 0<=count<=10**9 and count==int(count):values[label]=int(count)
    total=None
    if cutoff:
        later=rest[cutoff.start():]
        th=TOTAL_HEADER.search(later)
        if th:
            totals=re.findall(r"(?im)^\s*(?:\|\s*)?Pencegahan\s*(?:\|\s*|\s{2,})("+NUM+r")\s*(?:\|\s*|\s{2,})("+NUM+r")\s*\|?\s*$",later[th.end():th.end()+1000])
            if len(set(totals))==1:total=charts.number(totals[0][0])
    return values,total

def augment(public,question,today):
    if not leads.bawaslu_prevention_request(question) or archive.CURRENT.search(question):return public
    if public.get("status") in ("NOT_SELECTED","NOT_NEEDED","SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED"):return public
    rows=public.get("sources") or []
    if any(observations(s)[0] for s in rows):return public # never mix live and archived category revisions
    try:
        doc=archive._load()["bawaslu_prevention"]
        if doc["verified_on"]>str(today)[:10]:return public
        excerpt="Tabel 5 Jumlah Bentuk Pencegahan Bawaslu\nBentuk | Pemilu 2024 | Pemilihan 2024\n"+"\n".join(" | ".join(r) for r in doc["rows"])+"\nTabel 6 Dampak Pencegahan\nJenis Pemilihan | Pemilu 2024 | Pemilihan 2024\nPencegahan | "+" | ".join(doc["totals"])
        row={"id":"WEB-ARCHIVE-BAWASLU-RENSTRA-2024-PREVENTION","type":"PUBLIC_OFFICIAL","title":doc["title"],"url":doc["url"],"resolved_url":doc["url"],"excerpt":excerpt,"read_status":"SAVED_SNAPSHOT","basis":archive.BASIS,"consulted_at":doc["verified_on"],"published_at":doc["published_at"],"section":doc["section"],"reason":"Previously inspected official publication; live category table not readable.","reliability":"OFFICIAL_PUBLICATION_ARCHIVE","document_type":"OFFICIAL_STATISTICAL_ARCHIVE","duplicate_of":"","search_dimensions":["National prevention categories, Pemilu 2024"]}
        if len(observations(row)[0])!=len(LABELS):return public
    except (OSError,ValueError,KeyError,TypeError):return public
    return {**public,"sources":[*rows,row],"statistical_archive_used":True,"status":"READ_SOURCES_AVAILABLE" if any(s.get("read_status")=="READ" for s in rows) else "PRIOR_READ_SNAPSHOT","attempts":[*(public.get("attempts") or []),{"phase":"official historical publication archive","status":"ARCHIVE_USED","dimension":"National prevention categories, Pemilu 2024","discovered":1,"leads":[{"url":row["url"],"title":row["title"],"selected":True,"read_status":"SAVED_SNAPSHOT","reason":row["reason"]}]}]}

def recover(rows,question,language):
    if not leads.bawaslu_prevention_request(question):return None
    candidates=[]
    for s in rows:
        values,total=observations(s)
        if values:candidates.append((s,values,total))
    if not candidates:return None
    # Prefer the richest single comparable source; exclude conflicts rather than blend.
    s,values,total=max(candidates,key=lambda t:len(t[1]))
    values={k:v for k,v in values.items() if all(k not in others or others[k]==v for _,others,_ in candidates)}
    if len(values)<2:return None
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    label_index=(1,0,2)[lang]
    p=[{"label":labels[label_index],"value":values[labels[0]],"source_id":s["id"]} for labels in LABELS if labels[0] in values]
    p.sort(key=lambda x:-x["value"])
    citation="[["+s["id"]+"]]"
    titles=("BAWASLU prevention activities by category","Kegiatan pencegahan Bawaslu menurut kategori","Aktiviti pencegahan Bawaslu mengikut kategori")
    units=("Activities","Kegiatan","Aktiviti")
    fmt=lambda n:f"{int(n):,}".replace(",",".") if lang==1 else f"{int(n):,}"
    intro=("**BAWASLU reports {n} prevention categories for the 2024 General Election.** This is the verified prevention breakdown, not a total of all election monitoring activities.","**Bawaslu melaporkan {n} kategori kegiatan pencegahan Pemilu 2024.** Rincian ini bukan jumlah seluruh kegiatan pengawasan pemilu.","**Bawaslu melaporkan {n} kategori aktiviti pencegahan pilihan raya umum 2024.** Pecahan ini bukan jumlah semua aktiviti pemantauan pilihan raya.")[lang].format(n=len(p))
    finding=("**{a}** was the largest category ({v}), followed by **{b}** ({w}).","Kategori terbesar adalah **{a}** ({v}), diikuti **{b}** ({w}).","Kategori terbesar ialah **{a}** ({v}), diikuti **{b}** ({w}).")[lang].format(a=p[0]["label"],v=fmt(p[0]["value"]),b=p[1]["label"],w=fmt(p[1]["value"]))
    body=intro+" "+citation+"\n\n"+finding+" "+citation
    if len(p)>=3:
        subtotal=sum(x["value"] for x in p)
        if subtotal:
            share=100*sum(x["value"] for x in p[:3])/subtotal
            share_text=f"{share:.1f}".replace(".",",") if lang else f"{share:.1f}"
            analysis=("Together with {third} ({third_n}), the three largest categories account for **{share}% of the {subtotal} activities listed in the verified categories**. The smallest category is {small} ({small_n}). This shows where recorded prevention activity was concentrated; these counts are not numbers of unique participants, monitoring visits or confirmed electoral violations.",
                      "Bersama {third} ({third_n}), tiga kategori terbesar mencakup **{share}% dari {subtotal} kegiatan dalam kategori terverifikasi**. Kategori terkecil adalah {small} ({small_n}). Angka ini menunjukkan konsentrasi kegiatan pencegahan yang dicatat, bukan jumlah peserta unik, kunjungan pengawasan atau pelanggaran Pemilu yang terbukti.",
                      "Bersama {third} ({third_n}), tiga kategori terbesar merangkumi **{share}% daripada {subtotal} aktiviti dalam kategori yang disahkan**. Kategori terkecil ialah {small} ({small_n}). Angka ini menunjukkan tumpuan aktiviti pencegahan yang direkodkan, bukan jumlah peserta unik, lawatan pemantauan atau pelanggaran pilihan raya yang disahkan.")[lang]
            body+="\n\n"+analysis.format(third=p[2]["label"],third_n=fmt(p[2]["value"]),share=share_text,subtotal=fmt(subtotal),small=p[-1]["label"],small_n=fmt(p[-1]["value"]))+" "+citation
    if len(p)==len(LABELS) and total is not None:
        summed=sum(x["value"] for x in p)
        if summed!=total:
            note=("Table 6 separately reports {total} prevention activities, while the seven plotted rows sum to {summed}. The publication does not reconcile this difference; the chart reproduces Table 5 without claiming an exhaustive total.","Tabel 6 melaporkan {total} kegiatan pencegahan, sedangkan tujuh kategori pada grafik berjumlah {summed}. Publikasi tidak merinci selisih ini; grafik mengikuti Tabel 5 tanpa mengklaim total keseluruhan.","Jadual 6 melaporkan {total} aktiviti pencegahan, manakala tujuh kategori berjumlah {summed}. Penerbitan tidak menjelaskan perbezaan ini; carta mengikut Jadual 5 tanpa mendakwa jumlah keseluruhan.")[lang]
            body+="\n\n"+note.format(total=fmt(total),summed=fmt(summed))+" "+citation
    elif len(p)<len(LABELS):
        body+="\n\n"+("Only verified categories are plotted.","Hanya kategori terverifikasi yang ditampilkan.","Hanya kategori yang disahkan dipaparkan.")[lang]
    answer={"title":titles[lang],"body":body,"draft":"","table":{"title":titles[lang],"columns":["Category" if lang==0 else "Kategori",units[lang],"Source" if lang==0 else "Sumber"],"rows":[[x["label"],fmt(x["value"]),citation] for x in p]},"source_ids":[s["id"]],"open_questions":[],"follow_up_suggestions":[]}
    chart={"type":"bar","title":titles[lang],"unit":units[lang],"period":"2024","points":p,"language":language}
    return answer,chart
