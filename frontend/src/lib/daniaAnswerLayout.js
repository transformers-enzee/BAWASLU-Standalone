// Presentation only: never rewrite a verified claim or its evidence.
const wordCount = value => String(value || '').trim().split(/\s+/).filter(Boolean).length;
const documentClaim = f => f.group === 'DOCUMENTS' || (f.evidence || []).some(e => /^D\d+$/.test(e.id));

export function verifiedReadingGroups(paragraph, structured) {
  const rows = paragraph.claims;
  const count = rows.reduce((n, f) => n + wordCount(f.text), 0);
  // Leave normal paragraphs, lists, tables, and explicitly structured prose intact.
  if (count <= 150 || rows.length < 3 || rows.some(structured)) return [paragraph];
  const groups = [];
  let claims = [], words = 0;
  const documentLed = rows.some(documentClaim);
  for (const f of rows) {
    // Never create a detached WWW-only paragraph within a document-led topic.
    // Break only before a new independently attributed document claim, and
    // leave its following web support in that same group.
    if (claims.length && words >= 95 && (!documentLed || documentClaim(f))) {
      groups.push({...paragraph, heading: groups.length ? undefined : paragraph.heading, claims});
      claims = []; words = 0;
    }
    claims.push(f); words += wordCount(f.text);
  }
  if (claims.length) groups.push({...paragraph, heading: groups.length ? undefined : paragraph.heading, claims});
  return groups;
}

export function claimReadingText(visible, structured) {
  // If a verified topic has only one document anchor and lots of supporting
  // claims, use a hard line break within the same paragraph rather than
  // splitting off a public-only paragraph or inventing document citations.
  const long = visible.reduce((n,x) => n + wordCount(x.prose), 0) > 150;
  let words = 0;
  return visible.map((x,i) => {
    const n = wordCount(x.prose);
    let separator = i ? ' ' : '';
    if (i && (structured(x.f) || structured(visible[i-1].f))) {
      separator = '\n\n'; words = 0;
    } else if (i && long && words >= 95
      && /[.!?](?:\*\*)?$/.test(visible[i-1].prose)
      && !visible.some(y => structured(y.f))) {
      separator = '  \n'; words = 0;
    }
    words += n;
    return separator + x.prose;
  }).join('');
}
