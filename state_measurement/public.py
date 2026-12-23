"""Read pinned TALES parquet. Keep only non-text derived evidence. No generation or tool execution."""
import gzip
import json
import re
import sys
from pathlib import Path
from frames import HERE, REPO, dump, digest
import sources

PREFIX = {'alfworld': 'ALFWorldPickAndPlaceSimple', 'textworld': 'TWCookingLevel',
          'textworldexpress': 'TWXArithmetic'}


def clean(raw):
    text = ' '.join(raw.lower().split())
    # Do not expose points or terminal banners to the adapter.
    return re.split(r'your score|you (?:win|won|lose|lost)|\*{2,}|score:', text)[0].strip()


def parse(kind, goal, receipt, memory):
    """Return a compact evidence code. Unknowns are never filled from a score."""
    if kind == 'alfworld':
        parsed = re.search(r'your task is to: put (?:some |an? )?(\w+) (?:on|in|in/on) (?:the )?(\w+)\.', goal)
        if not parsed:
            return 'U'
        change = re.search(r'you (?:move|put) the (\w+) \d+ (?:to|on|in|in/on) the (\w+) \d+', receipt)
        if change and change.groups() == parsed.groups():
            return 'Y'
        if not change and receipt.startswith(('you move the ', 'you put the ')):
            return 'U'
        return 'N'
    if kind == 'textworld':
        return 'Y' if 'you eat the meal' in receipt else 'N'
    q = re.search(r'math problem: (add|subtract|multiply|divide) (\d+) (to|and|from|by) (\d+)', receipt)
    if q:
        op, a, _, b = q.groups()
        a, b = int(a), int(b)
        memory['ans'] = {'add': a+b, 'subtract': b-a, 'multiply': a*b, 'divide': a/b if b else None}[op]
    if receipt.startswith('you put') and 'box' in receipt:
        m = re.search(r'you put (?:the )?(\d+)\b', receipt)
        if m and memory.get('ans') is not None:
            return 'Y' if int(m[1]) == memory['ans'] else 'N'
        return 'U'
    return 'N'


def read_rows(path):
    import pyarrow.parquet as pq
    for kind, prefix in PREFIX.items():
        f = path / (kind + '.parquet')
        sources.verify(f)
        seen = set()
        cols = ['game', 'seed', 'model', 'transcript_id', 'turns', 'total_steps', 'max_score']
        for batch in pq.ParquetFile(f).iter_batches(32, columns=cols):
            for r in batch.to_pylist():
                rid = digest(r['transcript_id'])[:20]
                if rid in seen:
                    continue
                seen.add(rid)
                if not r['game'].startswith(prefix) or r['total_steps'] < 20:
                    continue
                z = json.loads(r['turns'])
                assert len(z) == 2*r['total_steps']+1 and r['max_score'] > 0
                goal = clean(z[0]['content'])
                mem, trace, size = {}, [], []
                for i, ob in enumerate(z[2::2], 1):
                    assert ob['step'] == i and ob['role'] == 'environment'
                    receipt = clean(ob['content'])
                    result = parse(kind, goal, receipt, mem)
                    trace.append(result)
                    size.append(len(receipt.encode()))
                yield dict(k=kind, game=r['game'], model=r['model'], rid=rid, group=digest([r['game'], r['seed']])[:16],
                           check=''.join(trace), maximum=r['max_score'], size=size, init=len(goal.encode()))


def joined():
    rows = {r['rid']: r for r in map(json.loads, gzip.open(HERE / 'data/public.jsonl.gz', 'rt'))}
    for k, prefix in PREFIX.items():
        for r in map(json.loads, gzip.open(REPO / 'state_trajectory/data' / (k + '.jsonl.gz'), 'rt')):
            if not r['task'].startswith(prefix) or len(r['events']) < 20:
                continue
            d = rows.pop(r['rid'])
            assert d['game'] == r['task'] and d['model'] == r['agent']
            assert len(r['events']) == len(d['check'])
            scores = [a[4] for a in r['events']]
            yield d, scores
    assert not rows


if __name__ == '__main__':
    target = HERE / 'data/public.jsonl.gz'
    with gzip.GzipFile(str(target), 'wb', mtime=0) as f:
        for row in read_rows(Path(sys.argv[1])):
            f.write((dump(row)+'\n').encode())
    print('paired', sum(1 for _ in joined()))
