from pathlib import Path
import json,os,plistlib,subprocess,zipfile,re,shutil
from lxml import etree as E
from docx import Document
from docx.shared import Pt,Inches,RGBColor
R=Path(__file__).resolve().parent;O=R/'chapter14-17-review-v1'
v=plistlib.loads(subprocess.check_output(['diskutil','info','-plist','/Volumes/SANDISK SSD']));assert v['VolumeUUID']=='1FEBB697-0FEB-41EB-9F15-5B9808B316D3' and v['MountPoint']=='/Volumes/SANDISK SSD'
print('disk_before',shutil.disk_usage(R))
env=dict(os.environ,TMPDIR=str(O/'tmp'),UV_CACHE_DIR=str(O/'uv-cache'),XDG_CACHE_HOME=str(O/'cache'),PYTHONDONTWRITEBYTECODE='1')
originals=sorted(str(p.relative_to(R)) for p in (R/'integrated-final-20261023-v1/book-repo').rglob('*.docx'))
(O/'SOURCE-INVENTORY.json').write_text(json.dumps({'searched_root':'integrated-final-20261023-v1/book-repo','docx_files':originals,'scope':'Local canonical private-book checkout only; SharePoint original availability unverified. No original Chapter 14–17 DOCX found; all four outputs are generated derivatives, with no inherited comment/thread/anchor preservation claim.'},indent=2)+'\n')
for n in range(14,18):
 md=next((R/'revision/manuscript').glob(f'chapter-{n}-*.md'));shutil.copyfile(md,O/md.name)
 target=O/f'B42614_{n}-generated-derivative.docx'
 import cairosvg
 render_md=O/'tmp'/md.name;render_text=md.read_text()
 for image in re.findall(r'!\[[^\]]*\]\(([^)]+)\)',render_text):
  if image.endswith('.svg'):
   svg=md.parent/image;png=svg.with_suffix('.png');cairosvg.svg2png(bytestring=svg.read_bytes(),write_to=str(png),output_width=2400)
   render_text=render_text.replace('('+image+')','('+str(png.relative_to(md.parent))+')')
 render_md.write_text(render_text)
 subprocess.run(['pandoc',str(render_md),'-o',str(target),'--resource-path='+str(md.parent)],check=True,env=env)
 d=Document(target)
 for sec in d.sections:
  sec.top_margin=sec.bottom_margin=Inches(.7);sec.left_margin=sec.right_margin=Inches(.7)
  p=sec.footer.paragraphs[0];p.text=''
  for run in p.runs:run.font.name='Calibri';run.font.size=Pt(8)
 for name in ['Normal','Body Text','First Paragraph']:
  s=d.styles[name];s.font.name='Calibri';s.font.size=Pt(10);s.paragraph_format.space_after=Pt(6)
 for name in ['Verbatim Char']:
  d.styles[name].font.name='Courier New';d.styles[name].font.size=Pt(9)
 s=d.styles['Source Code'];s.font.name='Courier New';s.font.size=Pt(8);s.font.color.rgb=RGBColor.from_string('111111')
 for p in d.paragraphs:
  if p.style.name=='Source Code':
   p.paragraph_format.keep_together=True
   for run in p.runs:run.font.color.rgb=RGBColor.from_string('111111');run.font.name='Courier New';run.font.size=Pt(8)
 for e in d.element.iter():
  for k in ['descr','title']:
   if k in e.attrib and e.attrib[k].startswith('/'):e.attrib[k]=Path(e.attrib[k]).name
 d.save(target)
 p=subprocess.run(['/Applications/LibreOffice.app/Contents/MacOS/soffice','-env:UserInstallation='+(O/'tmp/lo-documents').as_uri(),'--headless','--convert-to','pdf','--outdir',str(O),str(target)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (O/f'render-{n}.log').write_text(p.stdout);print(p.stdout,flush=True);assert p.returncode==0 and target.with_suffix('.pdf').exists()
print('disk_after',shutil.disk_usage(R))
