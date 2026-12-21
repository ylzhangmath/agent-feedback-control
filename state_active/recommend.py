"""Offline recommendation for an already changed, version-matched experiment snapshot."""
import argparse, json
from controller import Controller,Price,prior_profiles,best,risk
from fixtures import DOMAIN,OUT,load,dataset
from sensitivity import with_reserve

def receipt(s):
    try:
        x,verdict=s.split('=')
        assert int(x) in DOMAIN and verdict in ('pass','fail')
        return int(x),verdict=='fail'
    except (AssertionError,ValueError):
        raise argparse.ArgumentTypeError('Expected a public probe such as 71=pass or 2=fail')

def suggest(ctrl,b,history):
    w=ctrl.posterior(history)
    options=ctrl.options(w,b)
    top=best(options)
    tests=[v for v in options if isinstance(v.action,int)]
    nxt=best(tests) if tests else None
    labels={'K':'keep','R':'restore'}
    def label(a):
        return labels.get(a,'test '+str(a))
    response=dict(remaining=b,probability_error=risk(w),recommendation=label(top.action),
                  expected_net=top.value,keep=options[0].value,
                  restore=options[1].value if b else None,
                  best_test=nxt.action if nxt else None,test_value=nxt.value if nxt else None)
    if nxt:
        response['net_gain_of_testing']=nxt.value-best(ctrl.stops(w,b)).value
        response['after_best_test']=[dict(observation='fail' if flag else 'pass',probability=pr,
                       posterior_error=risk(post),next_action=label(ctrl.solve(post,b-1).action))
                       for flag,pr,post in ctrl.branches(w,nxt.action)]
    return response

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--left',type=int,choices=range(7),required=True,help='remaining slots AFTER other obligations and past tests')
    ap.add_argument('--prior',type=int,default=50,help='initial error percentage, 1 to 99')
    ap.add_argument('--flip',type=int,default=0,choices=(0,5))
    ap.add_argument('--reserve',type=int,default=0,choices=(0,10,25,50))
    ap.add_argument('--test',type=float,default=.02)
    ap.add_argument('--write',type=float,default=.04)
    ap.add_argument('--harm',type=float,default=.20)
    ap.add_argument('--seen',type=receipt,nargs='*',default=[])
    a=ap.parse_args()
    if not 1<=a.prior<=99 or not all(0<=v<=1 for v in (a.test,a.write,a.harm)):
        ap.error('Invalid prior or cost')
    if a.flip and a.reserve:
        ap.error('Joint noise and reserve are outside this CLI experiment')
    m=prior_profiles(dataset(load(OUT/'trials.jsonl')))
    ctrl=Controller(with_reserve(m,a.reserve),Price(a.test,a.write,a.harm),a.flip,a.prior)
    try:
        result=suggest(ctrl,a.left,a.seen)
    except ValueError:
        ap.error('These observations have zero likelihood under this model. Recheck version, target, coverage and noise.')
    print(json.dumps(result,indent=2))
