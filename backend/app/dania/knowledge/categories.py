"""DANIA-only bilingual category and backward-compatible persisted labels."""
import json

CATEGORY_LABELS = {'LEGAL': ('Legal & Regulations', 'Peraturan dan Perundang-undangan'), 'SOP': ('SOP & Guidelines', 'Standard Operating Procedures dan Panduan'), 'ELECTION_PROCEDURES': ('Election Procedures', 'Prosedur Kepemiluan'), 'ENFORCEMENT': ('Enforcement & Violations', 'Penanganan Pelanggaran'), 'DISPUTE_RESOLUTION': ('Dispute Resolution', 'Penyelesaian Sengketa'), 'INTERNAL_POLICIES': ('Internal Policies', 'Kebijakan Internal'), 'TECHNICAL_OPERATIONAL': ('Technical & Operational', 'Teknis dan Operasional'), 'REPORTS_DOCUMENTATION': ('Reports & Documentation', 'Laporan dan Dokumentasi'), 'PREVENTION_PARTICIPATORY': ('Prevention & Participatory Oversight', 'Pencegahan dan Pengawasan Partisipatif'), 'PUBLIC_RELATIONS': ('Public Relations & Public Information', 'Kehumasan dan Informasi Publik'), 'INSTITUTIONAL_COOPERATION': ('Institutional Cooperation', 'Kerja Sama Kelembagaan'), 'HR_TRAINING': ('Human Resources & Training', 'Sumber Daya Manusia dan Pelatihan'), 'ELECTORAL_DATA_RESEARCH': ('Electoral Data & Research', 'Data dan Penelitian Kepemiluan'), 'ARCHIVES_RECORDS': ('Archives & Records Management', 'Pengelolaan Arsip dan Rekod')}
LEGACY_LABELS = {'POLICY': 'Official Policies & Decisions', 'GUIDANCE': 'Guidelines & Technical Manuals', 'REPORT': 'Reports & Monitoring Records', 'CASE_ENFORCEMENT': 'Case Management & Enforcement', 'ADMIN_FORMS': 'Administrative Documents & Forms', 'TRAINING': 'Training & Educational Materials', 'CORRESPONDENCE': 'Official Correspondence & Circulars', 'STRATEGY': 'Strategic & Institutional Documents', 'REGULATION': 'Legal & Regulations', 'REPORT_TEMPLATE': 'Administrative Documents & Forms'}
CATEGORIES = tuple(CATEGORY_LABELS)
LEGACY_CATEGORIES = tuple(LEGACY_LABELS)
STORED_CATEGORIES = (*CATEGORIES, *LEGACY_CATEGORIES, "OTHER")

def search_terms():
    return json.dumps({**LEGACY_LABELS, **{code:" ".join(names) for code,names in CATEGORY_LABELS.items()}, "OTHER":"Other document"})
