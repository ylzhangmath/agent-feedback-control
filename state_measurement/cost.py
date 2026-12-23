"""Machine-dependent descriptive timings. No scoring, disk or network inside the update loop."""
import json
import time
import numpy as np
from frames import projects, initial, advance, dump, hidden_key, redact
from readout14 import interpret
from evaluate import OUT, write


def packed(obj):
    return dump(obj).encode()


def sizes():
    groups = {}
    for part, domain, task, rid, limit, catalog, stream, refs in projects():
        state = initial(catalog)
        for j, event in enumerate(stream, 1):
            nxt, out = interpret(catalog, state, event)
            env = dict(run=rid, step=j, receipt=event)
            mask = hidden_key(event)
            summary = dict(run=rid, step=j, state=nxt)
            point = dict(source=rid, step=j, result=out)
            row = (len(packed(catalog)) if j == 1 else 0, len(packed(env)), len(packed(summary)),
                   len(packed(point)), catalog, state, event, bool(mask))
            for k in (part, domain, 'all'):
                groups.setdefault(k, []).append(row)
            state = nxt
    return groups


def bench(items):
    builds, inputs, states, outputs = [[row[i] for row in items] for i in range(4)]
    times = {x: [] for x in ['decode', 'update', 'encode', 'uncertain', 'recover']}
    for i, (_, _, _, _, catalog, state, event, hidden) in enumerate(items):
        msg = packed(dict(receipt=event, run='anonymous.0', step=i))
        start = time.perf_counter_ns()
        obs = json.loads(msg)
        t1 = time.perf_counter_ns()
        after, full = interpret(catalog, state, obs['receipt'])
        t2 = time.perf_counter_ns()
        packed([after, full])
        t3 = time.perf_counter_ns()
        times['decode'].append(t1-start)
        times['update'].append(t2-t1)
        times['encode'].append(t3-t2)
        if hidden:
            partial = redact(event)
            t4 = time.perf_counter_ns()
            interpret(catalog, state, partial)
            t5 = time.perf_counter_ns()
            interpret(catalog, state, event)
            t6 = time.perf_counter_ns()
            times['uncertain'].append(t5-t4)
            times['recover'].append(t6-t5)
    def p(x, q):
        return round(float(np.percentile(x, q)), 3)
    row = dict(steps=len(items), setup_B=p([b for b in builds if b], 50), input_B=p(inputs, 50),
               state_B=p(states, 50), state_p95_B=p(states, 95), output_B=p(outputs, 50))
    for k, a in times.items():
        for q in (50, 95):
            row[f'{k}_p{q}_us'] = p(np.array(a)/1e3, q)
    return row


if __name__ == '__main__':
    groups = sizes()
    bench(groups['all'][:150])
    OUT.mkdir(exist_ok=True)
    write('timing', (dict(group=k, **bench(items)) for k, items in groups.items()))
