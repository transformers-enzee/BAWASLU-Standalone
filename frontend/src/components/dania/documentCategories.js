// Canonical DANIA taxonomy; legacy values are retained without reclassifying approved records.
const taxonomy = {
  "LEGAL": [
    "Legal & Regulations",
    "Peraturan dan Perundang-undangan"
  ],
  "SOP": [
    "SOP & Guidelines",
    "Standard Operating Procedures dan Panduan"
  ],
  "ELECTION_PROCEDURES": [
    "Election Procedures",
    "Prosedur Kepemiluan"
  ],
  "ENFORCEMENT": [
    "Enforcement & Violations",
    "Penanganan Pelanggaran"
  ],
  "DISPUTE_RESOLUTION": [
    "Dispute Resolution",
    "Penyelesaian Sengketa"
  ],
  "INTERNAL_POLICIES": [
    "Internal Policies",
    "Kebijakan Internal"
  ],
  "TECHNICAL_OPERATIONAL": [
    "Technical & Operational",
    "Teknis dan Operasional"
  ],
  "REPORTS_DOCUMENTATION": [
    "Reports & Documentation",
    "Laporan dan Dokumentasi"
  ],
  "PREVENTION_PARTICIPATORY": [
    "Prevention & Participatory Oversight",
    "Pencegahan dan Pengawasan Partisipatif"
  ],
  "PUBLIC_RELATIONS": [
    "Public Relations & Public Information",
    "Kehumasan dan Informasi Publik"
  ],
  "INSTITUTIONAL_COOPERATION": [
    "Institutional Cooperation",
    "Kerja Sama Kelembagaan"
  ],
  "HR_TRAINING": [
    "Human Resources & Training",
    "Sumber Daya Manusia dan Pelatihan"
  ],
  "ELECTORAL_DATA_RESEARCH": [
    "Electoral Data & Research",
    "Data dan Penelitian Kepemiluan"
  ],
  "ARCHIVES_RECORDS": [
    "Archives & Records Management",
    "Pengelolaan Arsip dan Rekod"
  ]
};
export const categories=Object.fromEntries(Object.entries(taxonomy).map(([code,[label]])=>[code,label]));
export const legacyCategories={
  "POLICY": "Official Policies & Decisions",
  "GUIDANCE": "Guidelines & Technical Manuals",
  "REPORT": "Reports & Monitoring Records",
  "CASE_ENFORCEMENT": "Case Management & Enforcement",
  "ADMIN_FORMS": "Administrative Documents & Forms",
  "TRAINING": "Training & Educational Materials",
  "CORRESPONDENCE": "Official Correspondence & Circulars",
  "STRATEGY": "Strategic & Institutional Documents",
  "REGULATION": "Legal & Regulations",
  "REPORT_TEMPLATE": "Administrative Documents & Forms"
};
export const categoryLabel=code=>categories[code]||legacyCategories[code]||(code==='OTHER'?'Other document':code)||'Unspecified';
export const categoryTranslation=code=>taxonomy[code]?.[1]||'';
export const bilingualCategory=code=>[categoryLabel(code),categoryTranslation(code)].filter(Boolean).join(' — ');
export const categoryOptions=Object.entries(categories);
export const existingCategory=code=>!!(categories[code]||legacyCategories[code]);
