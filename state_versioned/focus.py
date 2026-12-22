"""Scope sensitivity: answer for A only while B can still overwrite shared product."""
from automaton import *
def run():
    rows=[]
    for m in (2,3,4):
        S,A,F,Y,paths=graph(m,2)
        for name in ('GW','GW+author','GW+history_set','GW+author+history_set','G_only'):
            vis=[(s[0],s[1] if name!='G_only' else -2,s[2] if 'author' in name else -2,
                  s[3] if 'history_set' in name else -2) for s in S]
            for joint in (0,1):
                out=[tuple(y[2] for e,y in zip(A,ys) if e[0]==0 or (joint and e[0]==1)) for ys in Y]
                now,later,depth=refine(vis,F,out)
                assert encode((v,s[3],s[6][:1+joint]) for v,s in zip(vis,S))==later
                need=classes(vis,later)
                rows.append(dict(modes=m,interface=name,monitor='both' if joint else 'A',now=classes(vis,now),
                    recursive=need,bits=(need-1).bit_length(),depth=depth))
    write(OUT/'scope.csv',rows)
if __name__=='__main__':run()
