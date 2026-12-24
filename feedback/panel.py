"""Package the held-out system comparisons for offline inspection."""
from arena_fc import *


def build():
    out=ROOT/'r32'
    tracks=defaultdict(dict)
    for z in load(out,'traces'):
        a=z['arm']['name']
        key=z['job']['spec']['key']+' · '+z['model']
        if a not in ('S0','S1','S2','S3','S4','S5','S5once','always'):continue
        t=z['events']
        operations={'write':'W','inspect':'I','prepare':'V'}
        def compact(e):
            op,j,v,_=e['ev']['action']
            return str(len(e['ok']))+e['a']+operations[op]+str(j)+str(v if v is not None else '-')+(
                'U' if e['control']['status']=='unknown' else '.')
        tracks[key][a]=''.join(map(compact,t))
    assert len(tracks)==192 and all(len(row)==8 for row in tracks.values())
    for v in read(out,'runs'):
        if v['name'] in next(iter(tracks.values())):
            raw=tracks[v['task']+' · '+v['model']][v['name']]
            assert len(raw)==36*6 and (raw[-6]=='8')==bool(int(v['y']))
    dataset=[read(out,'tests'),read(out,'means'),tracks]
    data=json.dumps(dataset,ensure_ascii=False,separators=(',',':'))
    assert '<' not in data
    return (ROOT/'viewer.template').read_text().replace('@DATA@',data)


if __name__=='__main__':
    dest=ROOT/'终局对照.html'
    html=build()
    if '--write' in sys.argv:dest.write_text(html)
    assert dest.read_text()==html
    print('verified 192 matched profiles')
