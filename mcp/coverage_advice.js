// WHAT TO DO ABOUT AN UNCERTIFIED STOP, READ OFF WHAT WAS ACTUALLY REFUSED
// (issue #676, 2026-11-12).
//
// A revise that stops at exit 2 with no line open has an incomplete coverage
// record and nothing left to rewrite. The note it printed gave one next step
// whatever the cause: "Resolve the unread words with `pronunciations`". That
// is right when a word could not be read. It is wrong when the refused
// obligation is a DECLARATION -- a title with no hook to be asked of, a hook
// in sections that declare no function -- because no pronunciation and no
// rewrite of a line changes a declaration. In the twenty audited love-song
// trials seven runs stopped on exactly that, with no unread word in the
// draft, were told to fix pronunciations, and left by re-planning instead.
//
// So the next step is derived from the refused rows themselves:
//   * a row that names a line or a word could not be judged because of the
//     words there -- the pronunciation advice applies, unchanged;
//   * a row that carries a `code` and names no line is a declaration the
//     draft's words cannot move -- it is named, with the grader's own message
//     for it, and the caller is told what can and cannot clear it;
//   * anything else is pointed at by id.
// Pure: no imports, so the tool surface and the session view can both use it
// without a cycle.

// The lines a refused obligation id names, in the grader's own spelling:
// `rhyme:I:J:K` and `return:I:J` name lines I and J, `prominence:LN` and
// `meter:CODE:LN` and `function:CODE:TN:LN` name line N. The same reading as the harness's
// quality/pronunciation.py refused_lines; any other id names no line.
export function obligationLines(id) {
  const p = String(id).split(':');
  if (['rhyme', 'return'].includes(p[0]) && /^\d+$/.test(p[1] ?? '') && /^\d+$/.test(p[2] ?? ''))
    return [Number(p[1]), Number(p[2])];
  if (['prominence', 'meter', 'function'].includes(p[0]) && /^L\d+$/.test(p.at(-1)))
    return [Number(p.at(-1).slice(1))];
  return null;
}

// Catalog addresses describe the form tree. Only the check can say which
// draft lines it measured, or whether a word caused the refusal.
export function catalogDiagnostic(row) {
  const where = (row.lines || []).map((n) => `L${n}`);
  if (row.section) where.push(`section ${row.section} (${row.role})`);
  const parts = [row.id, ...where, row.reason];
  if (row.declaration)
    parts.push(
      `supply \`${row.declaration}\` using the current section, role and draft_sha256 from coverage.catalog_form.checks`
    );
  if (row.reading_issues?.length) {
    for (const { line, token, word, reason, counts } of row.reading_issues)
      parts.push(
        `L${line} token ${token} “${word}” — ${reason}` +
          (counts ? ` (${counts.join(' or ')})` : '')
      );
    parts.push('change the named words or declare their readings with \`pronunciations\`');
  }
  return parts.join(' — ');
}

// EACH CODED ROW'S OWN FINDING (bug hunt 2026-11-20, finding 30). A coverage
// row carries a code and no message; the finding with that code says what it
// means. Two rows can share a code (two undeclared-section questions, one for
// the chorus and one for the bridge), and reading "the first finding with
// this code" named both by the chorus's sentence, so the second question was
// never mentioned. The grader writes one finding per refusal, in order, and
// says on each numbered row which finding of its code is the row's own
// (quality/revise.py: `finding_index`). It has to say, because the numbered
// rows of a code can be fewer than its findings: a refusal whose failed words
// all sit on draft lines writes `:L<n>` rows and no numbered one (R2's review,
// 2026-11-23). A record written before the grader said so is read as it was:
// the k-th numbered row of a code is the k-th finding of that code. A row with
// no number, and a row past the last finding, keeps the reading it had: the
// first, or the last.
// -> fn(row) -> that row's finding, or undefined.
export function findingForRow(verdict) {
  const findings = Array.isArray(verdict?.findings) ? verdict.findings : [];
  const rows = Array.isArray(verdict?.coverage?.obligations) ? verdict.coverage.obligations : [];
  const byCode = new Map();
  for (const f of findings) {
    if (!f || typeof f.code !== 'string') continue;
    if (!byCode.has(f.code)) byCode.set(f.code, []);
    byCode.get(f.code).push(f);
  }
  const numbered = new Map();
  for (const o of rows) {
    const index = typeof o?.id === 'string' && o.code ? o.id.match(/:(\d+)$/)?.[1] : undefined;
    if (index === undefined) continue;
    if (!numbered.has(o.code)) numbered.set(o.code, []);
    numbered.get(o.code).push([Number(index), o.id]);
  }
  const rank = new Map();
  for (const list of numbered.values()) {
    const ids = [...new Set(list.sort((a, b) => a[0] - b[0]).map(([, id]) => id))];
    ids.forEach((id, k) => rank.set(id, k));
  }
  return (o) => {
    const own = byCode.get(o?.code) || [];
    const said = o?.finding_index;
    const at = Number.isInteger(said) && said >= 0 ? said : (rank.get(o?.id) ?? 0);
    return own[at] ?? own.at(-1);
  };
}

// The pronunciation step, word for word as the note has always printed it.
export const READING_ADVICE =
  'Resolve the unread words with `pronunciations` (lyric_grade lists the options)';
const AGAIN = 'grade again, and start a new run with `new_run: true`';

// -> { reading, declarations, other }: the refused rows of a verdict's
// coverage, by what could clear them. `declarations` and `other` are lists of
// display names, each once; `reading` is whether any row is about words.
export function refusedByRemedy(verdict) {
  const coverage = verdict?.coverage || {};
  const rows = Array.isArray(coverage.obligations)
    ? coverage.obligations.filter((o) => o && o.status === 'refused' && typeof o.id === 'string')
    : [];
  const listed = Array.isArray(coverage.refused_obligations)
    ? coverage.refused_obligations.filter((id) => typeof id === 'string')
    : [];
  // A verdict may carry the id list without the rows (a short or older
  // record); read those ids as bare rows so nothing refused is dropped.
  const seen = new Set(rows.map((o) => o.id));
  for (const id of listed) if (!seen.has(id)) rows.push({ id, layer: id.split(':')[0] });
  const aboutWords = (o) =>
    Boolean(obligationLines(o.id)) ||
    (typeof o.word === 'string' && o.word !== '') ||
    Number.isInteger(o.line) ||
    (Array.isArray(o.failed_words) && o.failed_words.length > 0);
  let reading = false;
  const declarations = [];
  const other = [];
  // `layer:draft` is the layer's aggregate: it is refused BECAUSE a row under
  // it is, so it is named only when nothing under it says why.
  const detailed = new Set(
    rows.filter((o) => !/:draft$/.test(o.id)).map((o) => String(o.id).split(':')[0])
  );
  const findingOf = findingForRow(verdict);
  for (const o of rows) {
    if (/:draft$/.test(o.id) && detailed.has(String(o.id).split(':')[0])) continue;
    if (o.layer === 'catalog_form' && o.reason) {
      other.push(catalogDiagnostic(o));
      continue;
    }
    if (aboutWords(o)) {
      reading = true;
      continue;
    }
    if (typeof o.code === 'string' && o.code) {
      const said = findingOf(o)?.message;
      const name =
        `${o.layer || String(o.id).split(':')[0]}: ${o.code}` + (said ? ` — ${said}` : '');
      if (!declarations.includes(name)) declarations.push(name);
      continue;
    }
    if (!other.includes(o.id)) other.push(o.id);
  }
  return { reading, declarations, other };
}

// WHICH WORDS, WHEN THE RECORD SAYS (2026-11-15, a 100-line song on a drawn
// plan). Two unjudged rows read the same to a caller and need opposite
// remedies. A word the dictionary lacks needs a reading. A word that lacks
// the place its group's type reads (a final unstressed syllable, in a word
// that ends stressed) has readings and none of them has the place: choosing
// among them cannot help, and the short verdict listed that line's
// two-reading words beside it as if it could. The remedy is another word, or
// a declared reading that has the place. The grader sends that member as data
// (a finding whose `subject` is `unanchored_member` and then line, word and
// place for each member), and this reads it.
// -> { unanchored: [{line, word, how}], unread: [{line, word}], readings }:
// `readings` is whether a word-bound row is explained by neither list.
export function unjudgedWords(verdict) {
  const findings = Array.isArray(verdict?.findings) ? verdict.findings : [];
  const listed = Array.isArray(verdict?.coverage?.refused_obligations)
    ? verdict.coverage.refused_obligations.filter((id) => typeof id === 'string')
    : [];
  const rows = listed.map((id) => obligationLines(id)).filter(Boolean);
  const refusedLines = new Set(rows.flat());
  const unanchored = [];
  const seen = new Set();
  for (const f of findings) {
    const s = f?.subject;
    if (!Array.isArray(s) || s[0] !== 'unanchored_member') continue;
    for (let i = 1; i + 2 < s.length; i += 3) {
      const [line, word, how] = [s[i], s[i + 1], s[i + 2]];
      if (!Number.isInteger(line) || typeof word !== 'string' || typeof how !== 'string') continue;
      const key = `${line}\u0000${word}\u0000${how}`;
      if (seen.has(key) || !refusedLines.has(line)) continue;
      seen.add(key);
      unanchored.push({ line, word, how });
    }
  }
  const unread = [];
  const items = Array.isArray(verdict?.pronunciation_options?.items)
    ? verdict.pronunciation_options.items
    : [];
  for (const o of items) {
    if (!Array.isArray(o?.dictionary_readings) || o.dictionary_readings.length !== 0) continue;
    for (const line of o.matching_lines || []) {
      const key = `${line}\u0000${o.word}`;
      if (seen.has(key) || !refusedLines.has(line)) continue;
      seen.add(key);
      unread.push({ line, word: o.word });
    }
  }
  const named = new Set([...unanchored, ...unread].map((m) => m.line));
  const readings = rows.some((lines) => !lines.some((n) => named.has(n)));
  return { unanchored, unread, readings };
}

// -> the sentences that name those words, one per word, in line order.
export function unjudgedWordLines(verdict) {
  const { unanchored, unread } = unjudgedWords(verdict);
  return [
    ...unanchored.map((m) => [
      m.line,
      `L${m.line}: change '${m.word}', or declare a reading for it with \`pronunciations\`. ` +
        `Its group's type reads the word ${m.how}, and no dictionary reading of '${m.word}' ` +
        'has such a place.',
    ]),
    ...unread.map((u) => [u.line, `L${u.line}: '${u.word}' has no dictionary reading.`]),
  ]
    .sort((a, b) => a[0] - b[0])
    .map(([, text]) => text);
}

// -> the sentence that names the refused DECLARATIONS and says what can and
// cannot clear them, or '' when none is refused. `also` words it for a note
// that has already said something else is open.
export function declarationAdvice(verdict, { also = false } = {}) {
  const { reading, declarations } = refusedByRemedy(verdict);
  if (!declarations.length) return '';
  const one = declarations.length === 1;
  const lead = also
    ? `ALSO NOT JUDGED, and no rewrite will change it — ${one ? 'a DECLARATION' : 'DECLARATIONS'}, not ${one ? 'a word' : 'words'}`
    : `${reading ? 'Part of what' : 'What'} was not judged is ${one ? 'a DECLARATION' : 'DECLARATIONS'}, not ${one ? 'a word' : 'words'}`;
  return (
    `${lead}: ${declarations.join('; ')}. No rewrite of a line and no \`pronunciations\` entry can clear ${one ? 'it' : 'them'}; ` +
    `only changing what was declared can (the blueprint or plan declaration ${one ? 'that finding names' : 'those findings name'}).`
  );
}

// -> the sentence(s) that follow "NOT CERTIFIED: … (see `coverage`)."
// For a stop whose only refused rows are about words this is the note as it
// has always read.
export function uncertifiedAdvice(verdict) {
  const { reading, declarations, other } = refusedByRemedy(verdict);
  if (!declarations.length && !other.length)
    return reading
      ? `${READING_ADVICE}, ${AGAIN}.`
      : // Nothing refused is on the record to read a cause from: say so, and
        // do not guess that a word was the cause.
        `Read \`coverage\` for what was not judged; after any change, ${AGAIN}.`;
  const parts = [];
  if (declarations.length) parts.push(declarationAdvice(verdict));
  if (other.length)
    parts.push(`Read \`coverage\` for the refused obligation(s) ${other.join(', ')}.`);
  if (reading) parts.push(`${READING_ADVICE}.`);
  parts.push(`After any change, ${AGAIN}.`);
  return parts.join(' ');
}
