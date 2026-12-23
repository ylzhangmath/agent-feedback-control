"""Add only non-text, 11–19 step Pick task readouts from the locked TALES archive."""
import hashlib
import json
import sys
from pathlib import Path
from source21 import DATA,REPO,r
sys.path.insert(0,str(REPO/'state_semantics'))
from objects import SHA,identifier,compile_goal,monitor


def extract(path):
    import pyarrow.parquet as pq
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    seen=set()
    for batch in pq.ParquetFile(path).iter_batches(64,columns=['game','turns','total_steps','transcript_id']):
        for row in batch.to_pylist():
            rid=identifier(row['transcript_id'])
            if rid in seen:
                continue
            seen.add(rid)
            if 'Pick' not in row['game'] or not 10<row['total_steps']<20:
                continue
            turns=json.loads(row['turns'])
            contract=compile_goal(turns[0]['content'].split('Your task is to: ')[-1].strip())
            assert contract and len(turns)==1+2*row['total_steps']
            trace=monitor(contract,turns)
            yield dict(rid=rid,estimate=contract[0],codes=trace['codes'],slots=trace['slots'])


if __name__=='__main__':
    rows=list(extract(Path(sys.argv[1])))
    dest=DATA/'short.jsonl.gz'
    if '--check' in sys.argv:
        assert list(r.compressed(dest))==rows
    else:
        r.save(dest,rows)
    print('Extra ALFWorld receipts',len(rows))
