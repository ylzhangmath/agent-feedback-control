"""Additional falsification checks. Non-witnessed decisions remain visible."""
from collections import Counter
from base import read, write, rate
from classify import classify, slices, FINE


def scope(rows):
    for tag in FINE:
        for split in ['fold','group']:
            chosen = [r for r in rows if r[split+'_detail']==tag]
            known = [r for r in chosen if r['fine']!='other']
            matches = sum(x['fine']==tag for x in known)
            # Error/neutral are known from the original coarse labels; split positive
            # labels without anchors can only enlarge the positive subgroups.
            unverified = sum(r['fine']=='other' and r['label']==1 for r in chosen)
            extra = unverified if tag in ('progress','prep') else 0
            yield dict(tag=tag, split=split, emitted=len(chosen), scoped=len(known), matches=matches,
                       potential=extra, lower=rate(matches,len(chosen)),
                       upper=rate(matches+extra,len(chosen)),
                       coarse_positive=sum(r['label']==1 for r in chosen),
                       coarse_neutral=sum(r['label']==0 for r in chosen),
                       coarse_error=sum(r['label']==-1 for r in chosen))


def repeats(runs):
    for name, pred in [
        ('seen_call',lambda s:s['context'][5]),
        ('seen_call_and_receipt',lambda s:s['context'][5] and s['context'][6]),
        ('consecutive_call_seen_receipt',lambda s:s['context'][7] and s['context'][6]),
        ('no_novel_terms',lambda s:s['context'][11]),
        ('positive_receipt_read',lambda s:s['now'][3] and not s['now'][0]),
        ('new_information_read',lambda s:s['now'][3] and not s['now'][0] and not s['context'][11]),
    ]:
        chosen = [s for r in runs for s in r['steps'] if pred(s)]
        c = Counter(x['label'] for x in chosen)
        yield dict(test=name, n=len(chosen), pos=c[1], neutral=c[0], error=c[-1],
                   neutral_rate=rate(c[0],len(chosen)), pos_rate=rate(c[1],len(chosen)))


def outcomes():
    obs = read('objects')
    # Counting the same delivery after a removal would turn some incomplete cases into apparent successes.
    def metrics(x):
        return dict(rid=x['rid'], n=x['n'], successes=x['success'], events=x['codes'].count('G'),
                    restored=x['codes'].count('L'), proxy=x['slots'][-1])
    write('regressions',(metrics(x) for x in obs if 'L' in x['codes']))
    runs = read('steps')
    write('scope',scope(classify(runs)))
    write('heuristics',repeats(runs))
    # Group identical source question templates even when assigned different IDs.
    signatures = {r['task']:r['template'] for r in read('partitions')}
    # Preserve the original split for every singleton. Merge a repeated template into
    # the original fold of the first (lexicographically smallest) ID.
    canonical = {k:min(t for t,v in signatures.items() if v==k) for k in set(signatures.values())}
    grouped = classify([{**r, 'task':canonical[signatures[r['task']]]} for r in runs])
    from classify import coarse
    write('template_holdout',(dict(group=g, clusters=len({r['task'] for r in rows}), **coarse(rows, 'fold_joint'))
                              for g,rows in slices(grouped)))


if __name__ == '__main__':
    outcomes()
