from pathlib import Path
import os,subprocess,json,re,shutil,plistlib
R=Path(__file__).resolve().parent;O=R/'chapter14-17-review-v1';C=R/'revision/companion';I=R/'integrated-final-20261023-v1'
v=plistlib.loads(subprocess.check_output(['diskutil','info','-plist','/Volumes/SANDISK SSD']));assert v['VolumeUUID']=='1FEBB697-0FEB-41EB-9F15-5B9808B316D3' and v['MountPoint']=='/Volumes/SANDISK SSD'
print('disk_before',shutil.disk_usage(R),flush=True)
env=dict(os.environ,TMPDIR=str(O/'tmp'),UV_CACHE_DIR=str(O/'uv-cache'),XDG_CACHE_HOME=str(O/'cache'),PYTHONDONTWRITEBYTECODE='1',COVERAGE_FILE=str(O/'coverage-data'),PYTHONPATH=str(C/'src'))
uv=['uv','run','--frozen','--with','claude-agent-sdk==0.2.163'];records=[]
def run(name,args,cwd=C,expected=0):
 p=subprocess.run(args,cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 (O/(name+'.log')).write_text(p.stdout);records.append({'name':name,'argv':args,'cwd':str(cwd),'exit':p.returncode,'expected_exit':expected});(O/'TEST-RUNS.json').write_text(json.dumps(records,indent=2)+'\n');print(name,p.returncode,p.stdout[-1500:],flush=True)
 assert p.returncode==expected,name
run('environment',uv+['python','-c','import sys,importlib.metadata as m;print(sys.version);print("SDK",m.version("claude-agent-sdk"))'])
run('author-full',uv+['python','-m','pytest','-ra','-p','no:cacheprovider','--junitxml='+str(O/'author-full.xml')])
scoped=['tests/test_sdk_controller.py','tests/test_operational_service.py','tests/test_repair_graph.py']
run('scoped',uv+['python','-m','pytest','-ra','-p','no:cacheprovider','--junitxml='+str(O/'scoped.xml'),*scoped])
run('scoped-optimized',uv+['python','-O','-m','pytest','-ra','-p','no:cacheprovider','--junitxml='+str(O/'scoped-optimized.xml'),*scoped])
for n in range(14,18):
 md=next((R/'revision/manuscript').glob(f'chapter-{n}-*.md'));blocks=re.findall(r'```([^\n]*)\n(.*?)```',md.read_text(),re.S)
 for i,(language,b) in enumerate(blocks):
  if language in ['python','py'] and ('def test_reader_' in b or 'def test_recovery_' in b):
   p=O/'tmp'/f'test_reader_ch{n}.py';p.write_text(b)
   run(f'reader-{n}',uv+['python','-m','pytest','-o','addopts=','-p','no:cacheprovider',str(p),'-q'])
  if language in ['bash','sh','shell']:
   if 'tests/test_reader_' in b:continue
   b=b.replace('/tmp/patchpilot-','"$TMPDIR"/patchpilot-')
   if n==14 and '--fault deny' in b:
    for fault in ['deny','bad-candidate']:run('sdk-'+fault,uv+['python','-m','patchpilot.sdk_service','--fault',fault],expected=3)
    continue
   b=re.sub(r'\bpython\b','uv run --frozen --with claude-agent-sdk==0.2.163 python',b)
   p=O/f'exercise-{n}-{i}.sh';p.write_text('set -e\n'+b);run(f'exercise-{n}-{i}',['bash',str(p)])
for fault in ['deny','bad-candidate']:
 run('graph-'+fault,uv+['python','-m','patchpilot.repair_graph','--root',str(O/'tmp'/('graph-'+fault)),'--fault',fault],expected=3)
release=I/'code-repo/companion';env['PYTHONPATH']=str(release/'src')
run('release-full',uv+['python','-m','pytest','-ra','-p','no:cacheprovider','--junitxml='+str(O/'release-full.xml')],cwd=release)
run('release-coverage',uv+['python','-m','pytest','--cov=patchpilot','--cov-report=term-missing','--cov-report=json:'+str(O/'coverage.json'),'-p','no:cacheprovider'],cwd=release)
print('disk_after',shutil.disk_usage(R))
