"""Exploratory contrasts, added after the primary results. Do not rewrite the main measurements."""
import numpy as np
from collections import Counter
from base import read, by, rate, write, save, load, identifier
from lexicon import NAMES, normalize
from outcomes import score
from classify import predict, coarse
from collect import observe


def extract(folder):
    # A tool may be unavailable even when the user wants its effect. Use as a stress
    # contrast, never as authority to delete an obligation.
    requests = {}
    partitions = {}
    links = []
    for kind in ('bfcl', 'tau2', 'gaia_dev', 'hotpotqa'):
        for ix, r in enumerate(load(folder, kind)):
            if len(r['step_labels']) < 10:
                continue
            task = kind+str(r['query_index'])
            signature = identifier([kind,normalize(r['question'])])
            assert partitions.setdefault(task,signature) == signature
            users, steps = observe(r, kind)
            if kind in ('bfcl', 'tau2'):
                names = [t.get('function', t)['name'] for t in r['tools']]
                available = sorted({NAMES[k] for k in names if k in NAMES})
                for turn, text in enumerate(users if kind == 'bfcl' else ['\n'.join(users)]):
                    key = identifier((task, turn, identifier(normalize(text))))
                    requests.setdefault(key, available)
            # Pair future positive calls with an equal-size window of earlier positive calls.
            # Earlier calls may contain tokens not yet seen in any *reply*.
            for j, s in enumerate(steps):
                if not s['read'] or r['step_labels'][str(s['i'])] != 1:
                    continue
                def check(a):
                    return bool(a['terms'] & s['fresh'])
                earlier = [a for a in steps[:j] if s['pos']-a['pos'] <= 5 and r['step_labels'][str(a['i'])] == 1]
                later = [a for a in steps[j+1:] if a['pos']-s['pos'] <= 5 and r['step_labels'][str(a['i'])] == 1]
                n = min(len(earlier), len(later))
                if n:
                    links.append(dict(task=task, group=kind, before=int(any(map(check,earlier[-n:]))),
                                      after=int(any(map(check,later[:n])))))
    save('catalog', [dict(key=k, allowed=v) for k,v in requests.items()])
    save('timed', links)
    save('partitions', [dict(task=k, template=v) for k,v in partitions.items()])


def scoped():
    masks = {r['key']:set(r['allowed']) for r in read('catalog')}
    rows = read('requests')
    for r in rows:
        r['scoped'] = sorted(set(r['guess']) & masks[r['key']])
        if r['rewrite'] is not None:
            r['alt'] = sorted(set(r['rewrite']) & masks[r['key']])
    return rows


def calculate():
    rows = scoped()
    result = []
    for group, items in by(rows, 'family'):
        for method in ['guess','scoped']:
            kept = [r for r in items if r['ref']]
            dropped = sum(bool((set(r['guess'])-set(r[method])) & set(r['ref'])) for r in items)
            result.append(dict(group=group, method=method, **score(items,method),
                               exact_positive=score(kept, method)['exact'], removed_true=dropped))
    write('catalog', result)
    w = [r for r in rows if r['rewrite'] is not None]
    write('concordance', (dict(method=k, same=sum(x[k]==x[m] for x in w),
        both_correct=sum(x[k]==x[m]==x['ref'] for x in w),
        same_wrong=sum(x[k]==x[m]!=x['ref'] for x in w),
        author_same_wrong=sum(x[k]==x[m]!=x['author'] for x in w))
        for k,m in [('guess','rewrite'),('scoped','alt')]))
    observed = read('timed')
    write('backward', (dict(group=g, n=len(a), prior=sum(x['before'] for x in a),
                            later=sum(x['after'] for x in a)) for g,a in [('all',observed)]+by(observed,'group')))

    raw = read('steps')
    feats = [t['now']+t['context'] for r in raw for t in r['steps']]
    from classify import classify
    data = classify(raw)
    x = np.array(feats)
    y = np.array([r['label'] for r in data])
    out = []
    for mode, cols in [('clock', [19,20]), ('no_clock', list(range(19))),
                       ('no_goal_no_clock', list(range(7))+list(range(12,19)))]:
        for split in ('fold','group'):
            for group in sorted({r[split] for r in data}):
                mask = np.array([r[split] == group for r in data])
                pred = predict(x[~mask][:,cols], y[~mask], x[mask][:,cols])
                for i,p in zip(np.flatnonzero(mask),pred,strict=True):
                    data[i]['m'] = int(p)
            out.append(dict(mode=mode, split=split, **coarse(data,'m')))
    write('clock', out)


if __name__ == '__main__':
    from pathlib import Path
    import sys
    if len(sys.argv)>1:
        extract(Path(sys.argv[1]))
    calculate()
