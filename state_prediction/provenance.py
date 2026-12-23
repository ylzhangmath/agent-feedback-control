"""Optional check against original pinned parquet. Evaluation only needs repository data."""
from pathlib import Path
import sys
import json
from collections import Counter
from live import r,DATA,REPO


def check(folder):
    import pyarrow.parquet as pq
    sys.path.insert(0,str(REPO/'state_trajectory'))
    import sources
    meta={}
    for k,expected in [('scienceworld',100),('textworldexpress',100),('alfworld',1)]:
        path=folder/(k+'.parquet')
        sources.verify(path)
        table=pq.read_table(path,columns=['max_score','score','transcript_id'])
        assert set(table['max_score'].to_pylist())=={expected}
        scores={}
        for rid,score in zip(table['transcript_id'].to_pylist(),table['score'].to_pylist()):
            scores.setdefault(r.frames.work.sha(rid)[:20],score)
        count=0
        for z in r.compressed(REPO/'state_trajectory/data'/(k+'.jsonl.gz')):
            assert z['events'][-1][4]==scores[z['rid']]
            count+=1
        meta[k]=dict(revision=sources.REV,sha256=sources.FILES[k][1],maximum=expected,
                     source_rows=len(table),joined=count)
    return json.dumps(meta,indent=2,sort_keys=True)+'\n'


if __name__=='__main__':
    result=check(Path(sys.argv[1]))
    path=DATA/'maximum.json'
    if path.exists():
        assert path.read_text()==result
    else:
        path.write_text(result)
    print(result)
