"""Sequential proxy for delivery and knowledge changes. Does not import annotation tables."""
import collections
import json
import math
import re
import sys
from pathlib import Path
from shared import PREV, sig, dump, save

sys.path.insert(0, str(PREV))
import base as source
from lexicon import NAMES, READ, infer, normalize
from collect import ERR, words, parse_args
sys.path.pop(0)

KINDS = ('bfcl', 'tau2', 'gaia_dev', 'hotpotqa')
SKIP = re.compile(r'^(timestamp|updated_at|request_id|session_id|trace_id|latency|token_usage|token|password|secret|access_token|api_key|authorization)$')
NEG = re.compile(r'\b(not found|does not exist|no results|not available|not allowed|insufficient|no such|not eligible|not supported|unknown)\b', re.I)
IDS = ('reservation_id', 'order_id', 'product_id', 'booking_id', 'ticket_id', 'line_id',
       'message_id', 'device_id', 'file_name', 'dir_name', 'path', 'url', 'user_id', 'id')


def stable(obj):
    if isinstance(obj, dict):
        return {k:stable(v) for k,v in obj.items() if not SKIP.match(k.casefold())}
    if isinstance(obj, list):
        return [stable(x) for x in obj]
    return normalize(str(obj))


def identity(obj):
    if isinstance(obj, dict):
        for k in IDS:
            if obj.get(k) and not isinstance(obj[k], (dict, list)):
                return sig((k,obj[k]))
    return None


def fields(value, query):
    """Map a field to a *set* of observations, so list ordering is not a fact."""
    facts = collections.defaultdict(set)
    def visit(node, path, subject):
        if isinstance(node, dict):
            subject = identity(node) or subject
            for k,v in node.items():
                visit(v, path+(k.casefold(),), subject)
        elif isinstance(node, list):
            for v in node[:80]:
                visit(v, path, subject)
        else:
            text = str(node)
            if len(text) > 120 or not path:
                # Text fragments are weak evidence. Never interpret absence as retraction.
                for clause in re.split(r'[.!?;|]\s+|\s{2,}', text[:4096]):
                    toks = words(clause)
                    if toks:
                        facts[('text', sig(sorted(toks)))].add(sig(sorted(toks)))
            elif text not in ('', 'none', 'null'):
                facts[('field', sig((subject, path)))].add(sig(text))
    visit(value, (), query)
    return {k: tuple(sorted(v)) for k,v in facts.items()}


class Tracker:
    def __init__(self):
        self.facts = {}
        self.effects = {}
        self.failed = set()
        self.evidence = set()

    def size(self):
        # Compact digest representation, not the heap size or an auditable source log.
        return len(dump([sorted(self.facts.items()), sorted(self.effects.items()),
                         sorted(self.failed), sorted(self.evidence)]).encode())

    def step(self, goal, name, args, raw):
        obj = parse_args(raw)
        payload = stable(obj if isinstance(obj,(dict,list)) else raw)
        request = stable(args)
        query = sig([name, request])
        out = normalize(str(raw))
        val = sig(payload)
        empty = out in ('', 'none', 'null', '[]', '{}')
        bad = bool(ERR.search(out[:480])) or (isinstance(obj,dict) and bool(obj.get('error')))
        role = NAMES.get(name)
        effect, read = bool(role), name in READ
        matched = effect and role in infer(goal)
        entity = identity(request) or identity(payload)
        # Weak fallback for tools without object IDs. No response is never a verified gain.
        key = sig([role, entity or query])
        ok = effect and not bad and not empty and args is not None
        first = ok and key not in self.effects
        changed = ok and key in self.effects and self.effects[key] != val
        echo = ok and self.effects.get(key) == val
        if ok:
            self.effects[key] = val
        y0 = [effect, matched, ok, effect and empty, effect and bad, effect and bool(entity)]
        dy = [first, changed, echo, matched and (first or changed)]

        # Only visible assertions. Values copied from the query are not independent evidence.
        args_words = words(dump(request))
        terms = words(dump(payload)[:4096])
        question = words(goal)
        new_terms = {sig(t) for t in terms - args_words - question} - self.evidence
        reuse = {sig(t) for t in args_words} & self.evidence
        # Mutable facts, textual novelty and negative constraints are kept distinct.
        data = {} if bad or empty else fields(payload, identity(request) or query)
        fresh = {k for k in data if k not in self.facts}
        revised = {k for k,v in data.items() if k in self.facts and v != self.facts[k]}
        unchanged = set(data) - fresh - revised
        negative = bool(NEG.search(out[:480]))
        failure_key = (query, val)
        neg_new = negative and failure_key not in self.failed
        if negative:
            self.failed.add(failure_key)
        self.facts.update(data)
        if not empty and not bad:
            self.evidence.update(sig(t) for t in terms - args_words - question)
        observed = bool(data)
        rel = bool(terms & (question | args_words))
        increment = bool((fresh or revised) and new_terms)
        structured = sum(k[0]=='field' for k in fresh)
        k0 = [read, observed, negative, rel, math.log1p(len(data)), bool(isinstance(obj,(dict,list)))]
        dk = [increment, rel and increment, bool(revised), bool(unchanged and not (fresh or revised)),
              neg_new, bool(reuse), math.log1p(structured), math.log1p(len(fresh)-structured),
              math.log1p(len(revised)), len(unchanged)/max(1,len(data)),
              len(new_terms)/max(1,len(terms)) if observed else 0]
        def vec(x):
            return [round(float(q),6) for q in x]
        return dict(y0=vec(y0), dy=vec(dy), k0=vec(k0), dk=vec(dk))


def observe(messages, kind):
    track = Tracker()
    goals = []
    for i, m in enumerate(messages):
        if m['role'] == 'user':
            goals.append(str(m['content']))
        calls = m.get('tool_calls') or []
        if m['role'] != 'assistant' or len(calls)!=1 or i+1 >= len(messages):
            continue
        ret = messages[i+1]
        call = calls[0]
        if ret['role']!='tool' or not call.get('id') or ret.get('tool_call_id')!=call['id']:
            continue
        fn = call['function']
        goal = '\n'.join(goals[-1:] if kind=='bfcl' else goals)
        yield dict(i=i, **track.step(goal, fn['name'], parse_args(fn['arguments']), ret['content']),
                   digest_bytes=track.size())


def inputs(folder):
    for kind in KINDS:
        for ix,r in enumerate(source.load(folder,kind)):
            z = r['messages']
            if sum(m['role']=='assistant' for m in z)<10:
                continue
            yield dict(rid=kind+'-'+str(ix), observations=list(observe(z,kind)))


if __name__=='__main__':
    save('prefix', inputs(Path(sys.argv[1])))
