"""Offline verification including a post-hoc reconstruction of answers from the rendered blind text."""
import ast
import re
import tempfile
from pathlib import Path
from collections import Counter
import evaluate as ev
import supplement as extra
from frames import read, HERE, initial, projects, redact, hidden_key
from readout14 import interpret
from cards import generate, QUESTIONS
from annotate import rotate


def parse_blind(text):
    missing = int(re.search('Other missing inputs: ([0-9]+)', text)[1])
    initial, target, next_target, peer, action, confirmed = re.search(
        r'Start: field (\S+), target (\S+)\. Next target: (\S+)\. Peer: (.*?)\. Then worker: (.*?)\. '
        r'This target was confirmed earlier: (\w+)\.', text).groups()
    question = text.splitlines()[2]
    m = next(k for k, value in QUESTIONS.items() if value[0] == question)
    options = [s[3:] for s in text.splitlines()[3:]]
    values = ast.literal_eval(re.search(r'Possible writes: (\[.*?\])', text)[1])
    def passes(v, req):
        return not missing and v == req
    def reconstruct(v):
        other = peer.replace('?', v).split()[-1] if peer.startswith('write ') else initial
        effect = action.replace('?', v).split()[-1] if action.startswith('write ') else other
        if action.startswith('remove'):
            effect = 'None'
        ok = [passes(initial, target), passes(initial, next_target), passes(other, next_target),
              passes(effect, next_target)]
        flips = [k for k, a, b in zip(['goal', 'peer', 'worker'], ok, ok[1:]) if a != b]
        if ok[-1] and not ok[-2]:
            tag = 'gain'
        elif action.startswith('remove') or (action.startswith('write') and effect != next_target):
            tag = 'harm'
        elif other != effect or (action.startswith('confirm') and confirmed == 'False'):
            tag = 'prep'
        else:
            tag = 'none'
        return {'M1': 'yes' if ok[-1] else 'no', 'M2': 'many' if len(flips)>1 else (flips or ['none'])[0], 'M3': tag}
    answers = [reconstruct(str(x)) for x in values]
    if m == 'E':
        ref = 'yes' if len({r['M1'] for r in answers}) == 1 else 'no'
    else:
        ref = answers[0][m]
    return m, ref, options.index(QUESTIONS[m][1][ref])


def methods():
    data = HERE / 'data'
    original = sorted(generate(), key=lambda pair: pair[0]['id'])
    for (c, a), blind, key in zip(original, read(data / 'blind.jsonl'), read(data / 'key.jsonl'), strict=True):
        assert c == blind and a == key
        for item in (blind, rotate(blind)):
            metric, answer, i = parse_blind(item['text'])
            assert (metric, answer) == (a['metric'], a['ref']), (a, answer)
            assert key['choices'][(i + int(item != blind)) % item['count']] == answer
    print(len(original), 'blind prompts and their rotations recovered from card text')
    traces = list(ev.events())
    assert Counter(r['part'] for r in traces) == {'A': 7367, 'B': 1728}
    for r in traces:
        assert r['E_all'] and r['E_ids'] and not r['misses']
        assert all(r[k+'_full'] and not r[k+'_wrong'] for k in ev.NAMES)
        assert r['width'] == r['id_unknown']
    restored = 0
    for _, _, _, _, _, setup, stream, _ in projects():
        state = initial(setup)
        for event in stream:
            nxt, complete = interpret(setup, state, event)
            key = hidden_key(event)
            if key:
                redacted = redact(event)
                assert redacted[key][2] == '?'
                assert interpret(setup, state, redacted)[0] is None
                redacted[key][2] = event[key][2]
                assert interpret(setup, state, redacted) == (nxt, complete)
                restored += 1
            state = nxt
    assert restored == 5356
    print('complete', len(traces), 'masked and restored', restored)


def reproduce():
    frozen = HERE / 'results'
    with tempfile.TemporaryDirectory() as temp:
        ev.OUT = Path(temp)
        ev.process()
        ev.write('rotation', extra.position())
        ev.write('sw_proxies', extra.software())
        ev.write('cost_by_metric', extra.consumption())
        names = sorted(p.name for p in frozen.iterdir() if p.name != 'timing.csv')
        assert sorted(p.name for p in ev.OUT.iterdir()) == names
        for name in names:
            if name.endswith('.gz'):
                import gzip
                assert gzip.open(ev.OUT / name).read() == gzip.open(frozen / name).read(), name
            else:
                assert (ev.OUT / name).read_bytes() == (frozen / name).read_bytes(), name
    print('matched', len(names), 'tables or derived traces excluding hardware timing')


if __name__ == '__main__':
    methods()
    reproduce()
