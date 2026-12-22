"""Offline temporary rebuild including frozen-logit branches. Never mutates the archive."""
import tempfile,subprocess,sys,os,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def outputs(p):
    return {x.relative_to(p) for z in ('data','results') for x in (p/z).iterdir() if
            x.suffix in ('.csv','.json','.jsonl') and x.name not in ('scores.jsonl','model.json')}
def run():
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/ROOT.name
        (dest/'data').mkdir(parents=True)
        for x in ('state_versioned','state_alignment','state_observation'):
            (dest.parent/x).symlink_to(ROOT.parent/x,target_is_directory=True)
        for f in ROOT.glob('*.py'):shutil.copy(f,dest/f.name)
        shutil.copy(ROOT/'data/scores.jsonl',dest/'data/scores.jsonl')
        for x in ('forks','experiment','verify13','analysis13','mechanisms'):
            subprocess.run([sys.executable,'-B',x+'.py'],cwd=dest,check=True,
                            env=dict(os.environ,VECLIB_MAXIMUM_THREADS='1'))
        assert outputs(dest)==outputs(ROOT),outputs(dest)^outputs(ROOT)
        for f in sorted(outputs(ROOT)):assert (dest/f).read_bytes()==(ROOT/f).read_bytes(),f
        print(len(outputs(dest)),'files reproduced byte for byte')
if __name__=='__main__':run()
