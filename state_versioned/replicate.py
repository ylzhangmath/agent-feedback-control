"""Offline full reproduction. Has no need for MLX or re-sampling."""
from workspace import *
import tempfile,os,shutil,subprocess
def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/ROOT.name
        (root/'data').mkdir(parents=True)
        (Path(tmp)/'state_alignment').symlink_to(ROOT.parent/'state_alignment',target_is_directory=True)
        for p in ROOT.glob('*.py'):shutil.copy(p,root/p.name)
        shutil.copy(DATA/'live.jsonl',root/'data/live.jsonl')
        for name in ['automaton','focus','pairs','evaluate','verify11']:
            subprocess.run([sys.executable,'-B',name+'.py'],cwd=root,check=True,env=dict(os.environ,VECLIB_MAXIMUM_THREADS='1'))
        count=0
        for folder in [DATA,OUT]:
            for p in folder.iterdir():
                if p.name.startswith('.') or p.name in ('cost.csv','model.json','live.jsonl'):continue
                assert p.read_bytes()==(root/folder.name/p.name).read_bytes(),p.name
                count+=1
        print(count,'derived files reproduced byte for byte')
if __name__=='__main__':run()
