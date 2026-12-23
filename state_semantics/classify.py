"""APB prefix-only grouped predictions; CPU NumPy. Feature layout is fixed by collect.py."""
import numpy as np
from base import read, identifier, by, rate, write

METHODS = ['receipt', 'repeat', 'current', 'goal', 'history', 'joint']
FINE = ['progress', 'prep', 'neutral', 'error']


def predict(x, y, test):
    """L2 multinomial regression with inverse class frequency, no data-driven thresholds."""
    x = np.asarray(x, dtype=float)
    test = np.asarray(test, dtype=float)
    y = np.asarray(y, dtype=int) + 1
    mu, sd = x.mean(axis=0), np.maximum(.1, x.std(axis=0))
    x = np.column_stack([np.ones(len(x)), (x-mu)/sd])
    test = np.column_stack([np.ones(len(test)), (test-mu)/sd])
    cov = np.zeros((x.shape[1], 3))
    n = np.bincount(y, minlength=3)
    assert min(n) > 0
    weights = (1/(3*n[y]))[:, None]
    target = np.eye(3)[y]
    step = 1/(np.linalg.eigvalsh(x.T@(x*weights))[-1]*.5+.02)
    for _ in range(160):
        z = x @ cov
        z = np.exp(z-z.max(axis=1, keepdims=True))
        grad = x.T @ ((z/z.sum(axis=1, keepdims=True)-target)*weights)
        grad[1:] += .02*cov[1:]
        cov -= step*grad
    return (test @ cov).argmax(axis=1)-1


def classify(runs):
    features, rows = [], []
    for r in runs:
        g = r['group'] if r['family'] in ('bfcl', 'tau2') else 'research'
        for s in r['steps']:
            z, h = s['now'], s['context']
            basic = -1 if z[0] else 1
            repeat = -1 if z[0] else 0 if h[5] and h[6] else 1
            features.append(z+h)
            rows.append(dict(task=r['task'], rid=r['rid'], n=r['n'], pos=s['pos'], group=g,
                             fold=int(identifier(r['task']), 16) % 5, raw=r['group'], label=s['label'],
                             fine=s['fine'], receipt=basic, repeat=repeat))
    x = np.array(features)
    y = np.array([r['label'] for r in rows])
    for split in ('fold', 'group'):
        for v in sorted({r[split] for r in rows}):
            test = np.array([r[split] == v for r in rows])
            tr = ~test
            assert set(r['task'] for r, q in zip(rows, tr) if q).isdisjoint(
                r['task'] for r, q in zip(rows, test) if q)
            for method, cols in [('current', list(range(7))), ('goal', list(range(12))),
                                 ('history', list(range(7))+list(range(12, 21))),
                                 ('joint', list(range(21)))]:
                pred = predict(x[tr][:, cols], y[tr], x[test][:, cols])
                for i, p in zip(np.flatnonzero(test), pred, strict=True):
                    rows[i][split+'_'+method] = int(p)
        for r, f in zip(rows, x):
            p = r[split+'_joint']
            tag = 'unknown'
            if p == -1:
                tag = 'error'
            elif p == 0 and f[3]:
                tag = 'neutral'
            elif p == 1 and f[3] and not f[1] and not f[18] and not f[13]:
                tag = 'prep'
            elif p == 1 and f[4] and f[7]:
                tag = 'progress'
            r[split+'_detail'] = tag
    return rows


def slices(rows):
    yield 'all', rows
    yield '20+', [r for r in rows if r['n'] >= 20]
    yield from by(rows, 'group')


def coarse(v, k):
    cm = np.zeros((3, 3), int)
    for r in v:
        cm[r['label']+1, r[k]+1] += 1
    support = cm.sum(axis=1)
    f = 2*cm.diagonal()/np.maximum(1, support+cm.sum(axis=0))
    return dict(n=len(v), acc=rate(cm.trace(), len(v)), macro=round(float(f.mean()), 6),
                **{m+'_recall': rate(cm[i,i], support[i]) for i, m in enumerate(['error','neutral','useful'])},
                **{m+'_f1': round(float(f[i]), 6) for i, m in enumerate(['error','neutral','useful'])},
                **{f't{i}p{j}': int(cm[i, j]) for i in range(3) for j in range(3)})


def tables(records, data):
    def coarse_rows():
        for group, sub in slices(data):
            for split in ['fold', 'group']:
                for method in METHODS:
                    k = method if method in METHODS[:2] else split+'_'+method
                    yield dict(slice=group, split=split, method=method, **coarse(sub, k))
    def detail_rows():
        for group, sub in slices(data):
            for split in ['fold', 'group']:
                key = split+'_detail'
                for tag in FINE:
                    known = [r for r in sub if r['fine'] in FINE]
                    pos = [r for r in known if r['fine'] == tag]
                    pred = [r for r in known if r[key] == tag]
                    hits = sum(r[key] == tag for r in pos)
                    yield dict(slice=group, split=split, tag=tag, n=len(sub), witnessed=len(known),
                               answered=sum(x[key] != 'unknown' for x in known), actual=len(pos), predicted=len(pred),
                               hits=hits, precision=rate(hits, len(pred)), recall=rate(hits, len(pos)),
                               unverified=sum(x['fine']=='other' and x[key]==tag for x in sub),
                               **{'as_'+c:sum(x[key]==c for x in pos) for c in FINE+['unknown']})
    write('m3_predictions', data)
    write('m3_steps', coarse_rows())
    write('m3_witness', detail_rows())
    write('inclusion', (dict(domain=g, runs=len(items), questions=len({r['task'] for r in items}),
                             annotated=sum(r['n'] for r in items), eligible=sum(len(r['steps']) for r in items),
                             long20=sum(r['n']>=20 for r in items))
                         for g, items in by(records, 'group')))


if __name__ == '__main__':
    runs = read('steps')
    tables(runs, classify(runs))
