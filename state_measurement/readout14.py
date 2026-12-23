"""Common updater. Inputs limited to catalog, prior state and (possibly incomplete) event."""
from frames import advance, hidden_key


def accepted(setup, state, filled=False):
    flags = [v is not None if filled else v == g for v, g in zip(state['x'], state['g'])]
    return {i for i, req in enumerate(setup['needs']) if all(flags[k] for k in req)}


def delta(a, b):
    return tuple(sorted(b - a)), tuple(sorted(a - b))


def evaluate(setup, prior, event):
    start = accepted(setup, prior)
    current = {**prior, 'g': event['goal'] or prior['g']}
    goal = accepted(setup, current) if event['goal'] else start
    op, j, value = event['action']
    x = prior['x'].copy()
    if event['peer']:
        _, k, v = event['peer']
        x[k] = v
    middle = accepted(setup, {**current, 'x': x}) if event['peer'] else goal
    state = advance(prior, event)
    end = accepted(setup, state)
    wrong = op in ('set', 'write', 'reopen') and state['x'][j] != state['g'][j]
    new = bool(end - middle)
    losing = bool(middle - end) or wrong
    if new and losing:
        tag = 'mixed'
    elif new:
        tag = 'gain'
    elif losing:
        tag = 'harm'
    elif (state['seen'] != prior['seen'] or (x[j] != state['x'][j] and not wrong)):
        tag = 'prep'
    else:
        tag = 'none'
    return state, (tuple(sorted(end)), (delta(start, goal), delta(goal, middle), delta(middle, end)), tag)


def interpret(setup, state, event):
    key = hidden_key(event)
    missing = key and event[key][-1] == '?'
    if missing:
        variants = [{**event, key: event[key][:2] + [v]} for v in setup['legal'][event[key][1]]]
    else:
        variants = [event]
    results = [evaluate(setup, state, ev) for ev in variants]
    answers = [z for _, z in results]
    sets = [set(z[0]) for z in answers]
    yes, maybe = set.intersection(*sets), set.union(*sets)
    fields = [col[0] if len(set(col)) == 1 else None for col in zip(*answers)]
    return (None if missing else results[0][0]), dict(
        M1=fields[0], M2=fields[1], M3=fields[2],
        pass_ids=sorted(yes), unresolved=sorted(maybe - yes),
        bounds=[min(map(len, sets)), max(map(len, sets))],
        E=dict(known=[q is not None for q in fields],
               absent=key if missing else None, possibilities=len(answers)))
