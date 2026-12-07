"""Offline replay of the PG21723 import.

No song text is typed here. Every title, line, credit and footnote the checks
compare against is read from the source (source.html.gz, beside this file) by
the row's own anchor, so the importer is checked against its source rather than
against a copy of it. Only numbers, row ids/ordinals and the importer's own
apparatus labels are written in this file.
"""
import unittest,json,hashlib,gzip,re
from pathlib import Path
from bs4 import BeautifulSoup
from adapter import extract,clean
HERE=Path(__file__).resolve().parent
SEPARATOR=re.compile(r'(?:[·*]\s*){3,}')
APPARATUS='# APPARATUS: printed separator '
NOTE_MARK='Excluded prefatory'
FOOTNOTE_NOTE=re.compile(r'Source footnote (\d+): (.*)',re.S)
def norm(s):return re.sub(r'\s+',' ',s.replace('’',"'")).strip()
def sung(text):return [l for l in text.splitlines() if l.strip() and not l.startswith(('#','['))]

class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=extract()
        soup=BeautifulSoup(gzip.decompress((HERE/'source.html.gz').read_bytes()),'html.parser')
        # one unit per heading that is followed by a poem before the next heading, in source order
        cls.units=[]
        for h in soup.select('h3,h4'):
            stanzas=[];raw='';notes=[]
            for n in h.find_next_siblings():
                if n.name in ('h2','h3','h4'):break
                if n.name=='div' and 'poem' in n.get('class',[]):
                    raw+=n.get_text()
                    for st in n.select('.stanza'):
                        spans=[clean(sp) for sp in st.find_all('span',recursive=False) if any(re.fullmatch(r'i\d+',c) for c in sp.get('class',[]))]
                        spans=[x for x in spans if x]
                        if spans:stanzas.append(spans)
                elif n.name=='div' and 'footnote' in n.get('class',[]):notes.append(clean(n))
            if stanzas:cls.units.append((clean(h),stanzas,raw,notes))
    def unit(self,row):
        """-> (heading text, stanzas as lists of cleaned span text, raw poem text, footnote texts) read from the source for this row's ordinal."""
        return self.units[row['source_ordinal']-1]
    def split_credit(self,row):
        """-> (source lines from the first sung line to the last, printed credit), the credit being what follows the row's own last sung line in the source."""
        flat=[x for st in self.unit(row)[1] for x in st]
        mine=sung(row['text'])
        start=flat.index(mine[0]);seen=0
        for i in range(start,len(flat)):
            if SEPARATOR.fullmatch(flat[i]):continue
            seen+=1
            if seen==len(mine):break
        tail=flat[i][len(mine[-1]):]
        return flat[start:i]+[mine[-1]],' '.join([tail]+flat[i+1:]).strip()
    def test_exact_offline_replay(self):
        self.assertEqual(self.rows,json.loads((HERE/'candidates.json').read_text()))
    def test_content_hashes_and_population(self):
        meta=json.loads((HERE/'collection.json').read_text())
        self.assertEqual(len(self.rows),meta['counts']['candidate_units'])
        self.assertEqual(len({r['id'] for r in self.rows}),len(self.rows))
        for r in self.rows:
            self.assertEqual(hashlib.sha256(r['text'].encode()).hexdigest(),r['text_sha256'])
            self.assertTrue(r['source_locator'].startswith(meta['source_url']+'#'))
            self.assertNotIn('�',r['text'])
    def test_titles_and_order_come_from_the_source(self):
        self.assertEqual(len(self.units),len(self.rows))
        self.assertEqual([r['source_ordinal'] for r in self.rows],list(range(1,len(self.rows)+1)))
        for r in self.rows:self.assertEqual(r['title'],self.unit(r)[0],r['id'])
    def test_source_credits_and_complete_poem(self):
        uncredited=[]
        for r in self.rows:
            lines,credit=self.split_credit(r)
            if credit:self.assertNotIn(credit,r['text'],r['id'])
            else:uncredited.append(r['id'])
            # the text is the source's lines, in order, from the first stanza (or the first kept one) to the credit
            self.assertEqual(sung(r['text']),[l for l in lines if not SEPARATOR.fullmatch(l)],r['id'])
            if not any(n.startswith(NOTE_MARK) for n in r['editorial_notes_excluded']):
                self.assertEqual(lines[0],self.unit(r)[1][0][0],r['id'])
        # the two unheaded section epigraphs and the one poem whose prefatory fragment replaces the printed credit
        self.assertEqual(len(uncredited),3,uncredited)
        # the first poem and the one credited to a named collector print the author's name inside the credit
        for ordinal in (1,75):
            r=next(x for x in self.rows if x['source_ordinal']==ordinal)
            self.assertIn(r['author'].split(' (')[0],self.split_credit(r)[1])
        # a footnote anchor in the source ("[n]") never reaches the text, and the check is live
        marked=[r for r in self.rows if re.search(r'\[\d+\]',self.unit(r)[2])]
        self.assertTrue(marked)
        for r in marked:
            for m in set(re.findall(r'\[\d+\]',self.unit(r)[2])):self.assertNotIn(m,r['text'],r['id'])
    def test_printed_ornaments_are_apparatus(self):
        withsep=[r for r in self.rows if any(SEPARATOR.fullmatch(x) for st in self.unit(r)[1] for x in st)]
        self.assertTrue(withsep)
        for r in self.rows:
            kept=[l for l in r['text'].splitlines() if l.startswith(APPARATUS)]
            for l in kept:self.assertTrue(any(l==APPARATUS+x for st in self.unit(r)[1] for x in st),r['id'])
            # no separator survives as a bare line
            self.assertFalse([l for l in r['text'].splitlines() if SEPARATOR.fullmatch(l)],r['id'])
        self.assertTrue(any(l.startswith(APPARATUS) for r in withsep for l in r['text'].splitlines()))
    def test_prefatory_fragment_and_footnote(self):
        pre=[r for r in self.rows if any(n.startswith(NOTE_MARK) for n in r['editorial_notes_excluded'])]
        self.assertEqual(len(pre),1)
        r=pre[0];_,stanzas,_,foot=self.unit(r)
        first=sung(r['text'])[0]
        k=next(i for i,st in enumerate(stanzas) if st[0]==first)
        self.assertGreater(k,0)
        note=next(n for n in r['editorial_notes_excluded'] if n.startswith(NOTE_MARK))
        dropped=[x for st in stanzas[:k] for x in st]
        for x in dropped:
            self.assertIn(x,note)
            self.assertNotIn(x,sung(r['text']))
        # the verse is every source line from the first kept stanza on, less separators and the credit
        kept=[x for st in stanzas[k:] for x in st]
        lines,_=self.split_credit(r)
        expect=[x for x in lines if x in kept and not SEPARATOR.fullmatch(x)]
        self.assertEqual(r['verse_line_count'],len(expect))
        self.assertEqual(sung(r['text']),expect)
        m=[FOOTNOTE_NOTE.fullmatch(n) for n in r['editorial_notes_excluded']]
        m=[x for x in m if x]
        self.assertEqual(len(m),1)
        self.assertEqual(norm(foot[0]),norm(m[0].group(1)+' '+m[0].group(2)))
    def test_named_exclusions(self):
        self.assertEqual(sum(r['disposition']=='excluded' for r in self.rows),7)
        frag=[r for r in self.rows if r['reason'].startswith('incomplete_source')]
        self.assertEqual(len(frag),1)
        # the reason says the title itself names the unit a fragment
        self.assertRegex(self.unit(frag[0])[0],r'(?i)fragment')
        self.assertEqual(frag[0]['disposition'],'excluded')

if __name__=='__main__':unittest.main()
