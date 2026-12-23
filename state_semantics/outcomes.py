"""Goal identity, denominator agreement and realized-use diagnostics."""
from collections import Counter
import base
from base import by, read, rate, write


def score(v, key='guess', ref='ref'):
    # Each question has mass 1. Average its distinct visible scopes before pooling.
    c = Counter(r['task'] for r in v)
    pairs = [(set(r[key]), set(r[ref]), 1/c[r['task']]) for r in v]
    def av(fn):
        return rate(sum(fn(p, t)*w for p, t, w in pairs), len(c))
    tp = sum(len(p & t)*w for p, t, w in pairs)
    est = sum(len(p)*w for p, t, w in pairs)
    gold = sum(len(t)*w for p, t, w in pairs)
    return dict(questions=len(c), n=len(v), nonempty=sum(bool(t) for p,t,w in pairs),
                numeric=av(lambda p,t: len(p)==len(t)), exact=av(lambda p,t:p==t),
                equal_but_wrong=sum(len(p)==len(t) and p!=t for p,t,w in pairs),
                precision=rate(tp,est), recall=rate(tp,gold), f1=rate(2*tp,est+gold),
                mae=av(lambda p,t:abs(len(p)-len(t))))


def requests(v):
    for g, rows in by(v, 'family') + by([x for x in v if x['family']=='tau2'], 'group'):
        c = Counter(r['task'] for r in rows)
        def avg(test):
            return rate(sum(test(r)/c[r['task']] for r in rows), len(c))
        q = dict(group=g, **score(rows), clause=avg(lambda r:r['sentences']==len(r['ref'])),
                 calls=avg(lambda r:r['raw_calls']==len(r['ref'])),
                 format=avg(lambda r:r['perturb']==r['guess']),
                 clause_stable=avg(lambda r:r['sentences']==r['alt_sentences']),
                 collapsed=sum(r['effects']>len(r['ref']) for r in rows))
        pos = [r for r in rows if r['ref']]
        yield dict(**q, exact_positive=score(pos)['exact'], empty_guess=sum(not r['guess'] for r in rows))


def agency(v):
    for g, rows in [('all', v)] + by(v, 'group'):
        a = [r for r in rows if r['parsed']]
        b = [r for r in a if r['ref']]
        yield dict(group=g, subtasks=len(rows), parsed=len(a), **score(b),
                   no_query_files=sum(not r['guess'] for r in b), empty_ref=len(a)-len(b))


def objects(v):
    for g, rows in [('all', v)] + by(v, 'group') + by(v, 'split'):
        p = [r for r in rows if r['estimate']]
        def match(r, key):
            return r[key].find(str(r['ref'])) == (r['n']-1 if r['success'] else -1)
        codes = Counter(c for r in p for c in r['codes'])
        cases = [x for r in p for x in r['candidates'] if x[1] in ('x', 'p')]
        prep = [x for x in cases if x[1] == 'p']
        yield dict(group=g, runs=len(rows), tasks=len({r['task'] for r in rows}),
                   unique_goals=len({r['goal'] for r in rows}), steps=sum(r['n'] for r in rows), parsed=len(p),
                   numeric_ok=sum(r['estimate']==r['ref'] for r in p),
                   attribute_ok=sum(r['prop']==r['need'] for r in p), stable=sum(r['stable'] for r in rows),
                   clause_ok=sum(r['clauses']==r['ref'] for r in rows),
                   successes=sum(r['success'] for r in rows), first_wrong=sum(not match(r, 'slots') for r in p),
                   ignoring_attribute_wrong=sum(not match(r, 'plain') for r in p),
                   gains=codes['G'], losses=codes['L'], repeats=codes['R'],
                   all_inputs=len(cases), used=sum(bool(t) for _, _, t in cases),
                   targeted=len(prep), realized=sum(bool(t) for _, _, t in prep),
                   transfer=rate(sum(bool(t) for _, _, t in prep),len(prep)),
                   baseline=rate(sum(bool(t) for _, _, t in cases),len(cases)))


def run():
    r = read('requests')
    write('requests', requests(r))
    rew = [x for x in r if x['rewrite'] is not None]
    assert len(rew) == 40
    write('reword', (dict(left=k, right=t, **score(rew, k, t)) for k,t in [
        ('guess','ref'), ('rewrite','ref'), ('rewrite','guess'), ('guess','author'),
        ('rewrite','author'), ('author','ref')]))
    write('examples', (dict(task=x['task'], reference=' '.join(x['ref']), author=' '.join(x['author']),
        original=' '.join(x['guess']), rewrite=' '.join(x['rewrite'])) for x in rew))
    write('agency', agency(read('agency')))
    write('objects', objects(read('objects')))


if __name__ == '__main__':
    run()
