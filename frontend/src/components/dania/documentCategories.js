// Manual KD categories; retain labels for legacy records.
export const categories={
  "LEGAL": "Legal & Regulations",
  "POLICY": "Official Policies & Decisions",
  "SOP": "Standard Operating Procedures (SOP)",
  "GUIDANCE": "Guidelines & Technical Manuals",
  "REPORT": "Reports & Monitoring Records",
  "CASE_ENFORCEMENT": "Case Management & Enforcement",
  "ADMIN_FORMS": "Administrative Documents & Forms",
  "TRAINING": "Training & Educational Materials",
  "CORRESPONDENCE": "Official Correspondence & Circulars",
  "STRATEGY": "Strategic & Institutional Documents"
};
export const categoryLabel=code=>categories[code]||({REGULATION:categories.LEGAL,REPORT_TEMPLATE:categories.ADMIN_FORMS,OTHER:'Other (legacy)'}[code])||code||'Unspecified';
