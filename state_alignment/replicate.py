"""Rebuild deterministic experimental outputs in a temporary directory; never overwrite the archive."""
from world import *
import os,subprocess,tempfile,shutil
def run(dst,raw):
    (dst/'data').mkdir(parents=True)
    (dst.parent/'state_trajectory').symlink_to(ROOT.parent/'state_trajectory',target_is_directory=True)
    for p in ROOT.glob('*.py'):shutil.copy(p,dst/p.name)
    frozen={'agent.jsonl','agent_meta.json','judged.jsonl'}
    for name in frozen:shutil.copy(DATA/name,dst/'data'/name)
    for name in ['cases','measure','validate','memory9','forecast','reuse','checks','unique9']:
        args=[sys.executable,'-B',name+'.py']
        if name=='reuse' and raw:args.append(str(raw))
        subprocess.run(args,cwd=dst,check=True,env=dict(os.environ,VECLIB_MAXIMUM_THREADS='1'))
    skip=frozen|{'timing.csv','judge_time.csv'}
    if not raw:skip.add('software.csv')
    total=0
    for folder in (DATA,OUT):
        for p in sorted(folder.iterdir()):
            if p.name.startswith('.') or p.name in skip:continue
            assert p.read_bytes()==(dst/folder.name/p.name).read_bytes(),p.name
            total+=1
    print('Rebuilt and byte-matched',total,'files. OpenHands raw audit:',bool(raw))
    print('Excluded frozen inputs and machine-dependent timings.')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp)/'state_alignment',Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None)
