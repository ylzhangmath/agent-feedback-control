"""A small, inspectable adapter for linking read receipts to outstanding needs.
No label files, model reasoning, future user messages or reference actions.
"""
from pathlib import Path
import sys
import re
import common as c

# A need is coarse: it can conflate two orders or separate quantities. Unknown is allowed.
RULES={
    'file':(r'\b(file|directory|folder|copy|move|backup|archive|document|sort|rename|lines?|compare|write|contents?)\b|\.\w{2,4}\b',
            'pwd ls find cat tail wc diff','file folder copy move content remove'),
    'fuel':(r'fuel|drive|journey|distance|mile|trip|tank','estimate_drive_feasibility_by_mileage estimate_distance displayCarStatus','fuel route'),
    'car':(r'tire|pressure|battery|temperature|vehicle|engine|dashboard|climate','check_tire_pressure find_nearest_tire_shop displayCarStatus get_zipcode_based_on_city','start'),
    'order':(r'order|deliver|exchange|swap|return|track|refund|gift card|product|item|purchas|replac|ship',
             'get_order_details get_product_details get_user_details find_user_id_by_email find_user_id_by_name_zip',
             'exchange return modify address payment'),
    'air':(r'flight|trip|book|reserv|baggage|checked bags|cabin|ticket|delay|travel|compensat',
           'get_reservation_details get_user_details search_direct_flight search_onestop_flight get_flight_status get_flight_cost list_all_airports retrieve_invoice',
           'book change_trip cancel_trip bags insurance'),
    'tel':(r'phone|mobile|service|network|roam|signal|internet|data|mms|sim card|device|wi-fi|calls',
           'get_customer_by_phone get_details_by_id check_status_bar check_network_status',
           'resume roaming data pay'),
    'trade':(r'stock|buy|sell|market|balance|trading|portfolio|order|account',
             'get_stock_info get_account_info get_market_status get_order_details get_available_stocks get_watchlist','order cancel_order watch'),
    'contact':(r'contact|messag|ticket|tweet|send|invoice','view_messages_sent get_ticket get_user_id retrieve_invoice','message ticket resolve post'),
}
TOPICS={k:(re.compile(p,re.I),set(ops.split()),set(effects.split())) for k,(p,ops,effects) in RULES.items()}
SEARCH={'search','fetch_url','read_file'}
NOISE=set('please help user know need want like about check only after before their time some just then make call tool from based them answer search given using would could them more find show'.split())
FAIL=re.compile(r'^(error\b|traceback)|"error"\s*:\s*["{]|\b404 not found\b',re.I)
REFRESH=re.compile(r'\b(again|verify|confirm|recheck|refresh|double.check|latest|still|now|check)\b',re.I)
DYNAMIC=set('get_flight_status search_direct_flight search_onestop_flight get_current_time get_market_status get_stock_info check_network_status check_status_bar displayCarStatus'.split())
STATIC=set('pwd ls find cat tail wc diff get_order_details get_user_details get_details_by_id get_reservation_details get_product_details get_account_info'.split())


def anchors(obj):
    if isinstance(obj,dict):
        return set().union(*(anchors(v) for v in obj.values()))
    if isinstance(obj,list):
        return set().union(*(anchors(v) for v in obj[:80]))
    s=str(obj).strip().casefold()
    return {s} if 3<=len(s)<=80 and s not in ('true','false','null','none') else set()


def words(s):
    return c.collect.words(s)-NOISE


def phone_match(tel,goal):
    num=re.sub(r'\D','',str(tel))
    return len(num)>=10 and num[-10:] in re.sub(r'\D','',goal)


def extract(seq,single,ignore_done=False):
    known=set()
    values=set()
    history={}
    effects=set()
    matched=False
    change=0
    turn=-1
    for e in seq:
        op,args,raw,goal=e['op'],e['args'],e['raw'],e['goal'].casefold()
        if e['turn']!=turn and single:
            effects.clear()
        turn=e['turn']
        obj=c.collect.parse_args(raw)
        d=obj if isinstance(obj,dict) else {}
        err=bool(FAIL.search(raw.strip()[:600]))
        badarg=args is None or not isinstance(args,dict) or not any(anchors(args)) and op.startswith('find_user')
        reported_negative=bool(c.observe.NEG.search(raw[:480]))
        empty=c.lexicon.normalize(raw) in ('null','','none','{}','[]')
        success=not (err or empty)
        query=c.key([op,args])
        receipt=c.key(c.observe.stable(obj if obj is not None else raw))
        prev=history.get(query)
        same=bool(prev and prev[0]==receipt)
        never=not prev
        stable=bool(prev and prev[1:]==(change,turn))
        asked=bool(REFRESH.search(goal.split(' | ')[-1]))
        fields=anchors(args)
        direct=any(x in goal for x in fields)
        linked=bool(fields & values)
        gw=words(goal)
        aw=words(c.pack(args))
        rw=words(raw[:8192])
        novel=rw-known-aw
        echoed=bool((rw-aw)&gw)
        newmatch=bool(novel&gw)
        domains={k for k,(rx,tools,_) in TOPICS.items() if op in tools and rx.search(goal)}
        requested=c.lexicon.infer(goal)
        reachable=set().union(*(TOPICS[k][2] for k in domains))
        relevant=requested & reachable
        pending=relevant-effects
        closed=bool(relevant and not pending)
        line=bool(d.get('line_id') and d.get('phone_number'))
        correct=line and phone_match(d['phone_number'],goal)
        wrong=line and not correct and bool(re.search(r'\d{3}[- .]?\d{3}[- .]?\d{4}',goal))
        exact=bool(direct or linked)
        compatible=bool(domains or op in SEARCH and (gw&aw or echoed))
        # Do not turn an unverified topic match into a verified gain.
        unknown_object=bool(op in ('get_order_details','get_reservation_details','get_details_by_id',
                            'get_product_details','get_user_details') and not exact)
        topic=[bool(domains),direct,bool(aw&gw),echoed,newmatch,bool(relevant),
               min(len(gw&rw),10)/10,min(len(gw&aw),10)/10]
        hist=[linked,never,same,stable,prev is not None and not same,stable and same,asked,
              bool(known and not novel),bool(known&rw),bool((rw&gw)-aw-known)]
        state=[bool(pending),closed,bool(effects&relevant),bool(pending and exact),correct,
               wrong and matched,wrong and not matched,unknown_object,
               bool(compatible and exact and not closed and not same),bool(not closed and newmatch)]
        if op in c.lexicon.READ:
            if err and (badarg or not reported_negative or 'tool ' in raw[:100].lower()):
                gate,reason='X','failure'
            elif err or empty:
                gate,reason='U','negative_or_empty'
            elif stable and same and op in STATIC and not asked:
                gate,reason='N','unchanged'
            elif wrong and matched and not asked:
                gate,reason='N','other_after_match'
            elif same or op in DYNAMIC and prev or closed:
                gate,reason='U','refresh_or_closed'
            elif op in SEARCH:
                gate,reason='U','source_unverified'
            elif not compatible or unknown_object:
                gate,reason='U','no_link'
            elif wrong and linked and not matched:
                gate,reason='P','exclude_candidate'
            elif correct or (exact and (novel or never)) or (pending and never and op in STATIC and echoed):
                gate,reason='P','linked_receipt'
            else:
                gate,reason='U','open_gap_unclear'
            yield dict(pos=e['pos'],topic=list(map(float,topic)),history=list(map(float,hist)),
                       state=list(map(float,state)),gate=gate,reason=reason,search=int(op in SEARCH))
        if op not in c.lexicon.READ:
            change+=1
            if not ignore_done and success and op in c.lexicon.NAMES:
                effects.add(c.lexicon.NAMES[op])
        history[query]=(receipt,change,turn)
        if success:
            known.update(rw)
            values.update(anchors(obj))
            matched |= correct


def dataset(folder,audit=False):
    for rid,domain,n,msg in c.source(folder):
        single=domain=='bfcl'
        seq=list(c.stream(msg,single))
        rows=list(extract(seq,single))
        # Post-hoc control. Erase only recorded completion, keeping other cues unchanged.
        alternative=list(extract(seq,single,ignore_done=True))
        if audit:
            for j,e in enumerate(x for x in seq if x['op'] in c.lexicon.READ):
                assert list(extract(c.stream(msg[:e['i']+2],single),single))==rows[:j+1]
        for r,other in zip(rows,alternative,strict=True):
            assert r['topic']==other['topic'] and r['history']==other['history']
            r['always_open']=other['state']
            r['gate_open']=other['gate']
        yield dict(rid=rid,steps=rows)


if __name__=='__main__':
    c.save('links',dataset(Path(sys.argv[1])))
