"""Additional within-prefix probes for unresolved cards only. No later step or source opinion."""
import re
from pathlib import Path
import sys
import common as c


def digits(s):
    return re.sub('[^0-9]','',s)


def probe(domain,seq):
    now=seq[-1]
    goal=now['goal']
    val=c.collect.parse_args(now['raw'])
    args=now['args'] or {}
    old=seq[:-1]
    result={'calls':len(seq)}
    if domain=='tau2_telecom':
        tel=digits(val.get('phone_number',''))
        details=[c.collect.parse_args(e['raw']) for e in old if e['op']=='get_customer_by_phone']
        account=next((d for d in details if isinstance(d,dict) and d.get('customer_id')),{})
        def matches(t):
            return bool(len(t)>=10 and t[-10:] in digits(goal))
        result.update(same_number=matches(tel),number_visible=bool(tel),
            matched_earlier=any(matches(digits(x.get('phone_number',''))) for x in
                (c.collect.parse_args(e['raw']) for e in old if e['op']=='get_details_by_id') if isinstance(x,dict)),
            linked_account=bool(val.get('line_id') in account.get('line_ids',[])),
            account_lines=len(account.get('line_ids',[])),
            bill_in_previous=any(str(val.get('bill_id','?')) in e['raw'] for e in old))
    elif domain=='tau2_retail':
        obj=val if isinstance(val,dict) else {}
        which=args.get('order_id','?')
        user=[c.collect.parse_args(e['raw']) for e in old if e['op']=='get_user_details']
        items=[i.get('name','').lower() for i in obj.get('items',[])]
        result.update(listed=any(isinstance(d,dict) and which in d.get('orders',[]) for d in user),
           count=len(items),matched=[item in goal.lower() for item in items],
           target=any(any(w in item for w in ['tablet','fleece','hose','skateboard']) for item in items),
           status=obj.get('status'),exact=which!='?' and which in goal,
           cancel_confirmed=any('cancelled' in e['raw'] and which in e['raw'] for e in old),
           other_steps=[e['op'] for e in old])
    elif domain=='tau2_airline':
        flight=args.get('flight_number','?')
        listed=[]
        for e in old:
            if e['op']=='get_reservation_details':
                data=c.collect.parse_args(e['raw'])
                if isinstance(data,dict):
                    listed.append((data.get('created_at',''),any(f.get('flight_number')==flight and
                                  f.get('date')==args.get('date') for f in data.get('flights',[]))))
        result.update(in_reservation=any(b for _,b in listed),in_latest_seen=bool(listed and max(listed)[1]),
                      reservations_seen=len(listed),many='three' in goal.lower(),
                      tool_history=[e['op'] for e in old])
    elif domain=='bfcl':
        result.update(earlier_moves=sum(e['op']=='mv' for e in old),
          moved_name_confirmed=any(str(file) in e['raw'] for e in old if e['op']=='mv'
                                   for file in val.get('current_directory_content',[])),
          earlier_seen=sum(e['raw']==now['raw'] for e in old),
          tools=[e['op'] for e in old])
    else:
        terms=c.collect.words(goal)
        before=set().union(*(c.collect.words(e['raw']) for e in old))
        response=now['raw']
        urls=set(re.findall('https?://[^ )"\\n]+',response))
        result.update(previously_unseen_goal_words=len((terms&c.collect.words(response))-before),
          new_urls=sum(not any(url in e['raw'] for e in old) for url in urls),
          size=len(response),same_reply=any(e['raw']==response for e in old))
    return result


def probes(folder):
    with (c.DATA/'audit.tsv').open() as f:
        u={r['id'] for r in c.csv.DictReader(f,delimiter='\t') if r['decision']=='U'}
    rows={r['rid']:r for r in c.read('draw') if r['id'] in u}
    res=[]
    for rid,group,n,msgs in c.source(folder):
        if rid in rows:
            row=rows.pop(rid)
            seq=list(c.stream(msgs[:row['i']+2],group=='bfcl'))
            res.append(dict(id=row['id'],**probe(group,seq)))
    assert not rows
    return sorted(res,key=lambda r:r['id'])


if __name__=='__main__':
    c.save('probes',probes(Path(sys.argv[1])))
