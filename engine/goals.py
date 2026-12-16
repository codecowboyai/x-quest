"""Personal follower goals and deterministic milestone scaling."""
from __future__ import annotations
import json, math
from datetime import date, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def config(): return json.loads((ROOT/'config/goals.json').read_text())
def _nice(value):
    if value <= 0: return 1
    power=10**math.floor(math.log10(value)); unit=value/power
    factor=min((1,2,2.5,5,10),key=lambda x:abs(x-unit))
    return int(factor*power)
def suggestions(baseline):
    base=max(10,int(baseline)); cfg=config(); rate=float(cfg['assumedMonthlyGrowthRate'])
    result=[]
    for mult in (3,10,50,500):
        target=max(int(baseline)+1,_nice(base*mult))
        months=math.log(target/base)/math.log1p(rate)
        result.append({'multiplier':mult,'target':target,'months':round(months,1),'warning':'strong' if months>36 else 'long' if months>12 else None,'selectable':target<=10_000_000})
    return result
def milestones(baseline,target,count=None):
    cfg=config(); n=int(count or cfg['levelCount']); base=max(10,int(baseline)); target=int(target)
    if count is None and not 3<=n<=10: raise ValueError('Configured levelCount must be between 3 and 10.')
    if n<1 or n>10 or target<=baseline: raise ValueError('Milestones need 1–10 levels and a target above baseline.')
    if target-int(baseline)<n: raise ValueError('Target range is too small for the configured number of distinct milestones.')
    out=[]; prev=int(baseline)
    for i in range(1,n+1):
        raw=base*(target/base)**(i/n)
        upper=target-(n-i)
        nice=_nice(raw)
        value=target if i==n else min(upper,max(prev+1,nice if nice<=upper else int(round(raw))))
        out.append(value); prev=value
    if any(a>=b for a,b in zip([int(baseline),*out[:-1]],out)): raise ValueError('Target is too close to create strictly increasing milestones.')
    return out
def estimated_months(baseline,target):
    rate=float(config()['assumedMonthlyGrowthRate']); return math.log(target/max(10,baseline))/math.log1p(rate)
def season_one_target(baseline,target):
    base=max(10,int(baseline)); rate=float(config()['assumedMonthlyGrowthRate']); aim=base*(1+rate)**12
    power=10**math.floor(math.log10(aim)); nice=max((factor*power for factor in (1,2,2.5,5,10) if factor*power<=aim),default=power/10)
    return min(int(target),max(int(baseline)+1,int(nice)))

def recalibrated_milestones(baseline,target,current,previous):
    count=len(previous) if previous else int(config()['levelCount']); candidate=milestones(baseline,target,count)
    frozen=[int(v) for v in previous if int(v)<=current and int(v)<target]
    remaining=count-len(frozen)
    lower=max([int(baseline),*frozen])
    fresh=milestones(lower,target,remaining) if remaining else []
    result=frozen+fresh
    return result

def recalibration(snapshots,baseline,target):
    rows=sorted((r for r in snapshots if isinstance(r.get('followers'),int)),key=lambda r:(r.get('localDate',''),r.get('observedAt','')))
    if not rows:return {'ready':False}
    last=rows[-1]; end=date.fromisoformat(last['localDate']); start=end-timedelta(days=14)
    prior=[r for r in rows if date.fromisoformat(r['localDate'])<=start]
    if not prior:return {'ready':False}
    first=prior[-1]; elapsed=(end-date.fromisoformat(first['localDate'])).days
    if elapsed<14:return {'ready':False}
    gain=last['followers']-first['followers']; daily=gain/elapsed
    at_pace=(end+timedelta(days=max(0,math.ceil((target-last['followers'])/daily)))).isoformat() if daily>0 and target>last['followers'] else None
    plan_days=estimated_months(baseline,target)*30.4375
    remaining_days=(date.fromisoformat(at_pace)-end).days if at_pace else None
    ratio=remaining_days/plan_days if remaining_days is not None and plan_days>0 else None
    return {'ready':True,'atCurrentPace':at_pace,'gain14d':gain,'offerAdjustment':ratio is not None and (ratio>3 or ratio<1/3),'paceVsPlanRatio':round(ratio,2) if ratio is not None else None}
def projection(snapshots, days=7):
    rows=sorted((r for r in snapshots if isinstance(r.get('followers'),int)),key=lambda r:(r.get('localDate',''),r.get('observedAt','')))
    if len(rows)<3:return {'gain7d':None,'projectedDate':None,'averageDaily':None}
    last=rows[-1]; cutoff=date.fromisoformat(last['localDate'])-timedelta(days=days)
    prior=[r for r in rows if date.fromisoformat(r['localDate'])<=cutoff]
    first=prior[-1] if prior else rows[max(0,len(rows)-days-1)]
    elapsed=(date.fromisoformat(last['localDate'])-date.fromisoformat(first['localDate'])).days
    if elapsed<=0:return {'gain7d':None,'projectedDate':None,'averageDaily':None}
    gain=last['followers']-first['followers']; avg=gain/elapsed
    if avg<=0:return {'gain7d':gain,'projectedDate':None,'averageDaily':avg}
    target=last.get('target')
    projected=None
    if isinstance(target,int) and target>last['followers']:
        projected=(date.fromisoformat(last['localDate'])+timedelta(days=math.ceil((target-last['followers'])/avg))).isoformat()
    return {'gain7d':round(avg*7),'projectedDate':projected,'averageDaily':avg}
