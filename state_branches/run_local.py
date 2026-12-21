"""End-to-end offline study in a fresh or resumable data folder."""
import argparse
from pathlib import Path
import experiment,policy,analyze,controllers,scheduling,validate,directed

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("model",type=Path)
    ap.add_argument("--folder",type=Path,default=experiment.OUT)
    args=ap.parse_args()
    args.folder.mkdir(parents=True,exist_ok=True)
    backend=policy.Local(args.model)
    print(backend.meta,flush=True)
    pol=policy.Policy(args.folder,backend)
    experiment.run(pol)
    validate.validate(args.folder)
    analyze.analyze(args.folder)
    controllers.run(args.folder)
    scheduling.run(args.folder)
    directed.run(args.folder)

if __name__=="__main__":
    main()
