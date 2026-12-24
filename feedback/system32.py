"""Independent system validation, including non-controller ways to spend the same budget."""
from loop import *

ORDINARY=('tools','vote','redo')


class Scheduled(Control):
    def decide(self,k,x,permit):
        if k<=24 and self.arm.name.startswith('S') and self.active():
            forecast=int(self.pred)
            return dict(action='C',status='reserve',target=None,left=self.arm.cap,query=0,
                        estimate=int(self.state),forecast=forecast,value=0,alarm=0,
                        fee=STATE*self.state+PRED*forecast,risk=None,scores={},
                        trend=self.reader.trend if forecast else [],warning=self.reader.alert if forecast else [])
        return super().decide(k,x,permit)


def arms32():
    return [Arm('S0','off',0),Arm('S1','threshold'),Arm('S2','state'),Arm('S3','trend'),
            Arm('S4','memory',cool=2),full('S5'),Arm('S5-r','no_r',cool=2),Arm('S5-t','no_t',cool=2),
            full('S5once',cap=1),full('always'),Arm('immediate','rule'),full('S5hot',cool=0),
            *[Arm(v,'off',0) for v in ORDINARY]]


def system_runs(out):
    rows=[]
    def execute():
        for d in range(4):
            for i in range(24):
                env=('static','version','team')[i%3]
                for alias in ('qwen','smol'):
                    for arm in arms32():
                        job=project(32,d,i,env,116 if arm.name=='tools' else 36)
                        if arm.name in ORDINARY:job['ordinary']=arm.name
                        events=run(job,arm,alias,controller_type=Scheduled)
                        v=count(events,job,arm)
                        if arm.name in ('vote','redo'):
                            mult=2 if arm.name=='vote' else 1
                            v['extra']=min(20,mult*sum(bool(z['card']) for z in events))
                            v['fee']=.004*v['extra']
                            v['expense']+=v['fee']
                            v['net']-=v['fee']
                        v.update(model=alias,setting='all')
                        rows.append(v)
                        yield dict(job=job,model=alias,arm=asdict(arm),permission=ACTIONS,missing=[],
                                   setting='all',events=events)
    store(out,'traces',execute())
    write(out,'runs',rows)
    return rows


def contrasts():
    return [('S5',a) for a in ('S0','S1','S2','S3','S4','S5-r','S5-t','S5once','always','S5hot',*ORDINARY)]+[
            ('S1','S0'),('S1','immediate'),('S2','S1'),('S3','S2'),('S4','S2'),('S5hot','S3'),
            *[('S1',a) for a in ORDINARY]]


def build32(out):
    rows=system_runs(out)
    write(out,'means',metrics(rows,['name']))
    write(out,'slices',metrics(rows,['domain','model','name']))
    write(out,'tests',[compare(rows,a,b,32) for a,b in contrasts()])
    write(out,'bounds',({**group,**compare(g,a,b,32)} for group,g in groups(rows,['domain','model'])
          for a,b in [('S5','S0'),('S5','S1'),('S1','S0')]))
    write(out,'environment',({**group,**compare(g,a,b,32)} for group,g in groups(rows,['env'])
          for a,b in [('S5','S0'),('S5','S1'),('S1','S0')]))
    summary=[]
    for label,g in groups(rows,['name']):
        summary.append(dict(**label,package=.116,actual=mean(v['expense'] for v in g),
                    peak=max(v['expense'] for v in g),prepaid_net=mean(v['y'] for v in g)-.116,
                    paid_net=mean(v['net'] for v in g),extra_calls=mean(v['extra'] for v in g),
                    extra_positions=mean(v['steps'] for v in g)-36))
    write(out,'resources',summary)


if __name__=='__main__':
    if 'verify' in sys.argv:verify(ROOT/'r32',build32)
    else:build32(ROOT/'r32')
