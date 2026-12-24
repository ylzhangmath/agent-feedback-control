"""Unchanged action-value reader and paired transfer by worker and context."""
from loop import *


def conditions31():
    for i in range(16):
        env=['static','version','team'][i%3]
        for d in range(4):
            for alias in ('qwen','smol'):
                for trial in ('main','short','advice','missing'):
                    cap=24 if trial=='short' else 36
                    j=project(31,d,i,env,cap)
                    rights='CFG' if trial=='advice' else ACTIONS
                    missing=[k for k in range(1,cap+1) if trial=='missing' and k%4 in [0,1]]
                    arms=[Arm('off','off',0),Arm('rule','rule'),Arm('threshold','threshold'),full(),Arm('adapter','adapter')]
                    yield trial,j,alias,rights,missing,arms


def tests(rows,keys):
    for group,g in groups(rows,keys):
        for arm in ('full','rule','threshold','adapter'):
            for base in (['off','rule','threshold'] if arm=='full' else ['off']):
                yield {**group,**compare(g,arm,base,31)}


def build31(out):
    rows=evaluate_loops(conditions31,out)
    for key,dims in [('overview',[]),('agents',['model']),('cross',['model','domain']),('context',['env'])]:
        split=['setting',*dims]
        write(out,key,metrics(rows,split+['name']))
        write(out,key+'_tests',tests(rows,split))


if __name__=='__main__':
    if 'verify' in sys.argv:verify(ROOT/'r31',build31)
    else:build31(ROOT/'r31')
