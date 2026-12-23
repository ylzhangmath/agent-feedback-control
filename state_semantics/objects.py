"""ALFWorld object slot reconstruction. The monitor never receives game IDs or scores."""
import json
import re
import sys
from pathlib import Path
import hashlib
from base import save, identifier
from lexicon import normalize, variant

SHA = 'd9cb387f2a9addc562dfab2a84f3551ee41d706e62523883be865c1dc88547fe'
GOAL = re.compile(r'(?:(clean|heat|cool) (?:some|a|an) (\w+) and put it|put (some|a|an|two) (?:(clean|hot|cool|heated|cooled|cleaned) )?(\w+)) (?:on|in|in/on) (?:the )?(\w+)\.?')
OBS = re.compile(r'you (pick up|move|clean|heat|cool) the (\w+ \d+) (?:from|to|using) the (\w+ \d+)\.')
EXPECTED = {'AndPlaceSimple': (1, ''), 'TwoObjAndPlace': (2, ''), 'HeatThenPlaceInRecep': (1, 'heat'),
            'CoolThenPlaceInRecep': (1, 'cool'), 'CleanThenPlaceInRecep': (1, 'clean')}


def compile_goal(text):
    m = GOAL.fullmatch(normalize(text))
    if not m:
        return None
    process, thing, count, attribute, obj, dest = m.groups()
    prop = process or attribute or ''
    prop = dict(hot='heat', heated='heat', cooled='cool', cleaned='clean').get(prop, prop)
    return (2 if count == 'two' else 1, prop, thing or obj, dest)


def monitor(contract, turns):
    n, prop, obj, dest = contract
    placed, props, pending = set(), {}, {}
    action_codes, counts, simpler = [], [], []
    candidates = []
    last = None
    loose = set()
    for step, (a, o) in enumerate(zip(turns[1::2], turns[2::2]), 1):
        text = normalize(o['content']).split('\n')[0]
        cmd = normalize(a['content'])
        hit = OBS.match(text)
        code = '.'
        if hit:
            op, key, where = hit.groups()
            target = key.split()[0] == obj
            if op == 'pick up':
                code = 'L' if key in placed else 'p' if target else 'x'
                placed.discard(key)
                loose.discard(key)
                pending[key] = []
            elif op == 'move':
                if target and where.split()[0] == dest:
                    loose.add(key)
                    if not prop or prop in props.get(key, set()):
                        if key not in placed:
                            code = 'G'
                            for ix in pending.get(key, []):
                                candidates[ix][2] = step
                        placed.add(key)
                pending[key] = []
            else:
                flags = props.setdefault(key, set())
                code = 'p' if target and prop == op and op not in flags else 'x'
                if op in ('heat', 'cool'):
                    flags.difference_update(('heat', 'cool'))
                flags.add(op)
            if op != 'move':
                candidates.append([step, code, 0])
                pending.setdefault(key, []).append(len(candidates)-1)
        elif text.startswith('nothing happens'):
            code = 'R' if (cmd, text) == last else 'F'
        last = cmd, text
        action_codes.append(code)
        counts.append(min(n, len(placed)))
        simpler.append(min(n, len(loose)))
    # Later realized same-object use is a retrospective validation trace, not a feature.
    return dict(codes=''.join(action_codes), slots=''.join(map(str, counts)),
                plain=''.join(map(str, simpler)), candidates=candidates)


def extract(path):
    import pyarrow.parquet as pq
    with path.open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == SHA
    seen = set()
    fields = ['game', 'turns', 'seed', 'total_steps', 'transcript_id', 'max_score']
    for block in pq.ParquetFile(path).iter_batches(32, columns=fields):
        for r in block.to_pylist():
            if r['transcript_id'] in seen:
                continue
            seen.add(r['transcript_id'])
            if r['total_steps'] < 20 or 'Pick' not in r['game']:
                continue
            z = json.loads(r['turns'])
            assert len(z) == 2*r['total_steps'] + 1 and r['max_score'] == 1
            text = z[0]['content'].split('Your task is to: ')[-1].strip()
            contract = compile_goal(text)
            trace = monitor(contract, z) if contract else {}
            # Independent benchmark family checks the count & required transformation only.
            kind = r['game'].split('Pick')[1].replace('Unseen', '').replace('Seen', '')
            expected, required = EXPECTED[kind]
            result = [int(o['score_at_step'] == 1) for o in z[2::2]]
            assert not any(result[:-1])
            yield dict(rid=identifier(r['transcript_id']), task=identifier([r['game'], r['seed']]),
                       group=kind, split='unseen' if r['game'].endswith('Unseen') else 'seen',
                       goal=identifier(normalize(text)), n=len(result), ref=expected, need=required,
                       clauses=1+normalize(text).count(' and '), estimate=contract[0] if contract else 0,
                       prop=contract[1] if contract else None, stable=compile_goal(variant(text)) == contract,
                       success=result[-1], **trace)


if __name__ == '__main__':
    save('objects', extract(Path(sys.argv[1])))
