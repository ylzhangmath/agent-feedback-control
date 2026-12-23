"""Post-protocol diagnostics. Keep separate from the original blind run and references."""
import csv
import gzip
import json
import numpy as np
from collections import Counter
from frames import projects, initial, digest, dump, read, HERE, REPO, hidden_key, redact
from readout14 import interpret
from evaluate import write, ratio, annotation_stats, NAMES


def position():
    data = HERE / 'data'
    scores = {k: list(read(data / (k+'.jsonl'))) for k in ['smol', 'qwen', 'smol_rotate', 'qwen_rotate']}
    keys = list(read(data / 'key.jsonl'))
    for m in NAMES + ['E']:
        subset = [i for i, r in enumerate(keys) if r['metric'] == m]
        n = len(subset)
        sample = [keys[i].copy() for i in subset]
        result = dict(metric=m, n=n)
        for k in ['smol', 'qwen']:
            where = []
            for name in [k, k+'_rotate']:
                assert len(scores[name]) == len(keys)
                assert all(r['id'] == key['id'] for r, key in zip(scores[name], keys))
                indices = [int(np.argmax(scores[name][i]['scores'])) for i in subset]
                where.append(indices)
                result[name+'_letters_ABCDE'] = dump([indices.count(j) for j in range(5)])
            same = []
            for r, a, b in zip(sample, *where):
                choices = r['choices']
                r[k] = choices[(b+1) % len(choices)]
                same.append(r[k] == choices[a])
            result[k+'_same_letter'] = ratio(sum(a == b for a, b in zip(*where)), n)
            result[k+'_same_label'] = ratio(sum(same), n)
            result[k+'_rot_accuracy'] = ratio(sum(r[k] == r['ref'] for r in sample), n)
        stats = annotation_stats(sample)
        yield dict(**result, agree_rotated=stats['agree'], kappa_rotated=stats['kappa'])


def software():
    # Link two pre-existing de-identified encodings, using the same pinned source order.
    with (REPO / 'state_alignment/results/software.csv').open() as f:
        plans = list(csv.DictReader(f))
    rows = []
    for d, p in zip(map(json.loads, gzip.open(REPO / 'state_trajectory/data/software.jsonl.gz')), plans, strict=True):
        assert digest(d['task'])[:12] == p['issue'] and d['passed'] == int(p['resolved'])
        if len(d['events']) < 20:
            continue
        done = p['last_done']
        hit, after, seen = '?', '?', False
        for write_op, check, code, _ in d['events']:
            if write_op:
                seen, after = True, '?'
            if check:
                hit = '?' if code is None else str(int(code == 0))
                if seen:
                    after = hit
        rows.append(dict(task=p['issue'], outcome=d['passed'], plan=done, last_check=hit, post_write=after))
    for key in ['plan', 'last_check', 'post_write']:
        pos = [r for r in rows if r[key] == '1']
        neg = [r for r in rows if r[key] == '0']
        yield dict(readout=key, n=len(rows), yes=len(pos), no=len(neg), unknown=len(rows)-len(pos)-len(neg),
                   yes_success=sum(r['outcome'] for r in pos), yes_fail=sum(1-r['outcome'] for r in pos),
                   no_success=sum(r['outcome'] for r in neg), no_fail=sum(1-r['outcome'] for r in neg))


def consumption():
    acc = {k: [] for k in NAMES + ['E']}
    miss = Counter()
    for _, domain, _, _, _, setup, stream, _ in projects():
        prior = initial(setup)
        for ev in stream:
            state, full = interpret(setup, prior, ev)
            _, partial = interpret(setup, prior, redact(ev))
            for k in acc:
                if k == 'E':
                    payload = full[k]
                else:
                    payload = full[k]
                    miss[k] += int(partial[k] is None)
                acc[k].append(len(dump({k: payload}).encode()))
            miss['joint'] += int(not all(partial['E']['known']))
            miss['eligible'] += bool(hidden_key(ev))
            prior = state
    for k, sizes in acc.items():
        count = miss[k]
        yield dict(metric=k, steps=len(sizes), JSON_p50=float(np.median(sizes)),
                   JSON_p95=float(np.percentile(sizes, 95)), missing_writes=miss['eligible'],
                   fetches=count, per100=round(100*count/len(sizes), 3), per100masked=round(100*count/miss['eligible'], 3))
    assert miss['joint'] == miss['eligible']


if __name__ == '__main__':
    write('cost_by_metric', consumption())
    write('sw_proxies', software())
    write('rotation', position())
