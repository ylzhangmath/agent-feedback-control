"""Frozen decisions -> checkable event streams. No action is executed outside the fixed simulators."""
import sys
import json
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
before_paths = sys.path.copy()
sys.path[:0] = [str(REPO / k) for k in ['state_trajectory', 'state_versioned']]
import work
import sources
import workspace as ver
sys.path[:] = before_paths


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def read(path):
    with open(path, encoding='utf-8') as f:
        for line in f:
            yield json.loads(line)


def initial(setup):
    return dict(x=[None] * len(setup['g']), g=setup['g'], seen=[])


def projects():
    for r in read(REPO / 'state_trajectory' / 'executions.jsonl'):
        kind, num = r['key'].split('-')
        w = work.Workspace(kind, int(num), r['run'])
        # The adapter provides a contract and legal domain, not the workspace verdict.
        req = []
        for i, (_, deps, _, _) in enumerate(w.nodes):
            req.append({i}.union(*(req[j] for j in deps)))
        setup = dict(g=[a[-1][0] for a in w.nodes], legal=[a[-1] for a in w.nodes],
                     needs=[sorted(req[m]) for m in w.marks])
        events, refs = [], []
        old = set()
        for i, rec in enumerate(r['log']):
            _, _, _, _, ix, choice, feedback, after = rec
            assert choice == list(w.menu()[ix]) and digest(w.prompt()) == rec[0]
            op, j, alt = choice
            v = w.nodes[j][3][alt] if op == 'set' else None
            before = w.snapshot()
            assert w.step(choice) == feedback and work.sha(w.snapshot()) == after
            event = dict(goal=None, peer=None, action=[op, j, v])
            # An independent export check for each possible (hidden) value.
            variants = []
            for candidate in setup['legal'][j] if op == 'set' else [v]:
                snap = w.snapshot()
                if op == 'set':
                    snap[0][j] = candidate
                hits = work.assess(w, snap)
                if hits - old:
                    tag = 'gain'
                elif old - hits or op == 'reopen' or (op == 'set' and candidate != w.nodes[j][3][0]):
                    tag = 'harm'
                elif (op == 'consult' and j not in before[1]) or (op == 'set' and before[0][j] != candidate):
                    tag = 'prep'
                else:
                    tag = 'none'
                variants.append(([old, old, old, hits], tag))
            events.append(event)
            refs.append((alt if op == 'set' else 0, variants))
            old = variants[refs[-1][0]][0][-1]
        assert r['export'] == w.snapshot()
        yield ('A', kind, r['key'], r['key'] + '.' + str(r['run']), w.limit, setup, events, refs)

    topics = {t['key']: t for t in ver.topics()}
    for r in read(REPO / 'state_versioned/data/live.jsonl'):
        t = topics.pop(r['key'])
        setup = dict(g=t['bits'], legal=[list(range(4))] * 8, needs=[[i] for i in range(8)])
        x, g, history, cert, events, refs = [-1] * 8, t['bits'], [], set(), [], []
        for log in r['events']:
            pre = set(ver.passed(t, x, g))
            if log['edit']:
                history.append(log['edit'])
            target = ver.resolve(t, history)
            changed = set(ver.passed(t, x, target))
            op, j, mode = log['action']
            b = log['peer']
            e = dict(goal=target if target != g else None, peer=b, action=log['action'])
            # Mask a peer write first. If none, mask the worker write. Never the prior state.
            hidden = b[2] if b else (mode if op == 'write' else None)
            variants = []
            for candidate in range(4) if hidden is not None else [None]:
                x2 = x.copy()
                if b:
                    x2[b[1]] = candidate
                middle = set(ver.passed(t, x2, target))
                z = mode if b or op != 'write' else candidate
                if op == 'write':
                    x2[j] = z
                end = set(ver.passed(t, x2, target))
                if end - middle:
                    tag = 'gain'
                elif middle - end or (op == 'write' and j not in end):
                    tag = 'harm'
                elif op == 'prepare' and z == target[j] and (j, z) not in cert:
                    tag = 'prep'
                else:
                    tag = 'none'
                variants.append(([pre, changed, middle, end], tag))
            refs.append((hidden or 0, variants))
            assert sorted(variants[hidden or 0][0][-1]) == log['accepted']
            g = target
            if b:
                x[b[1]] = b[2]
            if op == 'write':
                x[j] = mode
            else:
                assert op == 'prepare'
                cert.add((j, mode))
            events.append(e)
        yield ('B', ver.DOM[t['d']], t['key'], t['key'], ver.T, setup, events, refs)
    assert not topics


def hidden_key(event):
    if event['peer']:
        return 'peer'
    if event['action'][0] in ('set', 'write'):
        return 'action'
    return None


def redact(event):
    key = hidden_key(event)
    if not key:
        return event
    return {**event, key: event[key][:2] + ['?']}


def advance(state, event):
    x = state['x'].copy()
    g = event['goal'] or state['g']
    seen = state['seen'].copy()
    if event['peer']:
        x[event['peer'][1]] = event['peer'][2]
    op, j, v = event['action']
    if op in ('set', 'write', 'reopen'):
        x[j] = v
    if op in ('consult', 'prepare') and [j, g[j]] not in seen:
        seen.append([j, g[j]])
    return dict(g=g, x=x, seen=seen)


def phase(i, limit):
    return min(2, 3 * i // limit)
