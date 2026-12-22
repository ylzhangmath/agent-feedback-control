"""Recreate published tables and ambiguity witnesses in a fresh temporary tree."""
from pathlib import Path
import tempfile,os,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parent
def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/ROOT.name
        root.mkdir()
        for src in ('state_alignment','state_versioned'):
            (root.parent/src).symlink_to(ROOT.parent/src,target_is_directory=True)
        for p in ROOT.glob('*.py'):shutil.copy(p,root/p.name)
        for name in ['experiment','blind','check12','summarize','supplement','audit']:
            subprocess.run([sys.executable,'-B',name+'.py'],cwd=root,check=True,env=dict(os.environ,VECLIB_MAXIMUM_THREADS='1'))
        def outputs(base):
            return {p.relative_to(base) for folder in ('data','results') for p in (base/folder).iterdir()
                    if p.name!='timing.csv' and p.suffix in ('.csv','.jsonl')}
        assert outputs(root)==outputs(ROOT), outputs(root)^outputs(ROOT)
        for f in sorted(outputs(root)):
            assert (root/f).read_bytes()==(ROOT/f).read_bytes(),f
        print(len(outputs(root)),'derived files reproduced byte for byte')
if __name__=='__main__':run()
