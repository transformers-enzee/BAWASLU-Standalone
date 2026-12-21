"""National Bawaslu monthly totals from actual cited, comparable public tables.

No allocation of election-period totals to calendar months, cumulative deltas,
or extrapolation of regional/case-level previews. A partial series must retain
its actual gaps and may not claim calendar-year peaks.
"""
import re
from . import charts, statistical_leads as leads
from .bawaslu_violation_series import _authority
from .public_chart_recovery import _table_blocks

_MONTH_COLUMN=re.compile(r"(?:bulan|month|periode bulan|month/year|bulan/tahun|tahun-bulan|year-month)",re.I)
_YEAR_COLUMN=re.compile(r"(?:tahun|year)",re.I)
_SCOPE_COLUMN=re.compile(r"(?:wilayah|region|scope|cakupan|provinsi|province|negara|country)",re.I)
_NATIONAL=re.compile(r"\b(?:nasional|national|indonesia|nationwide|seluruh indonesia)\b",re.I)
_EXCLUDED=re.compile(r"\b(?:pilkada|pemilihan kepala daerah|regional elections?|kumulatif|cumulative|year.to.date|sampai dengan|hingga bulan|s\.d\.|proyeksi|projection|prediksi|forecast|dugaan|alleged|registration|registrasi|diregistrasi|jenis|type|kategori|category|kampanye|campaign)\b",re.I)
_METRIC={
    "violations": re.compile(r"(?:jumlah |total |number of |count of )?(?:kasus |cases of )?(?:pelanggaran(?: pemilu)?|(?:electoral|election) violations)(?: \(?(?:kasus|cases)\)?)?",re.I),
    "monitoring": re.compile(r"(?:jumlah |total |number of |count of )?(?:kegiatan pengawasan(?: pemilu)?|(?:election )?(?:monitoring|oversight) activities)(?: \(?(?:kegiatan|activities)\)?)?",re.I),
}

def _month(raw,year):
    label=charts.norm(raw).strip(".")
    m=re.fullmatch(r"((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])",label)
    if m:return int(m[2]) if m[1]==year else None
    m=re.fullmatch(r"([a-z]+)\.?\s*((?:19|20)\d{2})?",label)
    if m and (not m[2] or m[2]==year):return leads.MONTH_NUMBER.get(m[1])
    if re.fullmatch(r"0?[1-9]|1[0-2]",label):return int(label)
    return None

def _blocks(excerpt,metric):
    """Also accept a narrow, aligned two-column table in a read PDF page.

    A PDF page must retain the actual month/units header followed by at
    least two complete rows. No free-text numbers or damaged multi-column
    tables are inferred. Each page remains a separate candidate.
    """
    blocks=_table_blocks(excerpt)
    for i,page in enumerate(re.split(r"(?im)^\[Page \d+\]\s*",excerpt)[1:],1):
        lines=page.splitlines()
        for j,header in enumerate(lines):
            cells=re.split(r"\s{2,}|\t+|\s*\|\s*",header.strip())
            if len(cells)!=2 or not _MONTH_COLUMN.fullmatch(cells[0]) or not _METRIC[metric].fullmatch(cells[1]):continue
            rows=[]
            for line in lines[j+1:]:
                parts=re.split(r"\s{2,}|\t+|\s*\|\s*",line.strip())
                if len(parts)!=2 or not re.fullmatch(r"\d+(?:[.,]\d{3})*",parts[1]):break
                rows.append(parts)
            if len(rows)>=2:
                caption=" ".join(lines[max(0,j-3):j])
                blocks[(f"PDF page {i} "+caption,tuple(cells))]=rows
    return blocks

def observations(source,scope):
    if not _authority(source) or source.get("read_status")!="READ":return []
    metric,year,lo,hi=scope
    result=[]
    for (table_id,headers),rows in _blocks(source["excerpt"],metric).items():
        hs=[charts.norm(h) for h in headers]
        context=charts.norm(source.get("title","")+" "+table_id+" "+" ".join(headers))
        if (_EXCLUDED.search(re.sub(r"\b(?:non[- ]?|not )(?=kumulatif|cumulative)(?:kumulatif|cumulative)\b","",context)) or not re.search(r"\b(?:pemilu|general election|election violations|electoral violations)\b",context)
            or not re.search(r"\b"+year+r"\b",context+" "+" ".join(" ".join(r) for r in rows))):continue
        # An explicit period column and an explicit, common measured unit.
        mi=[i for i,h in enumerate(hs) if _MONTH_COLUMN.fullmatch(h)]
        vi=[i for i,h in enumerate(hs) if _METRIC[metric].fullmatch(h)]
        yi=[i for i,h in enumerate(hs) if _YEAR_COLUMN.fullmatch(h)]
        si=[i for i,h in enumerate(hs) if _SCOPE_COLUMN.fullmatch(h)]
        if len(mi)!=1 or len(vi)!=1 or len(yi)>1 or len(si)>1:continue
        if not si and not _NATIONAL.search(context):continue
        # Bare month names are only allowed with an explicit year in
        # table context or a year column; dates alone cannot lend a
        # publication year to other observations.
        explicit_year=bool(re.search(r"\b"+year+r"\b",context))
        values={};conflict=set()
        for row in rows:
            if si and not _NATIONAL.fullmatch(charts.norm(row[si[0]])):continue
            if yi and charts.norm(row[yi[0]])!=year:continue
            raw=row[mi[0]]
            if not (explicit_year or yi or re.search(r"\b"+year+r"\b",raw)):continue
            month=_month(raw,year)
            if month is None or not lo<=month<=hi:continue
            # Do not truncate decimals, interpret unavailable markers
            # as zero, or treat case IDs as counts.
            if not re.fullmatch(r"\d+(?:[.,]\d{3})*",row[vi[0]].strip()):continue
            value=charts.number(row[vi[0]])
            if value is None or value!=int(value) or not 0<=value<=10**9:continue
            if month in values and values[month]!=int(value):conflict.add(month)
            values[month]=int(value)
        result.append(({m:v for m,v in values.items() if m not in conflict},conflict))
    return result

def recover(rows,question,language):
    scope=leads.monthly_request(question)
    if not scope:return None
    metric,year,lo,hi=scope
    options=[(s,v,conflict) for s in rows[:40] for v,conflict in observations(s,scope) if v or conflict]
    if not options:return None
    source,values,_=max(options,key=lambda t:len(t[1]))
    # Use one consistent publication. Conflicting revisions are never
    # merged, and disputed months cannot silently become plotted totals.
    values={m:v for m,v in values.items() if all(m not in c and (m not in other or other[m]==v) for _,other,c in options)}
    if len(values)<2:return None
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    choose=lambda *args:args[lang]
    fmt=lambda n:f"{n:,}".replace(",",".") if lang==1 else f"{n:,}"
    stamp=lambda m:f"{year}-{m:02d}"
    missing=[stamp(m) for m in range(lo,hi+1) if m not in values]
    unit=choose("Cases","Kasus","Kes") if metric=="violations" else choose("Activities","Kegiatan","Aktiviti")
    title=(choose("Monthly national electoral violations","Pelanggaran Pemilu nasional per bulan","Pelanggaran pilihan raya nasional bulanan") if metric=="violations" else choose("Monthly national election monitoring activities","Kegiatan pengawasan Pemilu nasional per bulan","Aktiviti pemantauan pilihan raya nasional bulanan"))
    c="[["+source["id"]+"]]"
    points=[{"label":stamp(m),"value":v,"source_id":source["id"]} for m,v in sorted(values.items())]
    period=f"{stamp(lo)} – {stamp(hi)}"
    scope_phrase=choose("verified months","bulan terverifikasi","bulan disahkan")
    listing="; ".join(f"{stamp(m)}: {fmt(v)}" for m,v in sorted(values.items()))
    body=choose(f"**{len(values)} of {hi-lo+1} requested months** ({period}) have comparable official national observations. The cited monthly figures are {listing}.",
                f"**{len(values)} dari {hi-lo+1} bulan** ({period}) memiliki angka nasional resmi yang sebanding. Rincian bulanan: {listing}.",
                f"**{len(values)} daripada {hi-lo+1} bulan** ({period}) mempunyai angka nasional rasmi yang setanding. Butiran bulanan: {listing}.")+" "+c
    high=max(values.values());low=min(values.values())
    peak=", ".join(stamp(m) for m,v in sorted(values.items()) if v==high)
    trough=", ".join(stamp(m) for m,v in sorted(values.items()) if v==low)
    body+="\n\n"+choose(f"Among the {scope_phrase}, **the highest was {fmt(high)} ({peak}) and the lowest was {fmt(low)} ({trough})**.",
                         f"Di antara {scope_phrase}, **tertinggi {fmt(high)} ({peak}) dan terendah {fmt(low)} ({trough})**.",
                         f"Antara {scope_phrase}, **tertinggi {fmt(high)} ({peak}) dan terendah {fmt(low)} ({trough})**.")+" "+c
    changes=[(m,values[m]-values[m-1]) for m in sorted(values) if m-1 in values]
    if changes:
        m,d=max(changes,key=lambda x:abs(x[1]))
        body+=" "+choose(f"The largest absolute change between consecutive verified months was {d:+,} from {stamp(m-1)} to {stamp(m)}.",
                         f"Perubahan absolut terbesar antara bulan terverifikasi yang berurutan adalah {d:+,} dari {stamp(m-1)} ke {stamp(m)}.".replace(",","."),
                         f"Perubahan mutlak terbesar antara bulan disahkan berturutan ialah {d:+,} dari {stamp(m-1)} ke {stamp(m)}.")+" "+c
    if missing:
        body+="\n\n"+choose("Missing months ("+", ".join(missing)+") are **not zero**. The extrema apply only to observed months; a full-period peak, trend or total cannot be established.",
                               "Bulan yang tidak tersedia ("+", ".join(missing)+") **bukan nol**. Titik tertinggi dan terendah hanya berlaku untuk bulan teramati; tren dan total periode penuh belum dapat dipastikan.",
                               "Bulan yang tiada ("+", ".join(missing)+") **bukan sifar**. Titik tertinggi dan terendah hanya bagi bulan diperhatikan; trend dan jumlah tempoh penuh belum disahkan.")+" "+c
    body+="\n\n"+choose("The chart shows reported monthly counts, not cumulative snapshots. Counts alone cannot establish the causes of changes.",
                          "Grafik menunjukkan jumlah tercatat per bulan, bukan angka kumulatif. Angka saja tidak membuktikan penyebab perubahan.",
                          "Carta menunjukkan jumlah direkodkan setiap bulan, bukan angka kumulatif. Angka sahaja tidak membuktikan punca perubahan.")+" "+c
    chart={"type":"bar" if charts.BAR_REQUEST.search(question) else "line","title":title,"unit":unit,"period":period,
           "points":points,"language":language,"public_statistical":True,"monthly_series":True,"missing_periods":missing}
    answer={"title":title,"body":body,"draft":"","table":{"title":title,"columns":[choose("Month","Bulan","Bulan"),unit,choose("Source","Sumber","Sumber")],"rows":[[p["label"],fmt(p["value"]),c] for p in points]},"source_ids":[source["id"]],"open_questions":[],"follow_up_suggestions":[]}
    return answer,chart
