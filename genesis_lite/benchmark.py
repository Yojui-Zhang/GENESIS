from __future__ import annotations
from pathlib import Path
from collections import Counter
import hashlib,json,math
import numpy as np
from .planning import Plan,Group,Planner,compile_plan,object_bounds
from .world.contracts import World,Definition,Part,Object
from .world.registry import builtin
from .config import Settings
from .training import write_jsonl,jsonl
from .io import atomic_bytes


def fixtures(path:Path,count:int=240)->None:
    if count<14:raise ValueError("at least 14 curated benchmark cases required")
    # Hand-specified examples are not automatically included in training data.
    w=World(definitions={**builtin(),'sixleg':Definition(description='fictional six legged animal',parts=[Part(id='body',half=(.4,.3,.2))],joints=[{'id':f'leg{i}'} for i in range(6)]),'tower':Definition(description='tall rectangular pedestal',parts=[Part(id='body',primitive='box',half=(1.,1.,2.))])})
    r=(1.,0.,0.);b=(0.,0.,1.);g=(0.,1.,0.)
    cases=[
        ('create two red spheres and one blue box', [Group(kind='sphere',count=2,color=r),Group(kind='box',count=1,color=b)]),
        ('create 3 green boxes and 4 red spheres left of g0',[Group(kind='box',count=3,color=g),Group(kind='sphere',count=4,color=r,relation='left',anchor='g0')]),
        ('create 1 tower and 1 sphere on g0',[Group(kind='tower',count=1),Group(kind='sphere',count=1,relation='on',anchor='g0')]),
        ('create 1 tower and 2 blue spheres right of g0',[Group(kind='tower',count=1),Group(kind='sphere',count=2,color=b,relation='right',anchor='g0')]),
        ('create 2 sixleg and 1 box behind g0',[Group(kind='sixleg',count=2),Group(kind='box',count=1,relation='behind',anchor='g0')]),
        ('create 1 box and 2 green spheres front of g0',[Group(kind='box',count=1),Group(kind='sphere',count=2,color=g,relation='front',anchor='g0')]),
        ('create 150 spheres',[Group(kind='sphere',count=150)]),
        ('Place a pair of scarlet balls to the left of a blue cube.',[Group(kind='box',count=1,color=b),Group(kind='sphere',count=2,color=r,relation='left',anchor='g0')]),
        ('建立一座塔，頂端放一個紅色球體。',[Group(kind='tower',count=1),Group(kind='sphere',count=1,color=r,relation='on',anchor='g0')]),
        ('A single fictional creature with six legs and three green boxes in front of it.',[Group(kind='sixleg',count=1),Group(kind='box',count=3,color=g,relation='front',anchor='g0')]),
        ('Make three blue boxes, then place one red sphere above them.',[Group(kind='box',count=3,color=b),Group(kind='sphere',count=1,color=r,relation='above',anchor='g0')]),
        ('No objects. Empty the scene.',[]),
        ('生成兩個藍色盒子，然後在其右側生成三個紅色球體。',[Group(kind='box',count=2,color=b),Group(kind='sphere',count=3,color=r,relation='right',anchor='g0')]),
        ('create 1 sphere and 1 box and 1 sixleg',[Group(kind='sphere',count=1),Group(kind='box',count=1),Group(kind='sixleg',count=1)]),
    ]
    rows=[{'family':f'heldout-v8-{i}','split':'test','prompt':prompt,'world':w.model_dump(mode='json'),'expected':Plan(groups=groups).model_dump(mode='json'),'category':'controlled' if i<7 or i==13 else 'natural'} for i,(prompt,groups) in enumerate(cases)]
    rng=np.random.default_rng(8108);seen={r['prompt'] for r in rows};colors=[r,b,g];labels=['red','blue','green'];ch=['紅色','藍色','綠色'];objects=['sphere','box','sixleg','tower'];zh={'sphere':'球體','box':'方盒','sixleg':'六足生物','tower':'塔'}
    while len(rows)<count:
        i=len(rows);a,bkind=map(str,rng.choice(objects,2,replace=False));n,m=map(int,rng.integers(1,7,2));c,d=map(int,rng.integers(0,3,2));rel=['left','right','front','behind'][i%4];variant=i%3
        # These templates are disjoint from the SFT generator; they are synthetic task tests, not general-language benchmarks.
        if variant==0:prompt=f'create {n} {labels[c]} {a} and {m} {labels[d]} {bkind} {rel} of g0';category='controlled'
        elif variant==1:prompt=f'Arrange {n} {a} objects in {labels[c]}; position {m} {labels[d]} {bkind} objects to their {rel}.';category='natural'
        else:prompt=f'先放置 {n} 個{ch[c]}{zh[a]}，再將 {m} 個{ch[d]}{zh[bkind]}放於第一組的'+{'left':'左側','right':'右側','front':'前方','behind':'後方'}[rel]+'。';category='natural'
        if prompt in seen:continue
        seen.add(prompt);plan=Plan(groups=[Group(kind=a,count=n,color=colors[c]),Group(kind=bkind,count=m,color=colors[d],relation=rel,anchor='g0')]);compile_plan(plan,w,2048)
        rows.append({'family':f'heldout-v8-{i}','split':'test','prompt':prompt,'world':w.model_dump(mode='json'),'expected':plan.model_dump(mode='json'),'category':category})
    write_jsonl(path,rows)


def semantic_training(path:Path,count:int=128)->None:
    if count<16:raise ValueError('training needs at least 16 rows')
    rng=np.random.default_rng(319);rows=[];colors=[(1.,0.,0.),(0.,0.,1.),(0.,1.,0.)];cn=['red','blue','green'];kinds=['sphere','box','ellipsoid'];w=World(definitions=builtin())
    for i in range(count):
        # Family separation is by relation and vocabulary composition, not a random split of duplicate paraphrases.
        a,b=rng.choice(kinds,2,replace=False);n,m=int(rng.integers(1,5)),int(rng.integers(1,5));c,d=map(int,rng.integers(0,3,2));relation=['left','right','front','behind'][i%4];split='val' if relation=='behind' else 'train'
        groups=[Group(kind=str(a),count=n,color=colors[c]),Group(kind=str(b),count=m,color=colors[d],relation=relation,anchor='g0')]
        prompt=f'Build {n} {cn[c]} {a} objects, with {m} {cn[d]} {b} objects {relation} of the first group.'
        if i%3==0:prompt=f'Create {n} {cn[c]} {a} and {m} {cn[d]} {b} {relation} of g0'
        plan=Plan(groups=groups);compile_plan(plan,w,2048);rows.append({'family':f'generated-relation-{relation}','split':split,'world':w.model_dump(mode='json'),'prompt':prompt,'expected':plan.model_dump(mode='json'),'verified':'synthetic-programmatic'})
    write_jsonl(path,rows)


def compare_plan(expected:Plan,actual:Plan)->dict:
    def counts(p:Plan)->Counter:
        c=Counter()
        for g in p.groups:c[g.kind]+=g.count
        return c
    e,a=counts(expected),counts(actual);correct=sum((e&a).values());total=sum(e.values());pred=sum(a.values())
    precision=correct/pred if pred else float(not total);recall=correct/total if total else float(not pred)
    def identity(g:Group)->tuple:return (g.kind,g.count,tuple(round(x,3) for x in g.color),tuple(round(x,3) for x in g.scale),g.material,g.dynamic)
    expected_ids=Counter(identity(g) for g in expected.groups);actual_ids=Counter(identity(g) for g in actual.groups)
    # Resolve relative group IDs into semantic group signatures so harmless reorderings do not count as errors.
    def relation_keys(p:Plan)->Counter:
        # Preserve ancestor relationships when two groups have identical attributes.
        signatures=[]
        for i,g in enumerate(p.groups):
            anchor=g.anchor
            if anchor is not None and anchor.startswith('g') and anchor[1:].isdigit() and int(anchor[1:])<i:
                anchor=signatures[int(anchor[1:])]
            signatures.append((identity(g),g.relation,anchor))
        return Counter(signatures)
    rel=relation_keys(expected)==relation_keys(actual)
    exact=expected.mode==actual.mode and expected_ids==actual_ids and rel
    return {'exact':exact,'count_correct':e==a,'attributes_correct':expected_ids==actual_ids,'relations_correct':rel,'object_f1':2*precision*recall/(precision+recall) if precision+recall else 0.}


def evaluate(planner:Planner,path:Path,settings:Settings,*,model_id:str,parameters:int|None=None,score_nll:bool=False)->dict:
    rows=jsonl(path);seen=set();details=[];nll=0.;tokens=0;nll_rows=0
    if not rows:raise ValueError('empty benchmark')
    for row in rows:
        if row.get('split')!='test':raise ValueError('benchmark only accepts locked test split')
        key=(row['prompt'],json.dumps(row['world'],sort_keys=True));
        if key in seen:raise ValueError('duplicate benchmark case')
        seen.add(key);w=World.model_validate(row['world']);e=Plan.model_validate(row['expected']);compile_plan(e,w,settings.object_budget)
        result={'prompt':row['prompt'],'category':row.get('category','natural'),'valid':False,'exact':False,'count_correct':False,'attributes_correct':False,'relations_correct':False,'object_f1':0.}
        try:
            actual=planner.plan(row['prompt'],w,settings.object_budget);compile_plan(actual,w,settings.object_budget);result.update(compare_plan(e,actual));result['valid']=True;result['actual']=actual.model_dump(mode='json')
        except (ValueError,RuntimeError) as exc:result['error']=str(exc)
        if score_nll:
            if not hasattr(planner,'nll'):raise ValueError('NLL requires a language model')
            try:
                loss,n=planner.nll(row['prompt'],w,settings.object_budget,e);nll+=loss;tokens+=n;nll_rows+=1
            except (ValueError,RuntimeError) as exc:result['nll_error']=str(exc)
        details.append(result)
    def metrics(rows:list[dict])->dict:
        return {'n':len(rows),**{k:sum(r[k] for r in rows)/len(rows) for k in ('valid','exact','count_correct','attributes_correct','relations_correct','object_f1')}}
    m=metrics(details);p=m['exact'];n=m['n'];z=1.96;den=1+z*z/n;mid=(p+z*z/(2*n))/den;radius=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return {'model':model_id,'parameters':parameters,'benchmark_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'object_budget':settings.object_budget,'token_budget':settings.token_budget,'output_tokens':settings.output_tokens,'metrics':m,'exact_wilson95':[max(0,mid-radius),min(1,mid+radius)],'categories':{k:metrics([r for r in details if r['category']==k]) for k in sorted({r['category'] for r in details})},'answer_nll':nll/tokens if tokens and nll_rows==len(rows) else None,'nll_rows':nll_rows,'nll_tokens':tokens,'tokenizer_sha256':hashlib.sha256(json.dumps(planner.tokenizer.get_vocab(),sort_keys=True).encode()).hexdigest() if hasattr(planner,'tokenizer') else None,'details':details}


def gate(candidate:dict,references:list[dict],teacher:dict,*,min_cases:int=200,max_gap:float=.05,min_exact:float=.85)->dict:
    # This is a preregistered local task criterion, not OpenAI's cross-entropy scaling law.
    reports=[candidate,*references,teacher];keys=('benchmark_sha256','object_budget','token_budget','output_tokens')
    if any(any(r[k]!=candidate[k] for k in keys) for r in reports):raise ValueError('evaluation protocol mismatch')
    if any(not isinstance(r.get('parameters'),int) or r['parameters']<=0 for r in reports):raise ValueError('real model parameter counts required; reference parser cannot serve as neural baseline')
    if any(r['metrics']['n']!=candidate['metrics']['n'] for r in reports):raise ValueError('benchmark size mismatch')
    ref=sorted(references,key=lambda r:r['parameters']);x=np.log([r['parameters'] for r in ref]);y=np.array([r['metrics']['exact'] for r in ref]);cp=math.log(candidate['parameters'])
    if len(set(x))<3 or cp<x.min() or cp>x.max():raise ValueError('three distinct reference sizes bracketing candidate required; no extrapolation')
    baseline=float(np.interp(cp,x,y));actual=candidate['metrics']['exact'];n=candidate['metrics']['n'];teacher_score=teacher['metrics']['exact']
    passed=n>=min_cases and actual>=min_exact and actual>=baseline-max_gap and actual>=teacher_score-max_gap
    # Kaplan-inspired empirical loss fit; only compare identical tokenizer and answer scoring protocol.
    loss_refs=ref
    loss_ready=len(loss_refs)>=4 and bool(candidate.get('tokenizer_sha256')) and all(r.get('tokenizer_sha256')==candidate['tokenizer_sha256'] and r.get('answer_nll') is not None and r.get('nll_tokens')==candidate.get('nll_tokens') for r in [candidate,*loss_refs])
    loss_curve=None
    if loss_ready:
        losses=np.array([r['answer_nll'] for r in loss_refs]);best=None
        for floor in np.linspace(0.,max(0.,float(losses.min())*.98),100):
            if np.any(losses<=floor):continue
            slope,offset=np.polyfit(x,np.log(losses-floor),1)
            if slope>=0:continue
            predicted=floor+np.exp(offset+slope*x);err=float(np.mean((predicted-losses)**2))
            if best is None or err<best[0]:best=(err,float(floor),float(slope),float(offset))
        if best:
            err,floor,slope,offset=best;target=float(floor+np.exp(offset+slope*cp));loss_curve={'reference_nll':target,'candidate_nll':candidate['answer_nll'],'alpha':-slope,'floor':floor,'reference_rmse':math.sqrt(err),'relative_gap':candidate['answer_nll']/max(target,1e-12)-1.,'pass':candidate['answer_nll']<=target*1.1}
    category_checks=None
    if candidate.get('categories'):
        category_checks={}
        for key,score in candidate['categories'].items():
            if any(key not in r.get('categories',{}) or r['categories'][key]['n']!=score['n'] for r in [*ref,teacher]):raise ValueError('category protocol mismatch')
            baseline_c=float(np.interp(cp,x,[r['categories'][key]['exact'] for r in ref]));teacher_c=teacher['categories'][key]['exact']
            category_checks[key]={'n':score['n'],'exact':score['exact'],'reference':baseline_c,'teacher':teacher_c,'pass':score['n']>=10 and score['exact']>=.70 and score['exact']>=baseline_c-.10 and score['exact']>=teacher_c-.10}
        passed=passed and all(c['pass'] for c in category_checks.values())
    passed=passed and loss_curve is not None and loss_curve['pass']
    return {'status':'pass' if passed else 'not_evaluated' if loss_curve is None else 'not_passed','loss_curve':loss_curve,'category_checks':category_checks,'exact':actual,'local_interpolated_reference':baseline,'teacher_exact':teacher_score,'reference_gap':baseline-actual,'teacher_gap':teacher_score-actual,'min_cases':min_cases,'n':n,'max_gap':max_gap,'min_exact':min_exact,'reason':'engineering threshold on matched held-out task; not a universal scaling law'}
