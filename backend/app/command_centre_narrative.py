"""Compact bilingual electoral briefing from the authorized saved snapshot.

No new model or network call. Counts are campaign/source pairs. Discussion
hints require the same distinctive original phrase in >=2 distinct normalized
texts; they are references, not event clusters, independent corroboration,
engagement measurements or verified allegations.
"""
import re
from collections import Counter

METHOD = "ELECTORAL_TWO_PARAGRAPH_BRIEFING_V1"
MAX_WORDS = 65
MIN_SUPPORT = 2
# Generic connector, electoral and media words cannot make a phrase specific.
GENERIC = set("""a an the and or to of in on for by with from at as is are was were
this that these those it its has have had be been not about more news report reports
election electoral elections voting vote voters money politics political campaign
commission official officials government public information discussion education law
indonesia indonesian indonesia's nasional nasionalnya republik national republic
dan atau yang di ke dari pada untuk dengan dalam tentang atas bagi oleh sebagai
ini itu ada adalah telah akan tidak bukan juga lebih jadi agar karena
pemilu pemilihan pilkada pilkades politik uang kampanye suara pemilih pengawasan
bawaslu kpu kpps tps asn tni polri dpt undang undang-undang pasal nomor tahun ri
berita kabar informasi publik masyarakat pemerintah proses sistem aturan
pencegahan pelanggaran kecurangan ancaman dugaan kasus terkait soal ujar
cek mengungkap bongkar pembahasan diskusi reformasi total resmi terbaru
video youtube facebook tiktok instagram podcast link subscribe channel
sumber laporan hari tanggal daerah wilayah provinsi kabupaten kota desa
berikut beberapa lengkap selengkapnya lebih lanjut konten unggahan postingan
materi konteks pemantauan intelijen analisis ringkasan contoh pembaca pengguna
source sources material context monitoring independent analysis briefing content
people issues issue discussion discussions about overview update updates
read more latest full information related important relevant supporting evidence
www http https com id org net watch""".split())
SUBJECTS = {
 "money_politics": ("money politics", "politik uang",
    "distinguishing prevention and public discussion from specific reported electoral inducements",
    "membedakan edukasi pencegahan dari laporan konkret mengenai dugaan politik uang"),
 "voting_counting": ("voting and counting", "pemungutan dan penghitungan suara",
    "checking the relevant voting stage and supporting records",
    "memastikan tahapan pemungutan dan penghitungan suara serta bukti pendukung"),
 "voter_data": ("voter registration and data accuracy", "pendaftaran dan akurasi data pemilih",
    "distinguishing routine registration guidance from reported data discrepancies",
    "membedakan panduan pendaftaran rutin dari laporan ketidaksesuaian data pemilih"),
 "official_neutrality": ("official neutrality", "netralitas aparatur",
    "clarifying reported conduct and the capacity in which parties acted",
    "mengklarifikasi tindakan yang dilaporkan dan kapasitas pihak terkait"),
 "campaign_rules": ("campaign rules", "aturan kampanye",
    "establishing the relevant electoral context and distinguishing rule explanations from reported conduct",
    "memastikan konteks kampanye serta membedakan penjelasan aturan dari laporan tindakan"),
 "election_information": ("election information", "informasi kepemiluan",
    "distinguishing routine announcements from genuine information needs",
    "membedakan pengumuman rutin dari kebutuhan informasi yang belum terjawab"),
 "electoral_oversight": ("electoral oversight", "pengawasan pemilu",
    "identifying concrete supervision questions and distinguishing historical material from current reports",
    "mengidentifikasi persoalan pengawasan konkret dan membedakan materi historis dari laporan terkini"),
}
TOPICS = {
 "Electoral Operations": ("electoral operations", "operasi kepemiluan"),
 "Public Information": ("public information", "informasi publik"),
 "Public Concern": ("public concerns", "perhatian publik"),
 "Voter Registration": ("voter registration", "pendaftaran pemilih"),
 "Campaign Rules": ("campaign rules", "aturan kampanye"),
}
WORD = re.compile(r"[^\W\d_][\w-]*", re.UNICODE)
NOISE = {"subscribe","channel","copyright","disclaimer","follow","share","comment",
         "klik","tonton","kunjungi","selengkapnya","playlist","instagram","youtube","facebook","tiktok"}


def candidate_phrases(text):
    """Conservative source-text references, not model-generated event names.

    Use bounded lead text, contiguous original words, and multiple non-generic
    capitalized anchors. Reject generic electoral phrases, URL/handle fragments
    and sentence-crossing snippets. Preserve exact original wording.
    """
    body = str(text or "")[:1200]
    words = list(WORD.finditer(body))[:MAX_WORDS]
    candidates = {}
    for i in range(len(words)):
        for n in (4, 5, 6, 7):
            run = words[i:i+n]
            if len(run) != n:
                continue
            # Only whitespace between words, no sentence boundaries or links.
            if any(not body[a.end():b.start()].isspace() for a,b in zip(run,run[1:])):
                continue
            if (run[0].start() and body[run[0].start()-1] in "@#./") or (
                    run[-1].end() < len(body) and body[run[-1].end()] in "@#/"):
                continue
            tokens = [w.group() for w in run]
            folded = [w.casefold() for w in tokens]
            if folded[0] in GENERIC or folded[-1] in GENERIC or any(w in ("http","https","www") or w in NOISE for w in folded):
                continue
            anchors = {w.casefold() for w in tokens if len(w) >= 3 and w[0].isupper() and w.casefold() not in GENERIC}
            meaningful = {w for w in folded if len(w) >= 3 and w not in GENERIC}
            # Require multiple distinctive name-like anchors; no claim that
            # capitalization constitutes verified named-entity recognition.
            if len(anchors) < 2 or len(meaningful) < 3:
                continue
            phrase = body[run[0].start():run[-1].end()]
            if len(phrase) > 96 or '"' in phrase or "“" in phrase or "”" in phrase:
                continue
            key = " ".join(folded)
            candidates.setdefault(key, (phrase, len(meaningful), n))
    return candidates


def remember_document(state, fingerprint, body, subjects, record, context, case_key):
    if not fingerprint or not subjects:
        return
    documents = state["discussion_documents"]
    old = documents.get(fingerprint)
    keys = {key for key, _, _ in subjects}
    # Preserve one text and authorized reference across campaign duplicates.
    if old is not None:
        old["subjects"].update(keys)
        if record.get("reviewed") and not old["reviewed"]:
            old.update(case_key=case_key, reviewed=True)
        return
    # Source-anchored saved annotation quotes can expose specific discussion
    # outside the lead passage. Do not use officer rationale as source text.
    quotes = [a["quote"] for a in context[:1] if isinstance(a.get("quote"), str)
              and a["quote"] in body]
    documents[fingerprint] = {"lead": body[:1200], "quote": quotes[0] if quotes else "",
        "subjects": keys, "case_key": case_key, "reviewed": bool(record.get("reviewed"))}


def prominent_references(documents, selected_keys):
    # First count phrases without a per-phrase set/dict for every one-off
    # candidate (bounded scan can contain 2,000 records). Then retain support
    # sets only for the strongest repeated candidates. This keeps memory bounded.
    eligible = [(fingerprint, doc) for fingerprint,doc in documents.items()
                if doc["subjects"].intersection(selected_keys)]
    def phrases(doc):
        found = candidate_phrases(doc["lead"])
        for key,value in candidate_phrases(doc["quote"]).items():
            found.setdefault(key,value)
        return found
    # A large selection needs more than two repeated texts; the threshold is
    # transparent and bounded (2% of the distinct eligible texts, 2–10).
    minimum = max(MIN_SUPPORT,min(10,(len(eligible)+49)//50))
    counts = Counter()
    for _,doc in eligible:
        counts.update(phrases(doc).keys())
    ranked = sorted((k for k,n in counts.items() if n>=minimum),
                    key=lambda k:(-counts[k],-sum(w not in GENERIC for w in k.split()),-len(k.split()),k))[:100]
    if not ranked:
        return []
    index = {}
    shortlisted = set(ranked)
    for fingerprint,doc in eligible:
        for key,(phrase,_,_) in phrases(doc).items():
            if key not in shortlisted:
                continue
            item = index.setdefault(key, {"phrase":phrase,"texts":set(),
                "case_key":doc["case_key"],"reviewed":doc["reviewed"]})
            item["texts"].add(fingerprint)
            if doc["reviewed"] and not item["reviewed"]:
                item.update(phrase=phrase,case_key=doc["case_key"],reviewed=True)
    selected = []
    used = set()
    for key in ranked:
        item = index[key]
        if used and len(item["texts"] - used) < minimum:
            # Do not surface another variant with no additional text support.
            continue
        selected.append({"phrase":item["phrase"],"distinct_texts":len(item["texts"]),
                         "case_key":item["case_key"]})
        used.update(item["texts"])
        if len(selected)==2:
            break
    return selected


def label(row, language):
    i = int(language=="id")
    if row["key"] in SUBJECTS:
        return SUBJECTS[row["key"]][i]
    if row["kind"]=="SAVED_TOPIC":
        return TOPICS.get(row["label"], (row["label"],row["label"]))[i]
    return str(row["label"]).replace("_"," ").lower()


def count(n, language):
    return format(n,",").replace(",",".") if language=="id" else format(n,",")


def build_narrative(state, observations):
    # Use actual volume across all eligible subjects, not the separate
    # verification-priority order. Prefer specific subjects to generic labels.
    specific = [o for o in observations if o["kind"]!="SAVED_TOPIC"]
    pool = specific or observations
    ranked = sorted(pool,key=lambda o:(-(o["direct_records"]+o["reviewed_records"]),-o["distinct_texts"],o["key"]))
    leading = ranked[:2]
    highlights = prominent_references(state["discussion_documents"], {o["key"] for o in leading})
    officer_subjects = sorted((o for o in observations if o["reviewed_records"]>0),
                              key=lambda o:(-o["reviewed_records"],o["key"]))
    facts = {"eligible_records":state["eligible_records"],"reviewed_records":state["reviewed_records"],
             "monitoring_records":state["eligible_records"]-state["reviewed_records"],
             "topics":[{"key":o["key"],"kind":o["kind"],
                        "labels":{lang:label(o,lang) for lang in ("en","id")},
                        "records":o["direct_records"]+o["reviewed_records"],
                        "reviewed":o["reviewed_records"],"distinct_texts":o["distinct_texts"]} for o in leading],
             "officer_topic":({"key":officer_subjects[0]["key"],
                               "labels":{lang:label(officer_subjects[0],lang) for lang in ("en","id")}}
                              if officer_subjects else None)}
    result = {"method":METHOD,"highlights":highlights,"paragraphs":{},"facts":facts}
    for language in ("en","id"):
        idn = language=="id"
        total = state["eligible_records"]
        if not total:
            result["paragraphs"][language] = []
            continue
        fmt = lambda n:count(n,language)
        if leading:
            one = leading[0]
            first = label(one,language)
            n=fmt(one["direct_records"]+one["reviewed_records"])
            if idn:
                p1=f"Dalam informasi kepemiluan yang dipantau pada cakupan ini, {first} menjadi {('topik paling menonjol' if specific else 'label pemantauan paling menonjol')} dengan {n} catatan terkait."
            else:
                p1=f"Within the monitored electoral material for this selection, {first} is the most represented {('subject' if specific else 'saved monitoring label')} with {n} related records."
            if len(leading)>1:
                other=leading[1]
                n2=fmt(other["direct_records"]+other["reviewed_records"])
                p1+= (f" Pembahasan lain yang menonjol adalah {label(other,language)} ({n2} catatan)." if idn else
                      f" {label(other,language).capitalize()} is another prominent subject ({n2} records).")
            if highlights:
                refs=[f'“{h["phrase"]}” ({fmt(h["distinct_texts"])} '+("teks berbeda)" if idn else "distinct texts)") for h in highlights]
                linked=(" dan " if idn else " and ").join(refs)
                p1+= (f" Rujukan spesifik yang berulang dalam sumber mencakup {linked}." if idn else
                      f" Recurring specific references in the sources include {linked}.")
            else:
                p1+= (" Belum ditemukan rujukan spesifik berulang yang cukup didukung untuk ditonjolkan." if idn else
                       " No sufficiently supported recurring specific reference was identified.")
            focus=SUBJECTS.get(one["key"], (None,None,"distinguishing routine discussion from specific reported conduct","membedakan diskusi rutin dari laporan tindakan konkret"))[3 if idn else 2]
        else:
            p1=(f"Terdapat {fmt(total)} catatan kepemiluan yang memenuhi syarat pada cakupan ini, tetapi belum ada topik spesifik yang cukup teridentifikasi untuk memberikan gambaran situasi yang substantif." if idn else
                f"There are {fmt(total)} eligible electoral records in this selection, but no sufficiently identified subject supports a substantive situation overview.")
            focus="memperjelas konteks dan bukti sumber" if idn else "clarifying source context and supporting evidence"
        review=state["reviewed_records"]
        if idn:
            p2=f"Bagi BAWASLU, informasi ini menunjukkan perlunya {focus}."
            if review:
                p2+=f" {fmt(review)} catatan telah ditinjau petugas"+(f", terutama terkait {label(officer_subjects[0],language)}" if officer_subjects else "")+f"; {fmt(total-review)} berasal dari pemantauan AI."
            else:
                p2+=" Seluruh catatan yang memenuhi syarat berasal dari pemantauan AI tanpa keputusan petugas."
            p2+=" Jumlah catatan menunjukkan volume informasi, bukan jumlah pelanggaran; laporan konkret tetap memerlukan verifikasi."
        else:
            p2=f"For BAWASLU, the material points to the need for {focus}."
            if review:
                p2+=f" {fmt(review)} records have officer reviews"+(f", predominantly concerning {label(officer_subjects[0],language)}" if officer_subjects else "")+f"; {fmt(total-review)} are from AI monitoring."
            else:
                p2+=" All eligible records come from AI monitoring without officer decisions."
            p2+=" Record counts reflect information volume, not the number of violations; specific reports still require verification."
        result["paragraphs"][language]=[p1,p2]
    return result
