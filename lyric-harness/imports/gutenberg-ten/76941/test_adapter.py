"""Run with reconstructed source: python test_adapter.py /tmp/76941.txt.

With no argument the source is read from source.txt.gz beside this file.

No song text is typed here. Every verse line, tune line and apparatus label the
checks look for is read from the source by its 1-based line number (SRC_LINE),
so the file holds numbers, not writing."""
import gzip,json,re,sys,tempfile
from pathlib import Path
from adapter import parse
root=Path(__file__).parent
if len(sys.argv)>1:source_path=sys.argv[1]
else:
  _tmp=tempfile.NamedTemporaryFile('w',suffix='.txt',delete=False,encoding='utf-8')
  _tmp.write(gzip.decompress((root/'source.txt.gz').read_bytes()).decode('utf-8'));_tmp.close()
  source_path=_tmp.name
SOURCE_LINES=Path(source_path).read_text().splitlines()
def src(n):
  """The source's line n (1-based) as the adapter reads it: trimmed, italics marks removed."""
  return SOURCE_LINES[n-1].strip().replace('_','')
# Lines of the source this file cites (line number -> role).
SRC_LINE=dict(blast=10822,neighbour=10798,sadest=10803,chorus=17110,hark=11060,
  dorset=6483,captain=8330,both=13731,second=10437,by_h_s=9814,year=12627,prat=16105,air_landlady=17195,air_tars=18168)
items=parse(source_path)
assert items==json.loads((root/'candidates.json').read_text())
assert len(items)==199
assert len({x['id'] for x in items})==199
assert sum(x['disposition']=='eligible' for x in items)==191
for x in items:
 if x['disposition']=='eligible':
  assert not re.search(r'\[[^\]]*(?:missing|lost|fragment)[^\]]*\]',x['text'],re.I)
  assert not any(re.match(r'(?:To the [Tt]une|Tune[ ,—-]|Printed in )',l.strip()) for l in x['text'].splitlines())
# Do not discard legitimate verse merely because it begins with By.
assert src(SRC_LINE['blast']) in items[73]['text']
# The byline names the author, then the year after its last comma; neither is verse.
assert src(SRC_LINE['dorset']).rsplit(',',1)[0] not in items[24]['text']
assert 'To the Tune' not in items[6]['text']
print('76941: 199 contents verse units;191 eligible;8 whole-work exclusions;metadata stripped')
assert '# APPARATUS: '+src(SRC_LINE['captain']) in items[42]['text']
assert '# APPARATUS: '+src(SRC_LINE['both']) in items[119]['text']
# The source prints "CHORUS. <words>"; the adapter makes the label its own line.
assert '[CHORUS]\n'+re.sub(r'^CHORUS[.]\s*','',src(SRC_LINE['chorus'])) in items[176]['text']
assert '[CHORUS]' in items[77]['text']
for x in items:
 for line in x['text'].splitlines():
  assert not re.fullmatch(r'[. *·—–-]{3,}',line.strip())
  assert not re.match(r'(?i)^chorus[.:]?(?:\s|$)',line.strip())
  # A speaker label is a short all-capitals line ending in a full stop; none may stand as a verse row.
  assert not re.fullmatch(r"[0-9A-Z’' ]+[.]",line.strip()),line
for role,k in (('second',67),('by_h_s',60),('year',100),('prat',160),('air_landlady',178),('air_tars',193)):
  assert '# APPARATUS: '+src(SRC_LINE[role]) in items[k]['text'],role
for role in ('neighbour','sadest'):
  assert src(SRC_LINE[role]) in items[73]['text'],role
assert src(SRC_LINE['hark']) in items[77]['text']

# Verify actual staged text through the existing reader; no shared-reader changes.
import importlib.util,tempfile
sys.path.insert(0,str(root.parents[2]))
from quality.lyric_reader import normalized_rows
spec=importlib.util.spec_from_file_location('gutenberg_staging',root.parent/'integrate.py')
staging=importlib.util.module_from_spec(spec);spec.loader.exec_module(staging)
checked_rows=0
with tempfile.TemporaryDirectory(prefix='gutenberg-reader-') as td:
 for item in items:
  if item['disposition']!='eligible':continue
  expected=[line.strip() for line in item['text'].splitlines() if line.strip() and not line.startswith('#') and line.strip() not in {'[CHORUS]','[REFRAIN]'}]
  path=Path(td)/(item['id']+'.txt')
  path.write_text('--- TITLE: '+item['title']+'\n\n'+staging.marked_text(item)+'\n')
  actual=[row.text for row in normalized_rows(path) if row.kind=='lyric']
  assert actual==expected,(item['id'],[(a,b) for a,b in zip(expected,actual) if a!=b][:3])
  checked_rows+=len(actual)
print('Existing normalized_rows retains every intended verse row:',checked_rows)
