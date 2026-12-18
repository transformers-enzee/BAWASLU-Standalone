"""Evidence-driven national Bawaslu election statistics.

The official publication table is parsed as a whole rather than matched
against a model's prose. Historic publication fallback is the existing public
archive, NOT a KD document, current live data, or a stored answer.
"""
import re
from urllib.parse import urlsplit
from . import charts, statistical_archive as archive, statistical_leads as leads
from .public_chart_recovery import VIOLATION_TYPES, _pair

ROWS = (
    ("Temuan","Findings","Temuan","Penemuan"),
    ("Laporan","Reports","Laporan","Laporan"),
    ("Diregistrasi","Registered","Diregistrasi","Didaftarkan"),
    ("Tidak Diregistrasi","Not registered","Tidak diregistrasi","Tidak didaftarkan"),
    ("Pelanggaran","Classified violations","Pelanggaran","Pelanggaran"),
    ("Bukan Pelanggaran","Non-violations","Bukan pelanggaran","Bukan pelanggaran"),
    ("Administratif","Administrative violations","Pelanggaran administrasi","Pelanggaran pentadbiran"),
    ("Kode Etik","Ethical-code violations","Pelanggaran kode etik","Pelanggaran kod etika"),
    ("Tindak Pidana","Criminal violations","Pelanggaran tindak pidana","Pelanggaran jenayah"),
    ("Pelanggaran Peraturan Perundang-undangan Lainnya","Other statutory violations","Pelanggaran peraturan perundang-undangan lainnya","Pelanggaran undang-undang lain"),
)
NUM=r"\d+(?:[.,]\d{3})*"
KINDS={"types":tuple(r[0] for r in ROWS[6:]),"intake":("Temuan","Laporan"),
       "registration":("Diregistrasi","Tidak Diregistrasi"),"outcomes":("Pelanggaran","Bukan Pelanggaran")}
BLOCKED={"NOT_SELECTED","NOT_NEEDED","SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED"}

def _authority(row):
    if not charts.eligible(row) or row.get("type")!="PUBLIC_OFFICIAL":return False
    if row.get("read_status")!="READ" and row.get("basis")!=archive.BASIS:return False
    try:url=urlsplit(row.get("resolved_url") or row.get("url") or "")
    except ValueError:return False
    return url.scheme=="https" and (url.hostname=="bawaslu.go.id" or str(url.hostname).endswith(".bawaslu.go.id"))

def table(row):
    if not _authority(row):return {}
    # Exact table and year-column headers exclude the adjacent Pilkada table.
    excerpt=charts.norm(row["excerpt"]).replace("|"," ")
    excerpt=re.sub(r"\s+"," ",excerpt)
    match=re.search(r"\btabel\s*7\s*[:.]?\s*hasil penanganan pelanggaran pemilu\s+kategori\s+klasifikasi\s+pemilu\s+2019\s+pemilu\s+2024\b",excerpt)
    if not match:return {}
    block=re.split(r"\btabel\s*8\b",excerpt[match.end():match.end()+2500])[0]
    block=re.sub(r"\[page \d+\]|[-–]\s*\d{1,3}\s*[-–]"," ",block)
    values={}
    for name,*_ in ROWS:
        # Exclude the longer labels so they cannot match a shorter suffix.
        lead=r"(?<!\w)"
        if name=="Diregistrasi":lead=r"(?<!tidak )(?<!\w)"
        if name=="Pelanggaran":lead=r"(?<!bukan )(?<!\w)"
        matches=re.findall(lead+re.escape(name.casefold()).replace(r"\-",r"[-–\s]*")+r"\s+("+NUM+r")\s+("+NUM+r")(?![\d.,])",block)
        nums={tuple(charts.number(x) for x in m) for m in matches}
        if len(nums)==1:
            pair=next(iter(nums))
            if all(n is not None and n==int(n) and 0<=n<=10**9 for n in pair):values[name]=tuple(int(n) for n in pair)
    return values

def workbook(row):
    """Read an explicit national total row in the official violation-types
    workbook. Column alignment is required; never sum a truncated regional
    preview or confuse another workbook with this dataset.
    """
    if not _authority(row) or row.get("read_status")!="READ":return {}
    url=(row.get("resolved_url") or row.get("url") or "").split("#")[0]
    if url!=leads._BAWASLU_VIOLATION_XLSX["types"][0]:return {}
    variants={
        "Administratif":r"(?:pelanggaran )?administra(?:tif|si)",
        "Kode Etik":r"(?:pelanggaran )?kode etik",
        "Tindak Pidana":r"(?:pelanggaran )?(?:tindak )?pidana",
        "Pelanggaran Peraturan Perundang-undangan Lainnya":r"(?:pelanggaran )?(?:peraturan )?perundang[- ]undangan lainnya|pelanggaran hukum lainnya",
        "Pelanggaran":r"(?:jumlah|total) (?:kasus )?pelanggaran",
    }
    candidates=[];headers={}
    for line in row["excerpt"].splitlines():
        m=re.match(r"^\[(.+?) row (\d+)\]\s*(.*)$",line)
        if not m:continue
        sheet=m[1];cells=[charts.norm(x) for x in m[3].rsplit(" :: ",1)[-1].split("|")]
        indices={}
        for name,pattern in variants.items():
            matches=[i for i,c in enumerate(cells) if re.fullmatch(pattern,c,re.I)]
            if len(matches)==1:indices[name]=matches[0]
        if all(name in indices for name in KINDS["types"]):
            headers[sheet]=indices
            continue
        if sheet not in headers or not any(re.fullmatch(r"(?:jumlah|total|indonesia|nasional|jumlah nasional|total nasional)",c) for c in cells[:3]):continue
        values={}
        for name,i in headers[sheet].items():
            if i>=len(cells):break
            value=charts.number(cells[i])
            if value is None or value<0 or value!=int(value):break
            values[name]=int(value)
        if _enough(values,"types"):candidates.append(values)
    return candidates[0] if candidates and all(v==candidates[0] for v in candidates) else {}

def article(row):
    """A separately published breakdown, never blended with the table."""
    if not _authority(row):return {}
    source=charts.norm(row["excerpt"])
    anchor=r"\bpemilu\s+(?:serentak\s+)?(?:tahun\s+)?2024\b"
    cutoff=r"\b(?:pemilu|pemilihan|pilkada)\s+(?:serentak\s+)?(?:tahun\s+)?(?:19|20)\d{2}\b"
    found=[]
    total=None
    for hit in re.finditer(anchor,source):
        block=re.split(cutoff,source[hit.end():hit.end()+1100],maxsplit=1)[0]
        m=re.search(r"\bjumlah perkara yang dapat dikategorikan sebagai pelanggaran\s+(?:sebanyak|sebesar|mencapai)\s+("+NUM+r")\s+kasus\b",block)
        if m:total=charts.number(m[1])
        vals=[]
        for family in VIOLATION_TYPES:
            numbers=_pair(block,family[3],("kasus","perkara"),implicit_before=True)
            if len(numbers)!=1:break
            n=next(iter(numbers))
            if n is None or n<0 or n!=int(n):break
            vals.append(int(n))
        if len(vals)==4:found.append(dict(zip(("Kode Etik","Administratif","Pelanggaran Peraturan Perundang-undangan Lainnya","Tindak Pidana"),vals)))
    if not found or any(f!=found[0] for f in found):return {}
    return {**found[0],**({"Pelanggaran":int(total)} if total is not None and total==int(total) else {})}

def _snapshot(doc, suffix, excerpt, section=None):
    return {"id":"WEB-ARCHIVE-BAWASLU-VIOLATIONS-"+suffix,"type":"PUBLIC_OFFICIAL",
            "title":doc["title"],"url":doc["url"],"resolved_url":doc["url"],
            "excerpt":excerpt,"read_status":"SAVED_SNAPSHOT","basis":archive.BASIS,
            "consulted_at":doc["verified_on"],"published_at":doc["published_at"],
            "section":section or doc["section"],"reason":"Previously inspected official historical publication; not a live read.",
            "reliability":"OFFICIAL_PUBLICATION_ARCHIVE","document_type":"OFFICIAL_STATISTICAL_ARCHIVE","duplicate_of":"",
            "search_dimensions":["National Pemilu historical violations"]}

def _enough(values,kind):
    return all(k in values for k in (("Pelanggaran",) if kind=="trend" else KINDS[kind]))

def augment(public,question,today):
    kind=leads.violation_request(question)
    if not kind or archive.CURRENT.search(question) or public.get("status") in BLOCKED:return public
    if not today or str(today)[:4]<="2024":return public
    rows=public.get("sources") or []
    if any(_enough(table(s),kind) or (kind=="types" and (_enough(article(s),kind) or _enough(workbook(s),kind))) for s in rows):return public
    try:
        doc=archive._load()["bawaslu_violations"]
        if doc["verified_on"]>str(today)[:10]:return public
        excerpt="Tabel 7 Hasil Penanganan Pelanggaran Pemilu\nKategori | Klasifikasi | Pemilu 2019 | Pemilu 2024\n"+"\n".join(" | ".join(r) for r in doc["rows"])
        added=[_snapshot(doc,"RENSTRA",excerpt)]
        if not _enough(table(added[0]),kind):return public
        if kind=="types":
            # Independently inspected alternative publication, not a second
            # dataset to merge into the Renstra category values.
            cmp=doc["comparison"]
            evidence=(f"Pemilu Serentak tahun 2024, jumlah perkara yang dapat dikategorikan sebagai pelanggaran sebanyak {cmp['total']} kasus. "
                      f"Pemilu Serentak tahun 2024: pelanggaran kode etik {cmp['ethical']} kasus; pelanggaran administrasi {cmp['administrative']} kasus; "
                      f"pelanggaran peraturan perundang-undangan lainnya {cmp['other']} kasus; pelanggaran tindak pidana {cmp['criminal']} kasus.")
            added.append(_snapshot({**cmp,"verified_on":doc["verified_on"]},"CIMAHI",evidence))
    except (OSError,ValueError,KeyError,TypeError):return public
    return {**public,"sources":[*rows,*added],"statistical_archive_used":True,
            "status":"READ_SOURCES_AVAILABLE" if any(s.get("read_status")=="READ" for s in rows) else "PRIOR_READ_SNAPSHOT",
            "attempts":[*(public.get("attempts") or []),{"phase":"official historical publication archive","status":"ARCHIVE_USED",
              "dimension":"National Pemilu historical violations","discovered":len(added),
              "leads":[{"url":s["url"],"title":s["title"],"selected":True,"read_status":s["read_status"],"reason":s["reason"]} for s in added]}]}

def recover(rows,question,language):
    kind=leads.violation_request(question)
    if not kind or archive.CURRENT.search(question):return None
    rows=rows[:40]
    tables=[(s,table(s)) for s in rows]
    articles=[(s,article(s)) for s in rows] if kind=="types" else []
    # Prefer a complete live official table, then a complete live article,
    # then a previously verified table. Never combine different revisions.
    options=[(s,v,"table") for s,v in tables if _enough(v,kind)]
    options.extend((s,v,"article") for s,v in articles if _enough(v,kind))
    if kind=="types":
        options.extend((s,v,"workbook") for s in rows if _enough((v:=workbook(s)),kind))
    if not options:return None
    options.sort(key=lambda x:(x[0]["read_status"]!="READ",{"workbook":0,"table":1,"article":2}[x[2]]))
    s,values,basis=options[0]
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    choose=lambda *args:args[lang]
    def fmt(n):return f"{n:,}".replace(",",".") if lang==1 else f"{n:,}"
    def pct(n,digits=1):return f"{n:.{digits}f}".replace(".",",") if lang==1 else f"{n:.{digits}f}"
    cite=lambda row:"[["+row["id"]+"]]"
    title={"types":choose("Classified electoral violations by type","Pelanggaran Pemilu menurut jenis","Pelanggaran pilihan raya mengikut jenis"),
           "intake":choose("Reported and identified matters","Laporan dan temuan perkara","Laporan dan penemuan kes"),
           "registration":choose("Case registration status","Status registrasi perkara","Status pendaftaran kes"),
           "outcomes":choose("Classified handling outcomes","Hasil penanganan perkara","Hasil pengendalian kes"),
           "trend":choose("Classified electoral violations by election year","Pelanggaran Pemilu menurut tahun","Pelanggaran mengikut tahun pilihan raya")}[kind]
    labels={r[0]:r[lang+1] for r in ROWS}
    val=lambda key:values[key][1] if basis=="table" else values[key]
    if kind=="trend":
        pts=[{"label":y,"value":values["Pelanggaran"][i],"source_id":s["id"]} for i,y in enumerate(("2019","2024"))]
    else:
        pts=[{"label":labels[k],"value":val(k),"source_id":s["id"]} for k in KINDS[kind]]
        pts.sort(key=lambda p:-p["value"])
    total=sum(p["value"] for p in pts)
    c=cite(s)
    period="2019–2024" if kind=="trend" else "2024"
    a,b=pts[0],pts[1]
    counts=", ".join(f"**{p['label']}** ({fmt(p['value'])})" for p in pts)
    used=[s["id"]]
    if kind=="trend":
        change=b["value"]-a["value"]
        direction=choose("decreased" if change<0 else "increased","turun" if change<0 else "naik","menurun" if change<0 else "meningkat")
        relative=pct(abs(change)*100/a["value"]) if a["value"] else None
        body=choose(f"BAWASLU recorded **{fmt(a['value'])} classified violations in 2019 and {fmt(b['value'])} in 2024**.",
                    f"Bawaslu mencatat **{fmt(a['value'])} pelanggaran pada Pemilu 2019 dan {fmt(b['value'])} pada 2024**.",
                    f"Bawaslu merekodkan **{fmt(a['value'])} pelanggaran pada pilihan raya 2019 dan {fmt(b['value'])} pada 2024**.")+" "+c
        body+="\n\n"+choose(f"The count {direction} by **{fmt(abs(change))} cases**",f"Jumlah {direction} **{fmt(abs(change))} kasus**",f"Jumlah {direction} **{fmt(abs(change))} kes**")+(f" ({relative}%)" if relative else "")+". "+choose("These are election-period totals, not annual observations or a measure of undetected violations. A change in recorded cases alone does not establish a causal explanation.","Ini adalah jumlah per periode Pemilu, bukan data tahunan atau ukuran pelanggaran yang tidak terdeteksi. Perubahan jumlah tercatat saja tidak membuktikan penyebabnya.","Ini jumlah bagi setiap pilihan raya, bukan data tahunan atau ukuran pelanggaran yang tidak dikesan. Perubahan angka direkodkan sahaja tidak membuktikan puncanya.")+" "+c
        typ="line" if charts.LINE_REQUEST.search(question) else "bar"
    elif kind=="types":
        reported=val("Pelanggaran") if "Pelanggaran" in values else None
        body=(choose(f"BAWASLU reported **{fmt(reported)} cases classified as violations** during Indonesia's 2024 General Election.",
                     f"Bawaslu melaporkan **{fmt(reported)} kasus yang diklasifikasikan sebagai pelanggaran** pada Pemilu 2024.",
                     f"Bawaslu melaporkan **{fmt(reported)} kes yang diklasifikasikan sebagai pelanggaran** pada pilihan raya umum 2024.") if reported is not None else choose("BAWASLU published a breakdown of classified electoral violations for the 2024 General Election.","Bawaslu menerbitkan rincian pelanggaran Pemilu 2024.","Bawaslu menerbitkan pecahan pelanggaran pilihan raya umum 2024."))+" "+c
        body+="\n\n"+choose("The published category counts are: ","Rincian kategori yang dipublikasikan: ","Pecahan kategori yang diterbitkan: ")+counts+". "+c
        body+="\n\n"+choose(f"**{a['label']}** constitute the largest reported category, followed by {b['label']}. The counts concern BAWASLU's classification of cases, not court convictions, unique offenders or all allegations.",
                     f"**{a['label']}** merupakan kategori terbesar, diikuti {b['label']}. Angka ini merupakan klasifikasi perkara oleh Bawaslu, bukan putusan pengadilan, pelaku unik atau seluruh dugaan.",
                     f"**{a['label']}** ialah kategori terbesar, diikuti {b['label']}. Angka ini ialah klasifikasi kes oleh Bawaslu, bukan sabitan mahkamah, pelaku unik atau semua dakwaan.")+" "+c
        if reported is None:
            body+="\n\n"+choose(f"The displayed categories sum to **{fmt(total)}**; a separate overall total is not verified in this dataset.",f"Kategori yang ditampilkan berjumlah **{fmt(total)}**; total keseluruhan terpisah belum terverifikasi dalam dataset ini.",f"Kategori yang dipaparkan berjumlah **{fmt(total)}**; jumlah keseluruhan berasingan belum disahkan dalam set data ini.")+" "+c
        if reported is not None and total!=reported:
            body+="\n\n"+choose(f"The four rows sum to **{fmt(total)}**, which differs from the separately reported total of {fmt(reported)} by {fmt(abs(total-reported))}. The publication does not reconcile the figures. The category comparison preserves the published figures without inventing a residual or presenting them as shares of the overall total.",
                            f"Jumlah empat kategori adalah **{fmt(total)}**, berbeda {fmt(abs(total-reported))} dari total {fmt(reported)} yang dilaporkan terpisah. Publikasi tidak menjelaskan selisih tersebut. Perbandingan kategori mengikuti publikasi tanpa menambah kategori rekaan atau menyatakannya sebagai persentase total.",
                            f"Jumlah empat kategori ialah **{fmt(total)}**, berbeza {fmt(abs(total-reported))} daripada jumlah {fmt(reported)} yang dilaporkan berasingan. Penerbitan tidak menjelaskan perbezaan ini. Perbandingan kategori menggunakan angka diterbitkan tanpa mereka baki atau mendakwa peratus daripada jumlah keseluruhan.")+" "+c
        for alt,other,ab in options[1:]:
            if alt["id"]==s["id"] or "Administratif" not in other:continue
            ov=other["Administratif"][1] if ab=="table" else other["Administratif"]
            if ov!=val("Administratif"):
                body+="\n\n"+choose(f"Another official Bawaslu publication gives {fmt(ov)} administrative violations instead of {fmt(val('Administratif'))}. These versions are not combined; the category comparison uses a single cited publication.",
                    f"Publikasi resmi Bawaslu lain menyebut {fmt(ov)} pelanggaran administrasi, bukan {fmt(val('Administratif'))}. Kedua versi tidak digabungkan; perbandingan kategori menggunakan satu publikasi yang dikutip.",
                    f"Penerbitan rasmi Bawaslu lain menyatakan {fmt(ov)} pelanggaran pentadbiran, bukan {fmt(val('Administratif'))}. Kedua-dua versi tidak digabungkan; perbandingan kategori menggunakan satu penerbitan yang dipetik.")+" "+c+" "+cite(alt)
                used.append(alt["id"]);break
        typ="doughnut" if charts.PIE_REQUEST.search(question) and reported==total and total>0 else "bar"
    else:
        body=choose(f"BAWASLU's official table records **{fmt(total)} matters in the displayed {title.lower()} categories** for the 2024 General Election: ",
                    f"Tabel resmi Bawaslu mencatat **{fmt(total)} perkara dalam kategori {title.lower()} yang ditampilkan** pada Pemilu 2024: ",
                    f"Jadual rasmi Bawaslu merekodkan **{fmt(total)} kes dalam kategori {title.lower()} yang dipaparkan** pada pilihan raya umum 2024: ")+counts+". "+c
        share=pct(100*a["value"]/total) if total else None
        if share and kind=="registration":
            aa,bb=pct(100*a["value"]/total,2),pct(100*b["value"]/total,2)
            body+="\n\n"+choose(f"**{a['label']}: {aa}%**; **{b['label']}: {bb}%**. Both shares use {fmt(total)} matters with a recorded registration status as the denominator.",
                                    f"**{a['label']}: {aa}%**; **{b['label']}: {bb}%**. Kedua persentase menggunakan {fmt(total)} perkara dengan status registrasi sebagai penyebut.",
                                    f"**{a['label']}: {aa}%**; **{b['label']}: {bb}%**. Kedua-dua peratus menggunakan {fmt(total)} kes dengan status pendaftaran sebagai penyebut.")+" "+c
        elif share:
            body+="\n\n"+choose(f"**{a['label']}** accounts for {share}% of the two listed categories.",f"**{a['label']}** mencakup {share}% dari dua kategori tersebut.",f"**{a['label']}** merangkumi {share}% daripada dua kategori tersebut.")+" "+c
        detail={"intake":choose("Reports and findings are intake categories, not confirmed violations.","Laporan dan temuan adalah kategori penerimaan perkara, bukan pelanggaran yang terbukti.","Laporan dan penemuan ialah kategori penerimaan kes, bukan pelanggaran yang disahkan."),
                "registration":choose("Registration status is not a finding of guilt, investigation completion or enforcement outcome.","Status registrasi tidak menunjukkan pelanggaran terbukti, investigasi selesai atau hasil penindakan.","Status pendaftaran bukan bukti kesalahan, siasatan selesai atau hasil penguatkuasaan."),
                "outcomes":choose("These are the two displayed handling outcome categories, not all reports or a count of court convictions.","Ini dua kategori hasil penanganan yang ditampilkan, bukan seluruh laporan atau jumlah putusan pidana.","Ini dua kategori hasil pengendalian yang dipaparkan, bukan semua laporan atau jumlah sabitan mahkamah.")}[kind]
        body+=" "+detail+" "+c
        # Registration and intake are exclusive in Table 7 and reconcile
        # against one another. Outcome figures differ from registrations:
        # display the two listed outcomes, but don't imply all cases resolved.
        reconciled=(kind in ("intake","registration") and all(k in values for k in KINDS["intake"]+KINDS["registration"]) and sum(val(k) for k in KINDS["intake"])==sum(val(k) for k in KINDS["registration"]))
        distribution=charts.distribution_requested(question) or (kind=="registration" and re.search(r"\b(?:percentage|percent|persen|persentase|peratus|peratusan|distribution|distribusi)\b",question,re.I) and not charts.BAR_REQUEST.search(question))
        typ="doughnut" if distribution and reconciled and total>0 else "bar"
    unit=choose("Cases","Kasus","Kes")
    chart={"type":typ,"title":title,"unit":unit,"period":period,"points":pts,"language":language,"public_statistical":True}
    answer={"title":title,"body":body,"draft":"","table":{"title":title,"columns":[choose("Category / year","Kategori / tahun","Kategori / tahun"),unit,choose("Source","Sumber","Sumber")],"rows":[[p["label"],fmt(p["value"]),c] for p in pts]},"source_ids":used,"open_questions":[],"follow_up_suggestions":[]}
    return answer,chart
