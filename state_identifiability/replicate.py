"""Regenerate derived experimental files from frozen decisions in a clean temporary tree."""
from arena import *
import tempfile,subprocess,shutil
def run():
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)/ROOT.name
        (home/'data').mkdir(parents=True)
        (Path(tmp)/'state_alignment').symlink_to(ROOT.parent/'state_alignment',target_is_directory=True)
        for p in ROOT.glob('*.py'):shutil.copy(p,home/p.name)
        shutil.copy(DATA/'live.jsonl',home/'data/live.jsonl')
        for file in ('execute','matched','compact','summarize','retime','audit10'):
            subprocess.run([sys.executable,'-B','-u',file+'.py'],cwd=home,check=True,env=dict(os.environ,VECLIB_MAXIMUM_THREADS='1'))
        count=0
        for folder in (DATA,OUT):
            for path in sorted(folder.glob('*')):
                if path.name in ('live.jsonl','model.json','cost.csv') or path.name.startswith('.'):continue
                assert path.read_bytes()==(home/folder.name/path.name).read_bytes(),path
                count+=1
        print(count,'derived files matched byte for byte')
if __name__=='__main__':run()
