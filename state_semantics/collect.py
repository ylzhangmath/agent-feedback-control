"""Extract observable prefix features BEFORE joining adjudicated step labels and references.
No executed code, user content, tool arguments, secrets, or reasoning are published.
"""
import ast
import collections
import csv
import json
import math
import re
import sys
from pathlib import Path
import base
from base import BASE, compact, identifier, load, save
from lexicon import NAMES, READ, infer, chunks, variant, normalize

APPS = ['bfcl', 'tau2', 'gaia_dev', 'hotpotqa']
ERR = re.compile(r'\berror\b|not found|failed|unauthori[sz]ed|not allowed|no results|does not exist|invalid |unable to|cannot |could not|not available|unsuccessful|traceback|no matches', re.I)
TRIVIAL = set('none null true false result content status tool query user details error data list name value action items response success message type number string search page title from with than that they them this what there please have would could when your next then information result name server first last after which before through these'.split())


def words(s):
    return set(re.findall(r'[a-z0-9_]{3,}', str(s).lower())) - TRIVIAL


def frac(a, b):
    return round(len(a & b)/max(1, len(a)), 5)


def parse_args(raw):
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None


def reference(r, kind):
    gold = r['ground_truth']
    if kind == 'bfcl':
        for i, group in enumerate(gold):
            for x in group:
                name = x.split('(')[0]
                try:
                    node = ast.parse(x, mode='eval').body
                    kw = {k.arg: ast.literal_eval(k.value) for k in node.keywords} if not node.args else None
                except (SyntaxError, AttributeError, ValueError, TypeError):
                    kw = None
                yield i, name, kw
    elif kind == 'tau2':
        for a in gold.get('actions') or []:
            if a.get('requestor') == 'assistant':
                yield 0, a['name'], a['arguments']


def observe(r, kind):
    """Only current user text, function name, arguments, tool reply and past summaries.
    Never read assistant content; it can contain unobserved private reasoning.
    """
    messages = r['messages']
    goals, items = [], []
    seen_calls, seen_obs, seen_words, visited = set(), set(), set(), set()
    past_out, last = set(), None
    pos = 0
    for i, m in enumerate(messages):
        if m['role'] == 'user':
            goals.append(str(m['content']))
        if m['role'] != 'assistant':
            continue
        pos += 1
        calls = m.get('tool_calls') or []
        if len(calls) != 1 or i+1 >= len(messages):
            continue
        reply = messages[i+1]
        c = calls[0]
        if reply['role'] != 'tool' or not c.get('id') or c['id'] != reply.get('tool_call_id'):
            continue
        name = c['function']['name']
        args = parse_args(c['function']['arguments'])
        target = '\n'.join(goals[-1:] if kind == 'bfcl' else goals)
        value = str(reply['content'])
        out = normalize(value)
        token = name+' '+compact(args)
        key = NAMES.get(name)
        tags = infer(target)
        read = name in READ
        bad = bool(ERR.search(out[:480]))
        empty = out in ('', 'none', 'null', '[]', '{}')
        gi, ai, oi = words(target), words(compact(args)), words(value[:4096])
        new = oi - seen_words
        nwords = words(re.sub(r'(?<!^)(?=[A-Z])', ' ', name).replace('_', ' '))
        # Compact features never contain answer labels or references.
        now = [int(bad), int(empty), int(args is None), int(read), int(bool(key)),
               round(math.log1p(len(out)), 4), round(math.log1p(len(compact(args))), 4)]
        linked = [int(key in tags), frac(nwords, gi), frac(ai, gi), frac(gi, oi), frac(ai, oi),
                  int(token in seen_calls), int(out in seen_obs), int(last == token), int(name in visited),
                  frac(oi, new), frac(ai, past_out), int(not new), min(pos, 40)/40, min(len(goals), 10)/10]
        # A post-hoc usage witness is constructed in a separate pass. Values echoed in
        # the user's words, prior output, or current input do not establish new evidence.
        raw = set(re.findall(r'[a-z0-9_]{5,}', out)) - TRIVIAL - gi - ai - seen_words
        items.append(dict(i=i, pos=pos, turn=len(goals)-1 if kind == 'bfcl' else 0,
                          op=name, args=args, terms=ai, fresh=raw, key=key, read=read,
                          now=now, context=linked, fit=key in tags, request=token))
        seen_calls.add(token)
        seen_obs.add(out)
        seen_words.update(oi)
        visited.add(name)
        past_out = oi
        last = token
    return goals, items


def scored(r, kind, rows, refs):
    labels = r['step_labels']
    matched = set()
    for i, e in enumerate(rows):
        tag = int(labels[str(e['i'])])
        assert tag in (-1, 0, 1)
        match = next((j for j, (t, n, kw) in enumerate(refs)
                      if t == e['turn'] and n == e['op'] and kw is not None and kw == e['args'] and j not in matched), None)
        later = any(s['pos']-e['pos'] <= 5 and int(labels[str(s['i'])]) == 1
                    and bool(e['fresh'] & s['terms']) for s in rows[i+1:])
        if tag == -1:
            fine = 'error'
        elif tag == 0:
            fine = 'neutral' if e['read'] else 'other'
        elif e['key'] and match is not None and not e['now'][0]:
            fine = 'progress'
            matched.add(match)
        elif e['read'] and later:
            fine = 'prep'
        else:
            fine = 'other'
        yield dict(i=e['i'], pos=e['pos'], now=e['now'], context=e['context'], label=tag, fine=fine)


def apb(folder):
    out, goals = [], []
    rewrites = {int(row['query']): row for row in csv.DictReader((BASE/'reword.tsv').open(), delimiter='\t')}
    done = set()
    for kind in APPS:
        for ix, r in enumerate(load(folder, kind)):
            n = len(r['step_labels'])
            if n < 10:
                continue
            task = kind+str(r['query_index'])
            group = r['data_source'] if kind == 'tau2' else kind
            rid = kind + '-' + str(ix)
            users, steps = observe(r, kind)
            refs = list(reference(r, kind))
            out.append(dict(rid=rid, task=task, group=group, n=n, family=kind,
                            steps=list(scored(r, kind, steps, refs))))
            if kind not in ('bfcl', 'tau2'):
                continue
            if kind == 'tau2':
                users = ['\n'.join(users)]
            for t, user in enumerate(users):
                if kind == 'bfcl' and t >= len(r['ground_truth']):
                    continue
                values = [a for turn, a, _ in refs if turn == t]
                types = [NAMES[name] for name in values if name in NAMES]
                key = (task, t, identifier(normalize(user)))
                if key in done:
                    continue
                done.add(key)
                alt = rewrites[r['query_index']] if kind == 'bfcl' and not t else None
                goals.append(dict(key=identifier(key), task=task, group=group, family=kind, turn=t,
                    ref=sorted(set(types)), effects=len(types), raw_calls=len(values),
                    guess=sorted(infer(user)), perturb=sorted(infer(variant(user))),
                    sentences=len(chunks(user)), alt_sentences=len(chunks(variant(user))),
                    rewrite=sorted(infer(alt['reword'])) if alt else None,
                    author=sorted(set(alt['author_effects'].split())-{'-'}) if alt else None))
    save('steps', out)
    save('requests', goals)


FILE = re.compile(r'(?<![\w.-])([a-z0-9_][\w.-]*\.(?:html|css|js|jsx|ts|tsx|py|md|txt|json|csv|pdf|java|cpp|yaml|yml|png|xlsx|sql)|makefile)\b', re.I)


def agency(folder):
    for row in load(folder, 'v2'):
        for k in range(1, int(row['subtask_count'])+1):
            body = row.get('subtask'+str(k)) or ''
            m = re.search(r'^\s*Query:\s*(.*?)\s*Deliverables:\s*(.*?)\s*Rubric:', body, re.I|re.S)
            def files(text):
                return sorted({identifier(x.casefold()) for x in FILE.findall(text)})
            yield dict(group=row['category'], task=row['category']+str(row['scenario_id']),
                       sub=k, parsed=int(bool(m)), ref=files(m[2]) if m else [],
                       guess=files(m[1]) if m else [], perturb=files(variant(m[1])) if m else [])


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    apb(folder)
    save('agency', agency(folder))
    for key in ['steps', 'requests', 'agency']:
        print(key, len(base.read(key)))
