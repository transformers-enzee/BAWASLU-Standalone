"""DANIA Web + SmartRadar contribution checks, not another retrieval system."""
import re

TAG=re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
MONITORING={"SAVED_SOCIAL","SAVED_RADAR_SUMMARY"}

def groups(sources):
    eligible=[s for s in sources if s.get("id") and s.get("excerpt")
              and s.get("read_status") in ("READ","SAVED_SNAPSHOT") and not s.get("duplicate_of")]
    return ([s for s in eligible if str(s.get("type","")).startswith("PUBLIC_")],
            [s for s in eligible if s.get("type") in MONITORING])

def contribution(answer,sources):
    """Citations must appear in answer prose/draft, not just a source list."""
    public,radar=groups(sources)
    answer=answer if isinstance(answer,dict) else {}
    text=str(answer.get("body") or "")+"\n"+str(answer.get("draft") or "")
    cited=set()
    for paragraph in re.split(r"\n\s*\n",text):
        prose=TAG.sub("",paragraph).strip()
        if re.match(r"^\s*(?:#{1,6}\s*)?(?:sources?|references?|citations?|sumber|referensi|rujukan|sitasi)\s*[:\-]",prose,re.I):continue
        if len(re.findall(r"\w+",prose))<3 and not re.search(r"\d",prose):continue
        cited.update(TAG.findall(paragraph))
    return {"public_available":len(public),"monitoring_available":len(radar),
            "public_cited":sum(s["id"] in cited for s in public),
            "monitoring_cited":sum(s["id"] in cited for s in radar),
            "monitoring_posts":sum(s.get("type")=="SAVED_SOCIAL" for s in radar)}

def missing(answer,sources):
    counts=contribution(answer,sources)
    return [name for name in ("public","monitoring") if counts[name+"_available"] and not counts[name+"_cited"]]

def status(answer,sources,retrieved,warnings=(),*,attempted=True):
    counts=contribution(answer,sources)
    if not attempted:state="REUSED" if counts["monitoring_available"] else "NOT_RETRIEVED"
    elif not counts["monitoring_available"]:
        state="UNAVAILABLE_OR_PARTIAL" if any("unavailable" in str(w).lower() or "could not" in str(w).lower() or "partial" in str(w).lower() for w in warnings) else "NO_MATCHING_MONITORING"
    elif not counts["public_available"]:state="PUBLIC_UNAVAILABLE"
    elif not counts["monitoring_cited"] or not counts["public_cited"]:state="INCOMPLETE_SYNTHESIS"
    else:state="BOTH_CITED"
    summary=next((s.get("monitoring_stats") for s in retrieved if s.get("type")=="SAVED_RADAR_SUMMARY" and isinstance(s.get("monitoring_stats"),dict)),None)
    return {**counts,"status":state,"retrieval_attempted":attempted,
            "matched_groups":summary.get("matched_groups") if summary else None,
            "projects_checked":summary.get("projects") if summary else None,
            "watchlists_checked":summary.get("watchlists") if summary else None,
            "scan_partial":summary.get("partial") if summary else None}

def supported_monitoring_note(sources,language):
    """Only use server-computed counts from the actual authorized scan
    if model repair could not integrate the evidence. No invented topics.
    """
    _,radar=groups(sources)
    for source in radar:
        stats=source.get("monitoring_stats")
        if source.get("type")!="SAVED_RADAR_SUMMARY" or not isinstance(stats,dict):continue
        keys=("matched_groups","projects","watchlists","relevant_groups","flagged_groups")
        if not all(type(stats.get(k))==int and stats[k]>=0 for k in keys):continue
        n,p,w,r,f=(stats[k] for k in keys)
        if not n or r>n or f>n:continue
        text={
          "English":f"In the authorized SmartRadar scan, **{n:,} matching saved source groups** were identified across {p} project(s) and {w} watchlist(s) checked. {r:,} groups have a recorded relevant assessment and {f:,} carry preliminary flags. These are monitoring records, not unique incidents or confirmed violations. Public sources, when available, provide external context rather than confirmation of individual allegations.",
          "Indonesian":f"Dalam penelusuran SmartRadar yang diizinkan, **{n:,} kelompok sumber tersimpan yang cocok** ditemukan dari {p} proyek dan {w} daftar pantauan yang diperiksa. {r:,} kelompok memiliki penilaian relevan tercatat dan {f:,} memiliki penandaan awal. Angka ini merupakan catatan pemantauan, bukan jumlah kejadian unik atau pelanggaran yang terbukti. Sumber publik, jika tersedia, memberikan konteks dan bukan konfirmasi independen atas dugaan individual.",
          "Malay":f"Dalam carian SmartRadar yang dibenarkan, **{n:,} kumpulan sumber tersimpan yang sepadan** dikenal pasti daripada {p} projek dan {w} senarai pantau yang diperiksa. {r:,} kumpulan mempunyai penilaian relevan dan {f:,} mempunyai tanda awal. Ini ialah rekod pemantauan, bukan jumlah insiden unik atau pelanggaran disahkan. Sumber awam, jika tersedia, memberi konteks dan bukan pengesahan bebas terhadap dakwaan individu."
        }.get(language)
        if not text:continue
        if language=="Indonesian":
            text=re.sub(r"(?<=\d),(?=\d{3}\b)",".",text)
        if stats.get("partial"):
            text+=" "+{"English":"The scan was partial.","Indonesian":"Cakupan penelusuran belum lengkap.","Malay":"Liputan carian belum lengkap."}[language]
        return text+" [["+source["id"]+"]]",source["id"]
    return "",None

def gap_note(kind,language):
    return {
        "public":{"English":"Relevant public evidence was available but could not be integrated reliably into this answer.",
                  "Indonesian":"Bukti publik yang relevan tersedia, tetapi belum dapat diintegrasikan secara andal ke dalam jawaban ini.",
                  "Malay":"Bukti awam yang berkaitan tersedia, tetapi belum dapat digabungkan dengan andal dalam jawapan ini."},
        "monitoring":{"English":"Relevant authorized monitoring records were retrieved, but could not be integrated reliably into the answer.",
                     "Indonesian":"Catatan pemantauan yang relevan dan diizinkan telah diambil, tetapi belum dapat diintegrasikan secara andal ke dalam jawaban.",
                     "Malay":"Rekod pemantauan yang berkaitan dan dibenarkan telah diperoleh, tetapi belum dapat digabungkan dengan andal dalam jawapan."},
        "no_public":{"English":"No relevant readable public source was available for independent public context; the cited monitoring records do not establish verified public facts.",
                     "Indonesian":"Sumber publik relevan yang dapat dibaca belum tersedia untuk konteks independen; catatan pemantauan yang dikutip tidak membuktikan fakta publik terverifikasi.",
                     "Malay":"Sumber awam berkaitan yang boleh dibaca belum tersedia untuk konteks bebas; rekod pemantauan yang dipetik tidak membuktikan fakta awam disahkan."},
    }[kind].get(language,"")
