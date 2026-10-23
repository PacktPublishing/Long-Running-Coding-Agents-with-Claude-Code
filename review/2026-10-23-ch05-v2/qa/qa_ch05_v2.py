from pathlib import Path
import hashlib,json,re,zipfile
from lxml import etree as E
import fitz
from PIL import Image
R=Path(__file__).parent;O=R/'chapter05-review-v2'
old=R/'chapter05-review-v1/B42614_05-review-corrections.docx';new=O/old.name
ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
with zipfile.ZipFile(old) as a,zipfile.ZipFile(new) as b:
 for n in b.namelist():
  if n.endswith('.xml'):E.fromstring(b.read(n))
 unchanged=[n for n in a.namelist() if n!='word/document.xml' and not re.fullmatch(r'word/footer\d+.xml',n)]
 assert all(a.read(n)==b.read(n) for n in unchanged)
 root=E.fromstring(b.read('word/document.xml'))
 paragraphs=[''.join('\n' if E.QName(e).localname=='br' else (e.text or '') if E.QName(e).localname=='t' else '' for e in p.iter()) for p in root.xpath('//w:p',namespaces=ns)]
 footers=[''.join(E.fromstring(b.read(n)).itertext()) for n in b.namelist() if re.fullmatch(r'word/footer\d+.xml',n)]
 print('footer',footers)
 blocks=re.findall(r'```[^\n]*\n(.*?)```',(O/'chapter-05-retrieve-the-smallest-useful-context.md').read_text(),re.S)
 assert all(block.rstrip('\n') in paragraphs for block in blocks)
 doc=fitz.open(O/'B42614_05-review-corrections.pdf')
 text=''.join(re.sub(r'\s+','', '\n'.join(line for line in p.get_text().splitlines() if line.strip()!='Loop Engineering with Claude Code' and line.strip()!=str(p.number+1) and not re.fullmatch(r'Page \d+ of \d+',line.strip()))) for p in doc)
 pos=0;missing=[]
 for i,p in enumerate(paragraphs):
  if not p.strip():continue
  needle=re.sub(r'\s+','',p); at=text.find(needle,pos)
  if at<0:missing.append([i,p[:100]])
  else:pos=at+len(needle)
 for i,page in enumerate(doc):
  page.get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(O/f'proof-{i+1:02}.png')
 for i in range(0,len(doc),2):
  images=[Image.open(O/f'proof-{j+1:02}.png') for j in range(i,min(i+2,len(doc)))]
  im=Image.new('RGB',(sum(x.width for x in images),max(x.height for x in images)),'white');x=0
  for img in images:im.paste(img,(x,0));x+=img.width
  im.save(O/f'pair-{i+1:02}.png')
 result={'unchanged_nonbody_nonfooter_parts':len(unchanged),'exact_code_listings':len(blocks),'paragraphs':len(paragraphs),'pages':len(doc),'missing':missing,'sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [new,O/'B42614_05-review-corrections.pdf',O/'chapter-05-retrieve-the-smallest-useful-context.md']}}
 (O/'DOCUMENT-QA.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2)); assert not missing
