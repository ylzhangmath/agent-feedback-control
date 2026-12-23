"""Paired evaluation from prior real execution logs, blinded score matrices and frozen TALES receipts."""
import csv
import gzip
from collections import Counter, defaultdict
import json
import sys
import numpy as np
from frames import HERE, REPO, read, digest, dump, projects, initial, advance, phase, redact, hidden_key
from readout14 import accepted, delta, interpret, evaluate
from public import joined

OUT = HERE / 'results'
NAMES = ['M1', 'M2', 'M3']
SOURCE = ('goal', 'peer', 'agent')


def write(name, rows):
    rows = list(rows)
    with (OUT / (name + '.csv')).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def ratio(a, b):
    return round(a/b, 6) if b else ''


def truth(ref):
    states, tag = ref
    change = tuple((tuple(sorted(i for i in y if i not in x)), tuple(sorted(i for i in x if i not in y)))
                   for x, y in zip(states, states[1:]))
    return tuple(sorted(states[-1])), change, tag


def events():
    for part, domain, task, rid, limit, setup, stream, refs in projects():
        state = initial(setup)
        for i, (ev, (actual, alternatives)) in enumerate(zip(stream, refs, strict=True)):
            ref = [truth(a) for a in alternatives]
            gold = ref[actual]
            after, full = interpret(setup, state, ev)
            start, targets, other, end = alternatives[actual][0]
            assert start == accepted(setup, state)
            # Two-point comparison with exact start and end. Assign all changes to the worker.
            baseline2 = (((), ()), ((), ()), delta(start, end))
            net = len(end) - len(other)
            baseline3 = 'gain' if net > 0 else 'harm' if net < 0 else 'none'
            n = len(setup['needs'])
            base1 = accepted(setup, after, filled=True)
            ev_key = hidden_key(ev)
            known = [len(set(col)) == 1 for col in zip(*ref)]
            # Alternative completions are exported by an independent artifact checker.
            _, masked = interpret(setup, state, redact(ev))
            assert not ev_key or '?' in redact(ev)[ev_key]
            assert full['E']['known'] == [True] * 3
            # Missing-as-unchanged suppresses only the affected write, not the rest of the step.
            guess = dict(ev)
            if ev_key == 'peer':
                guess['peer'] = None
            elif ev_key:
                guess['action'] = ['skip', ev['action'][1], None]
            guess_read = evaluate(setup, state, guess)[1]
            choices = [set(v[0]) for v in ref]
            required = set.intersection(*choices)
            possible = set.union(*choices)
            lower, upper = masked['bounds']
            total_width = upper - lower
            kind = len({x[0] for x in ref})
            gain = [sorted(b-a) for a, b in ((start, targets), (targets, other), (other, end))]
            loss = [sorted(a-b) for a, b in ((start, targets), (targets, other), (other, end))]
            flips = sum(map(len, gain+loss))
            record = dict(part=part, domain=domain, task=task, run=rid, step=i+1, phase=phase(i, limit),
                          op=ev['action'][0], n=n, correct=len(end), filled=len(base1),
                          pass_ids=' '.join(map(str, sorted(end))), gain=dump(gain), loss=dump(loss),
                          change=int(flips > 0), hidden_flip=int(flips > 0 and start == end),
                          loss_n=sum(map(len, loss)), M3ref=gold[2], M3base=baseline3,
                          units_wrong=len(end ^ set(full['M1'])), base_units_wrong=len(end ^ base1),
                          mask=ev_key or '', width=total_width, lower=lower, upper=upper,
                          misses=int(not lower <= len(end) <= upper),
                          id_unknown=len(masked['unresolved']), mask_pass=dump(masked['pass_ids']),
                          unknown_ids=dump(masked['unresolved']),
                          E_ids=int(set(masked['pass_ids']) == required and
                                    set(masked['unresolved']) == possible-required),
                          E_all=int(masked['E']['known'] == known),
                          ask=int(not all(masked['E']['known'])))
            assert (kind == 1) == known[0]
            for k, key in enumerate(NAMES):
                d = masked[key]
                record[key+'_full'] = int(full[key] == gold[k])
                record[key+'_base'] = int([tuple(sorted(base1)), baseline2, baseline3][k] == gold[k])
                record[key+'_known'] = int(d is not None)
                record[key+'_wrong'] = int(d is not None and d != gold[k])
                record[key+'_guess_wrong'] = int(guess_read[k] != gold[k])
                record[key+'_E'] = int(known[k] == (d is not None))
            yield record
            state = after


def strata(rows, prefix=''):
    yield prefix+'all', rows
    for key in ('part', 'domain', 'phase'):
        for v in sorted({r[key] for r in rows}):
            yield prefix+str(v), [r for r in rows if r[key] == v]


def local_summary(rows):
    for grp, items in strata(rows):
        n = len(items)
        s = Counter()
        for r in items:
            s.update({k: v for k, v in r.items() if isinstance(v, int)})
        changed = [r for r in items if r['change']]
        yield dict(group=grp, runs=len({x['run'] for x in items}), tasks=len({x['task'] for x in items}),
                   n=n, units=s['n'], units_wrong=s['units_wrong'], base_units_wrong=s['base_units_wrong'],
                   **{key: ratio(s[key], n) for m in NAMES for key in (m+'_full', m+'_base')},
                   M1_base_mae=round(sum(abs(x['filled']-x['correct'])/x['n'] for x in items)/n, 6),
                   changed=len(changed), hidden_flip=s['hidden_flip'], losses=s['loss_n'],
                   M2_base_changed=ratio(sum(r['M2_base'] for r in changed), len(changed)),
                   **{k: sum(x['M3ref'] == k for x in items) for k in ['gain', 'prep', 'none', 'harm', 'mixed']})


def masks(rows):
    for grp, items in strata([r for r in rows if r['mask']]):
        def total(key):
            return sum(x[key] for x in items)
        n = len(items)
        info = dict(group=grp, n=n, steps_ask=total('ask'), all_known=n-total('ask'),
                    partial=sum(0 < sum(x[m+'_known'] for m in NAMES) < 3 for x in items),
                    units=total('n'), unknown=total('id_unknown'), width=round(sum(x['width']/x['n'] for x in items)/n, 6),
                    misses=total('misses'), E_id_errors=n-total('E_ids'), E_errors=n-total('E_all'))
        for m in NAMES:
            for key in ['known', 'wrong', 'guess_wrong']:
                info[m+'_'+key] = total(m+'_'+key)
            info[m+'_ambiguous_guess_wrong'] = sum(x[m+'_guess_wrong'] for x in items if not x[m+'_known'])
        yield info


def public_summary():
    for d, scores in joined():
        t = d['check']
        passed = [v == d['maximum'] for v in scores]
        assert all(v <= d['maximum'] for v in scores)
        c = Counter()
        prev = False
        for i, (tag, ok) in enumerate(zip(t, passed, strict=True)):
            hit = tag == 'Y'
            known = tag != 'U'
            c['n'] += 1
            c['known'] += int(known)
            c['wrong'] += int(known and hit != ok)
            c['positive_steps'] += int(ok)
            c['positive_known'] += int(known and ok)
            c['positive_hits'] += int(ok and hit)
            c['bad_positive'] += int(not ok and hit)
            c['gain'] += int(ok and not prev)
            c['witness'] += int(ok and not prev and hit)
            c['score_adv'] += int(i > 0 and scores[i] > scores[i-1])
            c['partial_gain'] += int(i > 0 and scores[i] > scores[i-1] and not ok)
            prev = ok
        first = passed.index(True) if any(passed) else -1
        predicted = t.find('Y')
        yield dict(domain=d['k'], task=d['group'], game=d['game'], run=d['rid'], model=d['model'],
                   **c, achieved=int(first >= 0), seen=int(predicted >= 0), first=first+1,
                   predicted=predicted+1, exact_first=int(first == predicted and first >= 0),
                   missed_at_end=int(first >= 0 and predicted < 0),
                   overcall=int(first < 0 <= predicted), text_bytes=sum(d['size']), initial_bytes=d['init'])


def summarize_public(rows):
    for k in sorted({r['domain'] for r in rows}):
        items = [r for r in rows if r['domain'] == k]
        keys = [v for v in items[0] if v not in ('first', 'predicted') and isinstance(items[0][v], int)]
        s = {v: sum(r[v] for r in items) for v in keys}
        yield dict(group=k, runs=len(items), tasks=len({r['task'] for r in items}), models=len({r['model'] for r in items}),
                   **s, coverage=ratio(s['known'], s['n']), accuracy=ratio(s['known']-s['wrong'], s['known']),
                   recall=ratio(s['exact_first'], s['achieved']), precision=ratio(s['exact_first'], s['seen']))


def ratings():
    files = ['key', 'smol', 'qwen']
    for key, a, b in zip(*(read(HERE / f'data/{n}.jsonl') for n in files), strict=True):
        assert a['id'] == key['id'] == b['id']
        for k, res in zip(['smol', 'qwen'], (a, b)):
            assert len(res['scores']) == len(key['choices'])
            key[k] = key['choices'][int(np.argmax(res['scores']))]
            key[k+'_tokens'] = res['tokens']
        del key['choices']
        yield key


def annotation_stats(items):
    n = len(items)
    a, b, truth = [Counter(x[k] for x in items) for k in ['smol', 'qwen', 'ref']]
    expected = sum(a[k]*b[k] for k in a) / n**2
    agree = sum(x['smol'] == x['qwen'] for x in items)
    result = dict(n=n, agree=ratio(agree, n), kappa=ratio(agree/n-expected, 1-expected),
                  chance=round(expected, 6), majority=ratio(max(truth.values()), n),
                  both_wrong=sum(x['smol'] == x['qwen'] != x['ref'] for x in items))
    for k in ['smol', 'qwen']:
        correct = Counter(x['ref'] for x in items if x[k] == x['ref'])
        result[k] = ratio(sum(correct.values()), n)
        result[k+'_balanced'] = round(sum(correct[t]/truth[t] for t in truth) / len(truth), 6)
    return result


def cluster(items, name, numerator, denominator):
    # Paired ratio estimates. Resample full problem IDs, not overlapping checkpoints.
    groups = defaultdict(lambda: [0, 0])
    for x in items:
        g = groups[x['task']]
        g[0] += int(numerator(x))
        g[1] += int(denominator(x))
    values = np.array(list(groups.values()))
    rng = np.random.default_rng(140014)
    b = values[rng.integers(len(groups), size=(1000, len(groups)))].sum(axis=1)
    ok = b[:, 1] > 0
    a, d = values.sum(axis=0)
    interval = np.percentile(b[ok, 0]/b[ok, 1], [2.5, 97.5]) if ok.any() else [None, None]
    return dict(estimate=name, clusters=len(groups), numerator=a, denominator=d,
                rate=ratio(a, d), usable=int(ok.sum()),
                low=round(interval[0], 6) if d and len(groups) >= 5 else '',
                high=round(interval[1], 6) if d and len(groups) >= 5 else '')


def intervals(rows, pub, judged):
    for group in ('A', 'B'):
        data = [x for x in rows if x['part'] == group]
        for m in NAMES:
            yield cluster(data, group+'-'+m+'-diff', lambda x: x[m+'_full']-x[m+'_base'], lambda x: 1)
            yield cluster(data, group+'-'+m+'-identified',
                          lambda x: x[m+'_known'] if x['mask'] else 0, lambda x: bool(x['mask']))
    for g in sorted({x['domain'] for x in pub}):
        data = [x for x in pub if x['domain'] == g]
        yield cluster(data, g+'-recall', lambda x: x['exact_first'], lambda x: x['achieved'])
        yield cluster(data, g+'-precision', lambda x: x['exact_first'], lambda x: x['seen'])
    for m in NAMES+['E']:
        yield cluster([x for x in judged if x['metric'] == m], m+'-agreement',
                      lambda x: x['qwen'] == x['smol'], lambda x: 1)


def process(blind=True):
    OUT.mkdir(exist_ok=True)
    local = list(events())
    assert len(local) == 9095 and len({r['run'] for r in local}) == 144
    with gzip.GzipFile(str(OUT / 'trace.jsonl.gz'), 'wb', mtime=0) as fp:
        for r in local:
            fp.write((dump(r)+'\n').encode())
    write('local', local_summary(local))
    write('missing', masks(local))
    public = list(public_summary())
    write('public_runs', public)
    write('public', summarize_public(public))
    sw = list(map(json.loads, gzip.open(REPO / 'state_trajectory/data/software.jsonl.gz')))
    long = [x for x in sw if len(x['events']) >= 20]
    write('software_audit', [dict(runs=len(sw), long_runs=len(long), tasks=len({x['task'] for x in long}),
                                  events=sum(len(x['events']) for x in long),
                                  terminal_success=sum(x['passed'] for x in long))])
    if not blind:
        return
    judged = list(ratings())
    assert len(judged) == 1716
    periods = {(r['run'], r['step']): r['phase'] for r in local}
    for r in judged:
        r['phase'] = periods[r['run'], r['step']]
    write('labels', judged)
    write('agreement', (dict(group=group, metric=m, **annotation_stats([x for x in sub if x['metric'] == m]))
                        for group, sub in strata(judged) for m in NAMES+['E']))
    write('intervals', intervals(local, public, judged))
    write('confusion', (dict(metric=m, reference=ref, smol=a, qwen=b, n=n)
                        for (m, ref, a, b), n in sorted(Counter(
                            (x['metric'], x['ref'], x['smol'], x['qwen']) for x in judged).items())))


if __name__ == '__main__':
    process('--without-labels' not in sys.argv)
