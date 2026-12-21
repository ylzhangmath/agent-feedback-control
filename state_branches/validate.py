import json,itertools,math,sys,tempfile
from pathlib import Path
from collections import defaultdict
from analyze import load,calc,contrasts,describe,mask
from lab import BITS,OUT,CASES,SCENES,MASKS,measure,grade,restore,files,sha,pack,act,prompt

def validate(out):
    cps={r['id']:r['snapshot'] for r in load(out/"checkpoints.jsonl")}
    assert len(cps)==48 and len(set(sha(pack(r['history'])) for r in cps.values()))==1
    for key,cp in cps.items():
        assert sha(pack(cp))==key and len(cp['history'])==18
    cache={r['id']:r for r in load(out/"policy.jsonl")}
    if 'legal_mass' in next(iter(cache.values())):
        assert all(0 <= row['legal_mass'] <= 1.00001 for row in cache.values())
        assert len({v["input_sha"] for v in cache.values()})==len(cache)
    with tempfile.TemporaryDirectory() as tmp:
        for key,cp in cps.items():
            p=Path(tmp)/cp['service']
            restore(p,cp["files"])
            assert files(p)==cp["files"]
            readings=measure(p)
            if readings==dict.fromkeys(BITS,False):
                assert grade(p)
    print("OK   checkpoint digests, common executed prefix, disk restore")
    for b in (2,1):
        records=load(out/f"branches_{b}.jsonl")
        assert len(records)==384
        grouped=defaultdict(list)
        trees=defaultdict(set)
        identity=defaultdict(set)
        for r in records:
            cp=cps[r["snapshot"]]
            assert cp["service"]==r["service"]
            assert r["mask"] in MASKS
            grouped[r["snapshot"]].append(r)
            for k in BITS:
                assert r['signals'][k]==(k in r["scene"] or (k=="E" and r["scene"]=="refactor"))
            # Check that hidden sensor bits and branch IDs cannot leak into the model input.
            for bits in itertools.product((False,True),repeat=3):
                altered={k:(r["signals"][k] if k in r["mask"] else x) for k,x in zip(BITS,bits)}
                msg,options=prompt(dict(cp,budget=b),altered,r["mask"])
                assert (msg,options)==(cache[r["first"]]["text"],cache[r["first"]]["choices"])
            identity[(r['service'],r['mask'],tuple(r['signals'][k] for k in r['mask'] if k in BITS))].add(r["first"])
            paths=r['paths']
            assert len(paths)==(14 if b==2 else 5)
            assert len({p['actions'] for p in paths})==len(paths)
            assert abs(sum(p['prob'] for p in paths)-1)<1e-9
            for p in paths:
                trees[r['snapshot'],p['actions']].add((p['ok'],p['final']))
            picked=r["sampled"]
            path=next(p for p in paths if p["actions"]==picked["actions"])
            assert (path["ok"],path["final"])==(picked["ok"],picked["final"])
        assert all(len(x)==1 for x in trees.values())
        assert all(len(x)==1 for x in identity.values())
        for group in grouped.values():
            assert sorted(r["mask"] for r in group)==sorted(MASKS)
            assert len({cache[r['first']]['tokens'] for r in group})==1
        assert len(grouped)==48
        # Replace each tool policy by uniform choices. Outcomes must no longer depend on mask.
        uniform={h:dict(v,logits=[0]*len(v["choices"])) for h,v in cache.items()}
        pairs=contrasts([calc(r,uniform,temp=1.0) for r in records])
        assert max(abs(r['delta']) for r in pairs)<1e-12
        print("OK   budget",b,": 48 x 8, token lengths, no hidden-bit leakage, invariant paths, sampled run, uniform null")
    assert len(cps)==len(CASES)*len(SCENES)
if __name__=="__main__":
    validate(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
