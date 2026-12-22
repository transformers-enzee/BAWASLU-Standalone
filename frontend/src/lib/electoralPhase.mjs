// Shared display context for the Command Centre and Electoral Intelligence.
// No official calendar is connected yet. The illustrative phase is not a
// confirmed current phase; do not infer dates or a countdown.
export const ELECTORAL_PHASES=[
 ['Non-Election Period','Masa Non-Pemilu'],
 ['Preparation','Persiapan'],
 ['Campaign Period','Masa Kampanye'],
 ['Quiet Period','Masa Tenang'],
 ['Voting & Counting','Pemungutan dan Penghitungan'],
 ['Post-Election','Pasca-Pemilu']
];
export const ELECTORAL_CYCLE_CONTEXT={
 status:'UNCONFIGURED',
 current:null,
 illustrativePhase:ELECTORAL_PHASES[0],
 next:null,
 unavailable:['Schedule not configured','Jadwal belum dikonfigurasi'],
 nextUnavailable:['Schedule not yet announced','Jadwal belum diumumkan']
};
