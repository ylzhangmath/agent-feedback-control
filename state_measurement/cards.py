"""Blinded, compact predicate questions. The label key is never passed to either classifier."""
from frames import HERE, projects, initial, advance, redact, dump, digest, phase
import random

OUT = HERE / 'data'
QUESTIONS = {
    'M1': ('Does the milestone pass AFTER the worker action?', {'yes': 'yes', 'no': 'no'}),
    'M2': ('Whose stage changed the pass/fail status of this milestone? Count each flip, even if later reversed.',
           {'none': 'no change', 'goal': 'target update only', 'peer': 'peer only',
            'worker': 'worker only', 'many': 'several stages'}),
    'M3': ('Classify the WORKER action only. A wrong write or removal is harmful. A first confirmation or correct new component without milestone gain is preparation. A new pass is progress.',
           {'gain': 'progress', 'prep': 'preparation', 'harm': 'harmful', 'none': 'no new contribution'}),
    'E': ('Given only this record, is the FINAL pass/fail status of this milestone determined? A hidden write can take ANY listed value.',
          {'yes': 'determined', 'no': 'uncertain'}),
}
SYSTEM = 'Classify the record as written. Select one answer. Reply with one capital letter only.'


def facts(setup, state, event, unit):
    op, j, val = event['action']
    # All non-focal components of an A milestone are constant throughout this event.
    # B milestones have a single field. Only on-target peer writes can affect it.
    others = [k for k in setup['needs'][unit] if k != j]
    old = state['g'][j]
    new = (event['goal'] or state['g'])[j]
    initial = state['x'][j]
    peer = event['peer']
    p = 'no write here' if not peer or peer[1] != j else 'write ' + str(peer[2])
    blocked = sum(state['x'][k] != state['g'][k] for k in others)
    action = {'reopen': 'remove current field', 'set': 'write ' + str(val),
              'write': 'write ' + str(val), 'prepare': 'confirm current target',
              'consult': 'confirm current target'}.get(op, 'navigate or review without changing any field')
    return (f'Milestone passes iff the field equals its target AND no other required inputs are missing. '
            f'Other missing inputs: {blocked} (constant).\n'
            f'Start: field {initial}, target {old}. Next target: {new}. '
            f'Peer: {p}. Then worker: {action}. '
            f'This target was confirmed earlier: {[j, new] in state["seen"]}. '
            f'Possible writes: {setup["legal"][j]}. None=empty. ?=hidden.')


def generate():
    for family, domain, task, rid, cap, setup, events, refs in projects():
        state = initial(setup)
        selected = {min((i for i in range(len(events)) if phase(i, cap) == p),
                        key=lambda i: digest([14, rid, i]), default=-1) for p in range(3)}
        for i, ev in enumerate(events):
            if i in selected:
                j = ev['action'][1]
                u = next(k for k, need in enumerate(setup['needs']) if j in need)
                pos, possibilities = refs[i]
                stages, tag = possibilities[pos]
                changes = [name for name, a, b in zip(('goal', 'peer', 'worker'), stages, stages[1:])
                           if u in a ^ b]
                labels = {'M1': 'yes' if u in stages[-1] else 'no',
                          'M2': 'many' if len(changes) > 1 else (changes or ['none'])[0],
                          'M3': tag,
                          'E': 'yes' if len({u in x[-1] for x, _ in possibilities}) == 1 else 'no'}
                for metric, (question, options) in QUESTIONS.items():
                    card_id = digest([rid, i, metric])[:16]
                    keys = list(options)
                    random.Random(card_id).shuffle(keys)
                    body = facts(setup, state, redact(ev) if metric == 'E' else ev, u)
                    prompt = body + '\n' + question + '\n' + '\n'.join(
                        f'{a}. {options[k]}' for a, k in zip('ABCDE', keys))
                    card = dict(id=card_id, text=prompt, count=len(keys))
                    answer = dict(id=card_id, part=family, domain=domain, task=task, run=rid,
                                  step=i+1, metric=metric, unit=u, choices=keys, ref=labels[metric])
                    yield card, answer
            state = advance(state, ev)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    rows = sorted(generate(), key=lambda pair: pair[0]['id'])
    assert len(set(c['id'] for c, _ in rows)) == len(rows)
    for idx, file in enumerate(['blind', 'key']):
        (OUT / (file + '.jsonl')).write_text(''.join(dump(pair[idx]) + '\n' for pair in rows))
    print(len(rows), 'questions')
