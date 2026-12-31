// One prospective GNLE11 cohort; all evaluator-only state, curriculum and custody stay here.
#include "life.hpp"
#include "eval_io.hpp"
#include <cstdlib>
#include <iostream>
#include <map>
#include <memory>
namespace {
using namespace eval11;using gnle11::Life;using gnle11::Carry;using gnle11::Paid;
using gnle::Action;using gnle8::OwnScene;using gnle11::Point;
constexpr int H=128;
std::string stem(int owner){return "life-"+std::to_string(owner);}
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
struct NativeView{std::array<gnle::Pos,2> obj{{{-999,-999},{-999,-999}}},station{{{-999,-999},{-999,-999}}};int counts[2]{};};
NativeView facts(const gnle::State&x){NativeView a;
    for(std::size_t k=0;k<x.layout.cells.size();++k){const auto&c=x.layout.cells[k];gnle::Pos p{int(k%x.layout.n)-x.layout.start.x,int(k/x.layout.n)-x.layout.start.y};if(c.object){ck(c.object<=2,"extra object");++a.counts[c.object-1];a.obj[c.object-1]=p;}if(c.station){ck(c.station<=2,"extra station");a.station[c.station-1]=p;}}
    if(x.holding){ck(x.holding<=2,"wrong hand");++a.counts[x.holding-1];}
    ck(a.counts[0]==1&&a.counts[1]==1,"native inventory differs from two unique objects");return a;
}
// Only the trusted scorer sees this, never the actor/placement planner/teacher.
// The distant-room object at birth IS the generator's (permuted) native target.
// Two initial-region policies therefore remain fixed IDs throughout the life.
void snapshot(Log&log,const Carry&c,const char*stage,const char*arm="life"){
    const auto n=c.audit_state();auto z=facts(n);const auto s=c.scene();const auto&p=c.view();
    ck(n.steps==c.step()&&n.holding==p.holding&&n.dir==p.dir&&n.terminal==c.done()&&p.remaining==H-n.steps,"native/public time/hand/terminal mismatch");
    ck(s.body.x==n.pos.x-n.layout.start.x&&s.body.y==n.pos.y-n.layout.start.y&&s.heading==n.dir,"native/public pose mismatch");
    for(int k=0;k<2;++k)if(s.object_seen[k])ck(z.obj[k].x==s.object[k].x&&z.obj[k].y==s.object[k].y,"stale public object on audited cue");
    if(s.station_seen){ck(p.reference==s.reference_station&&p.reference>=1&&p.reference<=2,"reference mismatch");auto a=z.station[p.reference-1];ck(s.station.x==a.x&&s.station.y==a.y,"station mismatch");}
    auto wb=c.world_bytes(),ab=c.actor_bytes();log.row("state",",\"owner\":",c.owner(),",\"world\":",c.world(),",\"stage\":\"",stage,"\",\"arm\":\"",arm,"\",\"step\":",c.step(),",\"cost\":",c.cost(),",\"done\":",c.done(),",\"scene\":",scene(s),",\"obs\":",obs(p),",\"native_objs\":[",xy(z.obj[0]),",",xy(z.obj[1]),"],\"native_station\":[",xy(z.station[0]),",",xy(z.station[1]),"],\"native_body\":[",n.pos.x-n.layout.start.x,",",n.pos.y-n.layout.start.y,"],\"native_initial_dir\":",n.layout.dir,",\"native_target\":",n.layout.target_object,",\"native_goal_station\":",n.layout.target_station,",\"native_succ\":",n.success,",\"world_bytes\":",wb.size(),",\"actor_bytes\":",ab.size(),",\"world_fp\":\"",gnle7::checksum(wb),"\",\"actor_fp\":\"",gnle7::checksum(ab),"\"");
}
void budget(Log&log,const Life&l){auto n=l.own_bytes();ck(n<=Life::OwnerLimit,"owner memory cap");log.own_max=std::max(log.own_max,n);log.guard();}
template<class F>bool rejects(F&& f){try{f();}catch(const std::exception&){return true;}return false;}
void ctrl(Log&log,const char*key,int owner,bool ok){log.row("control",",\"name\":\"",key,"\",\"owner\":",owner,",\"ok\":",ok);ck(ok,"executed negative control not satisfied");}
struct Flags{bool pending=false,emptydrop=false,duppick=false,stale=false,foreign=false,replay=false,mask=false;};
void guard_snapshot(Log&log,std::string tag,const Carry&c){
    auto wb=c.world_bytes(),ab=c.actor_bytes();auto w=log.dir/(tag+".world"),a=log.dir/(tag+".actor");
    publish(w,wb.data(),wb.size(),Life::JointLimit);publish(a,ab.data(),ab.size(),Life::JointLimit);
}
template<class Impl>const Carry& body(const Impl&x){return x.carry();}const Carry& body(const Carry&c){return c;}
template<class Impl>
Paid paid(Log&log,Impl&x,Action a,int target,const char*arm,const char*mode,Flags*flags=nullptr,Life*life=nullptr){
    const Carry&c=body(x);ck(!c.done()&&!c.pending()&&c.step()<H&&log.actions<12288,"action beyond bound");
    const auto old=c.view();const auto oldscene=c.scene();const auto oldstep=c.step();const auto oldcost=c.cost();
    bool pc=life&&flags&&!flags->pending&&life->stage()==0&&mode==std::string("scout");
    if(pc){auto stable=life->pack();ck(!stable.empty(),"settled matching pending control not packable");}
    const auto f=x.begin(a);
    ck(f.owner==c.owner()&&f.world==c.world()&&f.step==oldstep&&f.action==a&&f.observation==gnle8::public_hash(old),"public commit mismatch");
    log.row("commit",",\"owner\":",c.owner(),",\"world\":",c.world(),",\"arm\":\"",arm,"\",\"mode\":\"",mode,"\",\"step\":",oldstep,",\"cost_pre\":",oldcost,",\"action\":",int(a),",\"target\":",target,",\"pubhash\":\"",f.observation,"\",\"before\":",obs(old));
    const auto n=c.native_commit_for_recorder();ck(n.base.action==a&&n.base.owner==c.owner()&&n.base.step==oldstep,"native pending commit mismatch");
    log.row("native_commit",",\"owner\":",c.owner(),",\"arm\":\"",arm,"\",\"step\":",oldstep,",\"action\":",int(a),",\"base_hash\":\"",n.base.observation,"\",\"terrain_hash\":\"",n.observation,"\"");
    if(pc){bool no=rejects([&]{(void)life->pack();});ctrl(log,"pending_save",int(c.owner()),no);flags->pending=true;}
    const Paid r=x.finish();ck(!c.pending()&&r.commit.owner==f.owner&&r.commit.world==f.world&&r.commit.step==f.step&&r.commit.action==f.action&&r.commit.observation==f.observation&&c.step()==oldstep+1&&r.next.remaining==old.remaining-1&&r.halted==c.done()&&r.cost>=1&&r.cost<=6&&r.total==oldcost+r.cost&&r.total==c.cost()&&gnle8::public_hash(r.next)==gnle8::public_hash(c.view()),"unbound paid receipt");
    const bool pick=a==Action::Pick&&old.holding==0&&old.cells[17].wall==0&&old.cells[17].object!=0&&r.next.holding==old.cells[17].object&&r.next.cells[17].object==0;
    const bool drop=a==Action::Drop&&old.holding!=0&&old.cells[17].wall==0&&old.cells[17].object==0&&r.next.holding==0&&r.next.cells[17].object==old.holding;
    ck(pick==r.picked&&drop==r.dropped&&r.picked_id==(pick?r.next.holding:0)&&r.dropped_id==(drop?old.holding:0),"hand/front receipt mismatch");
    auto state=c.audit_state();(void)facts(state);ck(state.steps==c.step()&&state.holding==c.view().holding&&state.dir==c.view().dir&&state.terminal==r.halted,"native receipt census");
    if(pick)ck(!c.scene().object_seen[r.picked_id-1]&&c.held_origin().has_value()&&c.item_at(*c.held_origin())==0,"picked object's obsolete position not invalidated");
    auto now=c.scene();ck((!r.moved&&same(oldscene.body,now.body))||(r.moved&&a==Action::Forward&&std::abs(oldscene.body.x-now.body.x)+std::abs(oldscene.body.y-now.body.y)==1),"paid motion mismatch");
    log.row("receipt",",\"owner\":",c.owner(),",\"world\":",c.world(),",\"arm\":\"",arm,"\",\"mode\":\"",mode,"\",\"step\":",oldstep,",\"action\":",int(a),",\"target\":",target,",\"picked\":",r.picked_id,",\"dropped\":",r.dropped_id,",\"moved\":",r.moved,",\"halted\":",r.halted,",\"charge\":",r.cost,",\"total\":",r.total,",\"body\":",xy(now.body),",\"after\":",obs(r.next));
    ++log.actions;log.cost+=r.cost;log.guard();return r;
}
Carry isolated(const Carry&c){auto wb=c.world_bytes(),ab=c.actor_bytes();auto v=Carry::restore(wb,ab,c.owner(),c.world());ck(v.world_bytes()==wb&&v.actor_bytes()==ab,"counterfactual cut not exact");return v;}
void scout(Log&log,Life&x,Flags&f,const char*phase){while(!x.carry().ready()&&!x.carry().done()&&!x.carry().view().holding){auto a=x.carry().scout();if(!a)break;ck(*a!=Action::Pick&&*a!=Action::Drop,"scout manipulated");(void)paid(log,x,*a,0,"life",phase,&f,&x);}}
template<class T>int pursue(Log&log,T&x,int id,const char*arm,const char*mode){
    ck(id>=0&&id<=2,"bad own target");if(!id)return 0;const Carry& c=body(x);
    while(!c.done()&&!c.view().holding){auto a=c.pursue(id);if(!a)return 0;ck(*a!=Action::Drop,"pursuit dropped");auto r=paid(log,x,*a,id,arm,mode);if(*a==Action::Pick)return r.picked_id;}return 0;
}
void history(Log&log,const Life&x,const char*stage){
    budget(log,x);auto&k=x.knowledge();log.row("knowledge",",\"owner\":",x.carry().owner(),",\"world\":",x.carry().world(),",\"stage\":\"",stage,"\",\"step\":",x.carry().step(),",\"cost\":",x.carry().cost(),",\"phase_live\":",x.stage(),",\"word\":\"",x.word(),"\",\"records\":",k.records(),",\"confirmed\":",k.confirmed(x.word()),",\"mask\":",int(k.mask(x.word())),",\"fp\":\"",k.fingerprint(),"\",\"decisions\":",x.decision_count(),",\"relocations\":",x.relocation_count(),",\"own_bytes\":",x.own_bytes());}
void save(Log&log,const Life&x,const std::string&tag){auto b=x.pack();ck(!b.empty()&&b.size()<=Life::JointLimit,"joint save cap");auto name=stem(int(x.carry().owner()))+"-"+tag+".life";publish(log.dir/name,b.data(),b.size(),Life::JointLimit);log.row("save",",\"owner\":",x.carry().owner(),",\"world\":",x.carry().world(),",\"tag\":\"",tag,"\",\"stage_live\":",x.stage(),",\"step\":",x.carry().step(),",\"cost\":",x.carry().cost(),",\"bytes\":",b.size(),",\"fp\":\"",gnle7::checksum(b),"\"");}
Life::Ptr reload(Log&log,const Input&m,const std::string&tag){
    auto file=log.dir/(stem(m.owner)+"-"+tag+".life");auto b=read_bytes(file,Life::JointLimit);
    auto x=Life::open(b,m.owner,worldid(m.owner));ck(x&&x->paused()&&x->word()==m.word&&x->pack()==b,"fresh canonical reopen mismatch");log.row("reopen",",\"owner\":",m.owner,",\"world\":",worldid(m.owner),",\"tag\":\"",tag,"\",\"stage_live\":",x->stage(),",\"step\":",x->carry().step(),",\"cost\":",x->carry().cost(),",\"bytes\":",b.size(),",\"fp\":\"",gnle7::checksum(b),"\"");
    snapshot(log,x->carry(),(tag+"_reopen").c_str());history(log,*x,(tag+"_reopen").c_str());return x;
}
struct Slot{const Input* m=nullptr;Life::Ptr x;gnle11::Request req{};bool sent=false;int index=-1;};
using Slots=std::vector<Slot>;
bool legal(const Carry&c){return !c.done()&&!c.view().holding&&c.ready()&&gnle8::complete(c.scene())&&!gnle8::distance_tie(c.scene());}
void decision(Log&log,Life&x,int ph){auto s=x.carry().scene();int id=x.judge();auto&d=x.decision(x.decision_count()-1);ck(d.phase==ph&&d.choice==id&&d.prefix==x.lesson_count()&&d.step==x.carry().step(),"historical judgment mismatch");log.row("predecision",",\"owner\":",x.carry().owner(),",\"stage_live\":",ph,",\"prefix\":",d.prefix,",\"step\":",d.step,",\"cost\":",d.cost,",\"mask\":",int(d.mask),",\"choice\":",id,",\"live\":",d.live,",\"scene\":",scene(s));}
void lessons(Log&log,Slots&slots,Flags&f,int j){
    std::vector<PublicLine> lines;std::vector<std::size_t> issuers;
    for(std::size_t i=0;i<slots.size();++i){auto&z=slots[i];Life&x=*z.x;const auto&m=*z.m;
        bool issue=legal(x.carry());decision(log,x,j==0?0:3);if(j==0)ck(x.decision(0).choice==0&&x.knowledge().records()==0,"not genuinely untrained at L0");
        z.req=x.ask();ck(z.req.owner==U(m.owner)&&z.req.world==worldid(m.owner)&&z.req.word==m.word&&z.req.step==x.carry().step()&&z.req.cost==x.carry().cost(),"request binding");
        if(issue){z.sent=true;z.index=int(lines.size());int id=z.index+1+16*j;lines.push_back({id,m.word,m.near,z.req.scene});issuers.push_back(i);}
        log.row("request",",\"owner\":",m.owner,",\"world\":",z.req.world,",\"stage_live\":",j?4:1,",\"public_id\":",z.sent?lines.back().id:0,",\"word\":\"",m.word,"\",\"step\":",z.req.step,",\"cost\":",z.req.cost,",\"hash\":\"",z.req.observation,"\",\"scene\":",scene(z.req.scene));
    }
    auto points=eval11::exchange(log,lines);
    if(!f.foreign&&issuers.size()>=2){auto&a=slots[issuers[0]],&b=slots[issuers[1]];auto fp=a.x->knowledge().fingerprint();bool reject=rejects([&](){a.x->reply({b.req,points[b.index]});});ctrl(log,"foreign_teacher",a.m->owner,reject&&a.x->knowledge().fingerprint()==fp);f.foreign=true;}
    for(auto&z:slots){
        auto&x=*z.x;auto&m=*z.m;auto&c=x.carry();int answer=z.sent?points[z.index]:0;
        if(z.sent){x.reply({z.req,answer});if(!f.replay){auto fp=x.knowledge().fingerprint();bool reject=rejects([&](){x.reply({z.req,answer});});ctrl(log,"replayed_teacher",m.owner,reject&&x.knowledge().fingerprint()==fp);f.replay=true;}}
        else x.waive();
        log.row("accepted_teaching_input",",\"owner\":",m.owner,",\"j\":",j,",\"public_id\":",z.sent?lines[z.index].id:0,",\"received\":",z.sent,",\"point\":",answer);
        auto pre=x.knowledge().fingerprint();int id=pursue(log,x,answer,"life","teaching");ck(x.knowledge().fingerprint()==pre,"teacher action bypassed evidence");
        x.finish_lesson();auto&e=x.lesson(j);auto&k=x.knowledge();auto&ke=k.record(j);
        ck(e.received==z.sent&&e.point==answer&&e.pick.id==id&&e.confirmed==ke.confirmed&&ke.actual==id&&ke.pointed==answer&&e.before==ke.before&&e.after==ke.after&&k.records()==unsigned(j+1),"record deviated from true lesson");
        log.row("lesson",",\"owner\":",m.owner,",\"index\":",j,",\"public_id\":",z.sent?lines[z.index].id:0,",\"received\":",e.received,",\"point\":",e.point,",\"actual\":",e.pick.id,",\"pick_attempted\":",e.pick.present,",\"pick_step\":",e.pick.step,",\"pick_pre\":\"",e.pick.pre,"\",\"pick_post\":\"",e.pick.post,"\",\"confirmed\":",e.confirmed,",\"before\":",int(e.before),",\"after\":",int(e.after),",\"end_step\":",e.end_step,",\"end_cost\":",e.end_cost,",\"scene\":",scene(e.request.scene));
        if(!f.duppick&&e.pick.transferred&&!c.done()&&c.view().holding){auto v=isolated(c);auto q=v.view();auto r=paid(log,v,Action::Pick,0,"C_held_pick","control");ck(q.holding==e.pick.id,"duplicate control cut not held");ctrl(log,"held_duplicate_pick",m.owner,!r.picked&&!r.dropped&&r.next.holding==q.holding&&r.cost>0);f.duppick=true;}
        const auto origin=c.held_origin();auto elig=c.drop_sites();auto dest=x.start_relocation(m.selector[j]);
        if(dest){ck(origin&&c.view().holding!=0&&!elig.empty()&&same(*dest,elig[m.selector[j]%elig.size()])&&!same(*dest,*origin),"relocation departed frozen selector");
           ck(c.item_at(*dest)==0,"neutral placement not known empty");}
        std::ostringstream pool;pool<<"[";for(std::size_t k2=0;k2<elig.size();++k2){if(k2)pool<<",";pool<<xy(elig[k2]);}pool<<"]";
        log.row("placement_plan",",\"owner\":",m.owner,",\"index\":",j,",\"step\":",c.step(),",\"selector\":\"",m.selector[j],"\",\"origin\":",origin?xy(*origin):"null",",\"chosen\":",dest?xy(*dest):"null",",\"eligible\":",pool.str());
        int actual_drop=0;if(dest)while(!c.done()&&c.view().holding){auto a=c.place(*dest);if(!a)break;ck(*a!=Action::Pick,"relocation pursues object");auto r=paid(log,x,*a,0,"life","relocate");if(*a==Action::Drop){actual_drop=r.dropped_id;break;}}
        if(actual_drop)scout(log,x,f,"reobserve");x.finish_relocation();auto&r=x.relocation(j);auto s=c.scene();
        ck(r.drop.id==actual_drop&&(!r.changed||(origin&&dest&&actual_drop&&actual_drop==id&&!same(*origin,*dest)&&s.object_seen[id-1]&&c.item_at(*dest)==id&&same(s.object[id-1],*dest))),"changed relocation not witnessed");
        log.row("relocation",",\"owner\":",m.owner,",\"index\":",j,",\"id\":",r.id,",\"origin\":",r.origin_seen?xy(r.origin):"null",",\"site\":",r.selected?xy(r.site):"null",",\"actual\":",actual_drop,",\"changed\":",r.changed,",\"start_step\":",r.start_step,",\"end_step\":",r.end_step,",\"start_cost\":",r.start_cost,",\"end_cost\":",r.end_cost,",\"done\":",c.done(),",\"scene\":",scene(s));
        if(!f.stale&&r.changed){ctrl(log,"witnessed_old_position_invalidated",m.owner,c.item_at(*origin)==0&&c.item_at(*dest)==id&&s.object_seen[id-1]&&same(s.object[id-1],*dest));f.stale=true;}
        snapshot(log,c,j==0?"L2_end":"L5_end");history(log,x,j==0?"L2_end":"L5_end");
    }
}
// Direct same-information finite calculation, independent of Meaning::predict/choice and Life::baseline.
// No caller may pass a label/native goal or a future trial. It only compares to the actual committed choice.
int relation(const OwnScene&s,int h){
    if(!s.object_seen[0]||!s.object_seen[1]||!s.station_seen||s.heading<0||s.heading>3)return 0;if(h==2||h==3)return h-1;
    long long a[2];for(int i=0;i<2;++i){long long dx=s.object[i].x-s.body.x,dy=s.object[i].y-s.body.y;
        a[i]=(h<2)?std::abs(s.object[i].x-s.station.x)+std::abs(s.object[i].y-s.station.y):std::array<long long,4>{dx,dy,-dx,-dy}[s.heading];}
    return a[0]==a[1]?0:((h==0||h==4)?a[0]<a[1]:a[0]>a[1])?1:2;
}
int direct(const Life&x,int&mask,unsigned&confirmed){
    mask=63;confirmed=0;for(int j=0;j<x.lesson_count();++j){const auto&e=x.lesson(j);
        const bool witnessed=e.received&&e.point>0&&e.pick.present&&e.pick.transferred&&e.pick.id==e.point&&relation(e.request.scene,0)!=0;
        ck(witnessed==e.confirmed,"independent lesson status disagrees");if(!witnessed)continue;++confirmed;
        for(int h=0;h<6;++h)if(int p=relation(e.request.scene,h);p&&p!=e.point)mask&=~(1<<h);
    }
    const auto&s=x.carry().scene();if(!confirmed||!legal(x.carry())||!mask)return 0;
    int unique=0;for(int h=0;h<6;++h)if(mask&(1<<h)){int q=relation(s,h);if(!q||(unique&&q!=unique))return 0;unique=q;}return unique;
}
void end_stage(Log&log,Slot&z){
    auto&x=*z.x;auto&c=x.carry();auto owner=z.m->owner;auto&r=x.relocation(1);const auto&e=x.lesson(1);
    // A missing second real transfer/change/current observation is NOT an invented L6 trial.
    if(!e.confirmed||!r.changed||!c.ready()||c.done()||c.view().holding){save(log,x,"final-stop");log.row("stopped",",\"owner\":",owner,",\"reason\":\"no_lawful_second_changed_cue\",\"stage_live\":",x.stage());return;}
    auto wb=c.world_bytes(),ab=c.actor_bytes();auto f0=x.knowledge().fingerprint();
    const auto k=x.knowledge();int mask;unsigned conf;int b4=direct(x,mask,conf);
    std::array<int,4> choices{};for(int j=0;j<4;++j)choices[j]=x.baseline(j);
    ck(x.baseline(4)==b4&&b4==choices[3]&&mask==k.mask(x.word())&&conf==k.confirmed(x.word())&&choices[0]==0,"unmerged fair comparator or nonblank B0");
    snapshot(log,c,"L6_cut");save(log,x,"cut");guard_snapshot(log,stem(owner)+"-cut",c);
    std::array<Carry,3> ctrlworlds{{Carry::restore(wb,ab,c.owner(),c.world()),Carry::restore(wb,ab,c.owner(),c.world()),Carry::restore(wb,ab,c.owner(),c.world())}};
    for(int j=0;j<3;++j)ck(ctrlworlds[j].world_bytes()==wb&&ctrlworlds[j].actor_bytes()==ab,"counterfactual not actual pre-outcome cut");
    log.row("frozen_choices",",\"owner\":",owner,",\"step\":",c.step(),",\"cost\":",c.cost(),",\"choices\":[",choices[0],",",choices[1],",",choices[2],",",choices[3],"],\"direct\":",b4,",\"direct_mask\":",mask,",\"direct_confirmed\":",conf,",\"world_fp\":\"",gnle7::checksum(wb),"\",\"actor_fp\":\"",gnle7::checksum(ab),"\",\"scene\":",scene(c.scene()));
    decision(log,x,6);ck(x.decision(2).choice==choices[3],"B34 not original life judgment");
    for(int j=0;j<4;++j){
        const char* name=std::array<const char*,4>{"B0","B1","B2","B34"}[j];
        const Carry& a=j<3?ctrlworlds[j]:c;
        ck(a.world_bytes()==wb&&a.actor_bytes()==ab,"suffix ran after outcome rather than from cut");
        const int step=a.step(),cost=a.cost();log.row("suffix_commit",",\"owner\":",owner,",\"arm\":\"",name,"\",\"choice\":",choices[j],",\"step\":",step,",\"cost\":",cost,",\"world_fp\":\"",gnle7::checksum(wb),"\",\"actor_fp\":\"",gnle7::checksum(ab),"\"");
        int id=j<3?pursue(log,ctrlworlds[j],choices[j],name,"withdrawal"):pursue(log,x,choices[j],name,"withdrawal");
        ck(choices[j]||(a.step()==step&&a.cost()==cost&&!id),"refusal changed physical state");log.row("suffix_result",",\"owner\":",owner,",\"arm\":\"",name,"\",\"choice\":",choices[j],",\"actual\":",id,",\"prepaid_step\":",step,",\"prepaid_cost\":",cost,",\"own_suffix_steps\":",a.step()-step,",\"own_suffix_charge\":",a.cost()-cost,",\"end_step\":",a.step(),",\"end_cost\":",a.cost());
        snapshot(log,a,"withdrawn_end",name);
    }
    ck(x.knowledge().fingerprint()==f0,"teaching after withdrawal");x.finish_choice();ck(x.stage()==7,"fully qualified withdrawal did not finish L7");history(log,x,"L7_final");save(log,x,"final");
}
void write_flags(Log&log,const Flags&f){std::string a;for(bool b:{f.pending,f.emptydrop,f.duppick,f.stale,f.foreign,f.replay,f.mask})a+=b?'1':'0';publish(log.dir/("p"+std::to_string(log.phase)+".controls"),a);}
Flags oldflags(const fs::path&dir){auto a=textfile(dir/"p1.controls");ck(a.size()==7&&a.find_first_not_of("01")==a.npos,"invalid control continuity");return {a[0]=='1',a[1]=='1',a[2]=='1',a[3]=='1',a[4]=='1',a[5]=='1',a[6]=='1'};}
int run(int p,const fs::path&input,const fs::path&dir){Log log(dir,p);log.row("process",",\"ppid\":",::getppid());auto ms=corpus(input);Flags f{};Slots slots;
    if(p==1){
        for(const auto&m:ms){
            auto x=Life::birth(Carry::birth(m.seed,m.ref,m.perm!=0,gnle3::law((m.owner-1)%4),m.owner,worldid(m.owner)),m.word);
            ck(x&&x->paused()&&x->stage()==0&&x->lesson_count()==0&&x->decision_count()==0&&x->relocation_count()==0&&x->knowledge().records()==0&&!x->knowledge().confirmed(m.word)&&x->carry().step()==0&&x->carry().cost()==0&&!x->carry().view().holding,"not a blank birth");
            snapshot(log,x->carry(),"birth");history(log,*x,"birth");
            auto st=x->carry().audit_state();bool vertical=true,horizontal=true;int wx=-1,wy=-1;
            for(int y=1;y<st.layout.n-1;++y)for(int a=1;a<st.layout.n-1;++a)if(st.layout.cells[y*st.layout.n+a].wall){if(wx>=0){vertical=vertical&&a==wx;horizontal=horizontal&&y==wy;}else{wx=a;wy=y;}}
            ck(wx>=0&&vertical!=horizontal,"single two-gate birth fence unqualified");int cut=vertical?wx-st.layout.start.x:wy-st.layout.start.y;
            ck(cut!=0,"birth origin on fence");auto native=facts(st);
            for(int id=1;id<=2;++id){auto q=native.obj[id-1];int coordinate=vertical?q.x:q.y;bool far=(cut>0?coordinate>cut:coordinate<cut);ck(coordinate!=cut&&far==(id==st.layout.target_object),"native original region shortcut not reconstructed");}
            log.row("birth_region",",\"owner\":",m.owner,",\"axis\":\"",vertical?"x":"y","\",\"fence\":",cut,",\"away_id\":",st.layout.target_object,",\"home_id\":",3-st.layout.target_object);
            if(!f.emptydrop){auto c=isolated(x->carry());int k=c.step();auto r=paid(log,c,Action::Drop,0,"C_empty_drop","control");ctrl(log,"illegal_drop_no_transfer",m.owner,!r.dropped&&!r.picked&&r.cost>0&&!r.next.holding&&c.step()==k+1);f.emptydrop=true;}
            x->resume();scout(log,*x,f,"scout");snapshot(log,x->carry(),"L0_cue");slots.push_back({&m,std::move(x)});
        }
        lessons(log,slots,f,0);
        for(auto&z:slots){auto&x=*z.x;auto&c=x.carry();bool accepted=x.lesson(0).confirmed&&x.relocation(0).changed&&c.ready()&&!c.done()&&!c.view().holding;
            save(log,x,accepted?"L2":"L2-stop");
            if(accepted&&!f.mask){auto b=x.pack();auto bad=Life::inconsistent_mask_for_control(b);ck(!bad.empty()&&bad!=b,"negative used original unchanged");publish(dir/"control-inconsistent.life",bad.data(),bad.size(),Life::JointLimit);
                bool no=rejects([&]{(void)Life::open(bad,c.owner(),c.world());});ctrl(log,"record_vs_saved_candidate",z.m->owner,no);f.mask=true;}
            if(!accepted)log.row("stopped",",\"owner\":",z.m->owner,",\"reason\":\"no_lawful_first_changed_cue\",\"stage_live\":",x.stage());
        }
        write_flags(log,f);
    }else if(p==2){
        log.prev(1);f=oldflags(dir);for(const auto&m:ms){
            auto yes=dir/(stem(m.owner)+"-L2.life"),no=dir/(stem(m.owner)+"-L2-stop.life");ck(fs::is_regular_file(yes)!=fs::is_regular_file(no),"first archive qualification");if(!fs::exists(yes))continue;
            auto x=reload(log,m,"L2");ck(x->stage()==3&&x->lesson_count()==1&&x->relocation_count()==1,"missing predecessors");x->resume();slots.push_back({&m,std::move(x)});
        }
        lessons(log,slots,f,1);for(auto&z:slots)end_stage(log,z);write_flags(log,f);
    }else{
        log.prev(1);log.prev(2);for(const auto&m:ms){
            bool eligible=fs::is_regular_file(dir/(stem(m.owner)+"-L2.life"));bool yes=fs::is_regular_file(dir/(stem(m.owner)+"-final.life")),no=fs::is_regular_file(dir/(stem(m.owner)+"-final-stop.life"));ck(int(yes)+int(no)==int(eligible),"final save qualification mismatch");if(!eligible)continue;
            auto x=reload(log,m,yes?"final":"final-stop");ck(x->stage()==(yes?7:6)&&x->lesson_count()==2&&x->relocation_count()==2,"reopened unexpected final phase");log.row("lifetime_verified",",\"owner\":",m.owner,",\"stage_live\":",x->stage(),",\"decision_count\":",x->decision_count(),",\"records\":",x->lesson_count(),",\"confirmed\":",x->knowledge().confirmed(m.word),",\"mask\":",int(x->knowledge().mask(m.word)),",\"fp\":\"",x->knowledge().fingerprint(),"\",\"new_actions\":0,\"new_teacher\":0");
        }
    }
    log.finish();return 0;
}
}
int main(int argc,char**argv){try{ck(argc==4,"usage: gnle11 p1|p2|p3 INPUT.tsv OUTDIR");std::string p=argv[1];ck(p=="p1"||p=="p2"||p=="p3","unknown phase");return run(p[1]-'0',argv[2],argv[3]);}catch(const std::exception&e){std::cerr<<"GNLE11 STOP: "<<e.what()<<"\n";return 1;}}
