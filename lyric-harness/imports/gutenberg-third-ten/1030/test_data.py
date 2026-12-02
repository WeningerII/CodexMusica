import unittest,json,hashlib,gzip,re
from pathlib import Path
from bs4 import BeautifulSoup
from adapter import extract
HERE=Path(__file__).resolve().parent
ORNAMENT=re.compile(r'(?:[·*]\s*){3,}')
def source_works():
    """Reads source.html.gz directly: per h3 heading, its poetry paragraphs (lists of printed lines),
    its footnote-marker texts and its blockquotes. No text is typed in this file: every expected line
    below is cited from the source by position or role."""
    soup=BeautifulSoup(gzip.decompress((HERE/'source.html.gz').read_bytes()),'html.parser')
    works=[]
    for h in soup.select('h3'):
        for junk in h.select('.pagenum,.pageno'):junk.decompose()
        w={'title':re.sub(r'\s+',' ',h.get_text()).strip(),'paras':[],'markers':[],'quotes':[]}
        for n in h.find_next_siblings():
            if n.name in ('h2','h3'):break
            if n.name=='p' and 'poetry' in n.get('class',[]):
                w['markers']+=[a.get_text() for a in n.select('a.citation')]
                for junk in n.select('.pagenum,a[href^="#footnote"]'):junk.decompose()
                for br in n.find_all('br'):br.replace_with('\x00')
                w['paras'].append([re.sub(r'\s+',' ',l).strip() for l in n.get_text().split('\x00') if l.strip()])
            elif n.name=='blockquote':
                w['quotes'].append([re.sub(r'\s+',' ',l).strip() for l in n.get_text('\x00').split('\x00') if l.strip()])
        if w['paras']:works.append(w)
    return works
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=extract()
        cls.works=source_works()
        assert len(cls.works)==len(cls.rows)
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
    def test_source_lines_and_editorial_quotes(self):
        first=self.rows[0];src=self.works[0]
        self.assertEqual(first['title'],src['title'])
        self.assertEqual(first['text'].splitlines()[0],src['paras'][0][0])
        # the blockquote under the editorial note is not a sung line
        self.assertTrue(src['quotes'])
        for quote in src['quotes']:
            self.assertNotIn(quote[0].strip('“”'),first['text'])
        # the footnote marker is not a sung line
        self.assertTrue(src['markers'])
        for marker in src['markers']:
            self.assertNotIn(marker,first['text'])
        # a stanza the source prints inside square brackets is kept, brackets removed
        opened=[p for p in src['paras'] if p[0].startswith('[')]
        self.assertEqual(len(opened),1)
        stanza=opened[0]
        self.assertTrue(stanza[-1].endswith(']'))
        inside=[stanza[0][1:]]+stanza[1:-1]+[stanza[-1][:-1]]
        self.assertIn('\n'+inside[0]+'\n',first['text'])
        self.assertIn('\n'.join(inside),first['text'])
        self.assertNotIn(stanza[0],first['text'])
        self.assertNotIn(stanza[-1],first['text'])
        # the source's last sung line of the song is kept
        self.assertIn(src['paras'][0][-1],first['text'])
    def test_separator_ornament_is_apparatus(self):
        brewer=next(r for r in self.rows if r['source_ordinal']==48)
        src=self.works[47]
        self.assertEqual(brewer['title'],src['title'])
        quoted,own=src['paras'][0],src['paras'][2]
        self.assertTrue(brewer['text'].startswith(own[0]))
        self.assertNotIn(quoted[0],brewer['text'])
        self.assertEqual(brewer['verse_line_count'],44)
        self.assertTrue(any(quoted[0] in x for x in brewer['editorial_notes_excluded']))
        ornaments=[l for p in src['paras'] for l in p if ORNAMENT.fullmatch(l)]
        self.assertTrue(ornaments)
        for o in ornaments:self.assertNotIn('\n'+o+'\n',brewer['text'])
    def test_intact_long_narrative_exclusion(self):
        excluded=[r for r in self.rows if r['disposition']=='excluded']
        self.assertEqual(len(excluded),1)
        longest=max(self.works,key=lambda w:sum(len(p) for p in w['paras']))
        self.assertEqual(excluded[0]['title'],longest['title'])
        self.assertGreater(excluded[0]['verse_line_count'],500)

if __name__=='__main__':unittest.main()
