"""Replay saved decisions and the real local file tools, without a GPU or network."""
import shutil,tempfile,sys,hashlib
from pathlib import Path
from experiment import run
from policy import Policy
from lab import OUT
from analyze import analyze
from validate import validate
import controllers,scheduling,directed

def replay(folder):
    # Replay operates on a private copy. Published raw and derived results stay unchanged.
    with tempfile.TemporaryDirectory(prefix="afc_replay_") as temp:
        d=Path(temp)
        for name in ["model.json","policy.jsonl","checkpoints.jsonl","branches_1.jsonl","branches_2.jsonl"]:
            shutil.copyfile(folder/name,d/name)
        pol=Policy(d)
        run(pol,verify=True)
        assert pol.used==set(pol.cache)
        validate(d)
        analyze(d)
        controllers.run(d)
        scheduling.run(d)
        directed.run(d)
        for f in d.glob("*.csv"):
            if f.read_bytes()!=(folder/f.name).read_bytes():
                raise ValueError("Table changed: "+f.name)
        print("Reproduced",len(list(d.glob("*.csv"))),"CSV files with saved logits, both branch logs, and every snapshot.")
if __name__=="__main__":
    replay(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
