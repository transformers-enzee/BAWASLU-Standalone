"""Agreed, exclusive BAWASLU reputation taxonomy. Keys are storage identifiers."""
VERSION = "bawaslu-reputation-v1"
REGISTRY = {
    "integrity": ("Neutrality & Integrity", "Netralitas dan Integritas", {
        "neutrality": ("Neutrality", "Netralitas"), "independence": ("Independence", "Independensi"),
        "ethics": ("Officer ethics", "Etika petugas"), "conflict_of_interest": ("Conflict of interest", "Konflik kepentingan"),
        "bias": ("Partisanship or bias", "Keberpihakan")}),
    "complaints": ("Complaint Handling", "Penanganan Pengaduan", {
        "reporting": ("Reporting procedures", "Prosedur pelaporan"), "handling": ("Complaint handling", "Penanganan pengaduan"),
        "followup": ("Complaint follow-up", "Tindak lanjut"), "timeliness": ("Timeliness", "Ketepatan waktu")}),
    "supervision": ("Supervision Performance", "Kinerja Pengawasan", {
        "effectiveness": ("Supervision effectiveness", "Efektivitas pengawasan"), "prevention": ("Violation prevention", "Pencegahan pelanggaran"),
        "activities": ("Execution of duties", "Pelaksanaan tugas"), "coordination": ("Supervision coordination", "Koordinasi pengawasan")}),
    "transparency": ("Transparency & Accountability", "Transparansi dan Akuntabilitas", {
        "decisions": ("Decision transparency", "Transparansi keputusan"), "processes": ("Process openness", "Keterbukaan proses"),
        "accountability": ("Institutional accountability", "Pertanggungjawaban"), "budget": ("Budget management", "Pengelolaan anggaran")}),
    "information": ("Public Information", "Informasi Publik", {
        "announcements": ("Official information", "Informasi resmi"), "clarity": ("Information clarity", "Kejelasan informasi"),
        "regulations": ("Regulations", "Regulasi"), "accuracy": ("Information accuracy", "Akurasi informasi")}),
    "access": ("Public Services & Accessibility", "Pelayanan dan Aksesibilitas Publik", {
        "quality": ("Service quality", "Kualitas pelayanan"), "accessibility": ("Service access", "Akses layanan"),
        "responsiveness": ("Responsiveness", "Responsivitas"), "channels": ("Communication channels", "Kanal komunikasi")}),
    "education": ("Public Education & Engagement", "Edukasi dan Partisipasi Masyarakat", {
        "voter_education": ("Voter education", "Edukasi pemilih"), "democratic_literacy": ("Democratic literacy", "Literasi demokrasi"),
        "outreach": ("Public outreach", "Sosialisasi"), "participation": ("Public participation", "Partisipasi masyarakat")}),
    "credibility": ("Institutional Credibility", "Kredibilitas Institusi", {
        "public_trust": ("Public trust", "Kepercayaan publik"), "professionalism": ("Professionalism", "Profesionalisme"),
        "reputation": ("Institutional reputation", "Reputasi lembaga"), "legitimacy": ("Legitimacy", "Legitimasi"),
        "public_perception": ("Public perception", "Persepsi publik")}),
}
TOPIC_KEYS = tuple(REGISTRY) + ("unclassified", "pending")
ALL_SUBTOPICS = sorted({sub for _, _, subs in REGISTRY.values() for sub in subs} | {"unspecified"})

def valid_topic(topic, subtopic):
    return (topic == "unclassified" and subtopic == "unspecified") or (
        topic in REGISTRY and (subtopic == "unspecified" or subtopic in REGISTRY[topic][2]))
