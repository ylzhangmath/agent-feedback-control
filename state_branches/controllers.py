"""Compare fixed reporting policies using pre-intervention sensors only."""
from analyze import load,save,mean,mask
from lab import BITS,OUT,CASES,SCENES
import csv,sys
from pathlib import Path

def choose(strategy,signals):
    if strategy=="silent":
        return "-"
    if strategy=="full":
        return BITS
    if strategy.startswith("trigger"):
        allowed=strategy.split("_")[1]
        return mask("".join(k for k in allowed if signals[k]))
    raise KeyError(strategy)

def run(folder=OUT):
    with open(folder/"branches.csv") as f:
        rows={(r["snapshot"],int(r["budget"]),r["visible"]):r for r in csv.DictReader(f)}
    allrows=[]
    for b in (2,1):
        signals={x["snapshot"]:x['signals'] for x in load(folder/f"branches_{b}.jsonl")}
        for method in ("silent","full","trigger_IED","trigger_ED","trigger_ID","trigger_IE"):
            for sig,values in signals.items():
                sel=choose(method,values)
                row=rows[sig,b,sel]
                allrows.append(dict(strategy=method,budget=b,service=row['service'],scene=row['scene'],
                                    mask=sel,p_pass=float(row["p_pass"]),writes=float(row["writes"]),
                                    decisions=float(row["decisions"]),input_tokens=float(row["input_tokens"])))
    summary=[]
    for b in (2,1):
        for method in ("silent","full","trigger_IED","trigger_ED","trigger_ID","trigger_IE"):
            selected=[x for x in allrows if x["budget"]==b and x["strategy"]==method]
            assert len(selected)==len(CASES)*len(SCENES)
            rec=dict(budget=b,strategy=method,
                     **{k:mean(x[k] for x in selected) for k in ("p_pass","writes","decisions","input_tokens")},
                     healthy_writes=mean(x["writes"] for x in selected if x["scene"] in ("clean","refactor")))
            summary.append(rec)
    save(folder/"controllers.csv",summary)
    save(folder/"controllers_by_case.csv",allrows)
    return summary
if __name__=="__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
