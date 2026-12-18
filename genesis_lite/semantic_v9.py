from __future__ import annotations
from pathlib import Path
import random
from .planning import Plan,Group,compile_plan
from .world.contracts import World,Definition,Part,Object
from .world.registry import builtin
from .training import write_jsonl


def corpus(path:Path,count:int=240,*,split:str='train')->None:
    """Task-specific supervised scenes, with held-out vocabulary and template families.

    These are synthetic labels, not evidence of natural-language model competence.
    """
    if count<12 or split not in ('train','val','test'):raise ValueError('count >= 12 and valid split required')
    rng=random.Random({'train':903,'val':907,'test':911}[split]);rows=[];seen=set()
    colors=[('red','紅色',(1.,0.,0.)),('blue','藍色',(0.,0.,1.)),('green','綠色',(0.,1.,0.))]
    materials=[('matte ceramic','霧面陶瓷'),('brushed metal','拉絲金屬'),('painted wood','塗漆木材')]
    relations=[('left','左側'),('right','右側'),('front','前方'),('behind','後方'),('above','上方')]
    name={'train':'plinth','val':'column','test':'display_stand'}[split]
    w=World(definitions={**builtin(),name:Definition(description='rectangular display pedestal',parts=[Part(id='body',primitive='box',half=(1.,1.,.5))])})
    kinds=[('sphere','球體'),('box','方盒'),('ellipsoid','橢球')]
    if split=='test':kinds.append((name,'展示台'))
    attempts=0
    while len(rows)<count:
        attempts+=1
        if attempts>count*1000:raise ValueError('requested corpus exceeds available unique examples')
        i=len(rows);category=i%6;eng=(i//6)%2==0;n,m=rng.randint(1,5),rng.randint(1,5);a,b=rng.sample(kinds,2);c,d=rng.choice(colors),rng.choice(colors);mat,mat2=rng.choice(materials),rng.choice(materials);rel=rng.choice(relations);scale=rng.choice((.5,.75,1.,1.25));world=w.model_copy(deep=True)
        def grp(kind,count,color,material,**kw):return Group(kind=kind,count=count,color=color,material=material,**kw)
        def item(k,num,col,ma):return f'{num} {col[0]} {k[0]} objects made of {ma[0]}' if eng else f'{num} 個{col[1]}{ma[1]}{k[1]}'
        def task(en,zh):return en if eng else zh
        # The distinction is template-level; whole task categories remain represented in every split.
        lead=task({'train':'Create','val':'Build','test':'Arrange'}[split],{'train':'生成','val':'建立','test':'配置'}[split]);x,y=item(a,n,c,mat),item(b,m,d,mat2)
        first=grp(a[0],n,c[2],mat[0]);second=grp(b[0],m,d[2],mat2[0],relation=rel[0],anchor='g0')
        if category==0:
            p=Plan(groups=[first,second]);text=task(f'{lead} {x}; put {y} {rel[0]} of the first group.',f'{lead}{x}，將{y}放在第一組的{rel[1]}。')
        elif category==1:
            first=grp(a[0],n,c[2],mat[0],scale=(scale,)*3,dynamic=False);p=Plan(groups=[first]);text=task(f'{lead} {x}, uniformly scale each by {scale}; make them static.',f'{lead}{x}，三軸尺寸比例均為 {scale}，固定不動。')
        elif category==2:
            first=Group(kind=name,count=1,dynamic=False);second=grp(b[0] if b[0]!=name else 'sphere',1,d[2],mat2[0],scale=(.5,.5,.5),relation='on',anchor='g0');bk=b if b[0]!=name else ('sphere','球體');p=Plan(groups=[first,second]);text=task(f'{lead} one static {name} with default appearance, then put {item(bk,1,d,mat2)} scaled by 0.5 on top.',f'{lead}一個預設外觀且固定的 {name}，頂面放置{item(bk,1,d,mat2)}，三軸縮放 0.5。')
        elif category==3:
            world.objects=[Object(id='anchor-existing',kind=name,position=(0,0,.5),dynamic=False)];second=grp(b[0],m,d[2],mat2[0],relation=rel[0],anchor='anchor-existing');p=Plan(mode='append',groups=[second]);text=task(f'{lead} an addition only: {y} {rel[0]} of anchor-existing. Keep the existing scene.',f'保留原場景，僅{lead}位於 anchor-existing 的{rel[1]}之{y}。')
        elif category==4:
            # Three different groups with a nested relation; anchor semantics cannot be replaced by total counts.
            third=grp('sphere',1,colors[2][2],materials[0][0],relation='above',anchor='g1');p=Plan(groups=[first,second,third]);text=task(f'{lead} {x}; put {y} {rel[0]} of the first group. Place one green sphere made of matte ceramic above the second group.',f'{lead}{x}，{y}放在第一組的{rel[1]}；第二組上方放一個綠色霧面陶瓷球體。')
        else:
            first=grp(a[0],n,c[2],mat[0],dynamic=False);second=grp(a[0],m,d[2],mat2[0],relation=rel[0],anchor='g0');p=Plan(groups=[first,second]);text=task(f'{lead} {x} fixed in place, and {item(a,m,d,mat2)} {rel[0]} of those objects.',f'{lead}{x}且固定，再於其{rel[1]}放置{item(a,m,d,mat2)}。')
        if text in seen:continue
        try:compile_plan(p,world,2048)
        except ValueError:continue
        seen.add(text);rows.append({'family':f'v9-{split}-{category}-'+('en' if eng else 'zh'),'split':split,'world':world.model_dump(mode='json'),'prompt':text,'expected':p.model_dump(mode='json'),'category':f'{category}-'+('en' if eng else 'zh'),'verified':'synthetic-programmatic'})
    write_jsonl(path,rows)
