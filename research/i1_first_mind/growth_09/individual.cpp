#include "individual.hpp"
#include <limits>
#include <cstdlib>
#include <stdexcept>

namespace gnle7 {
namespace {
using gnle3::TerrainObs;using gnle3::TerrainCommit;using gnle::Obs;using gnle::Action;using gnle::Task;
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool in(int x,int lo,int hi){return lo<=x&&x<=hi;}
bool same_base(const Obs& a,const Obs& b){
    if(a.dir!=b.dir||a.initial_dir!=b.initial_dir||a.holding!=b.holding||a.remaining!=b.remaining||
       a.task!=b.task||a.target_object!=b.target_object||a.target_station!=b.target_station)return false;
    for(std::size_t i=0;i<a.cells.size();++i){auto x=a.cells[i],y=b.cells[i];
        if(x.wall!=y.wall||x.station!=y.station||x.object!=y.object)return false;}return true;
}
bool same_obs(const TerrainObs& a,const TerrainObs& b){return a.surface==b.surface&&same_base(a.base,b.base);}
bool same_commit(const gnle::Commit& a,const gnle::Commit& b){return a.owner==b.owner&&a.step==b.step&&
    a.observation==b.observation&&a.action==b.action;}
void valid_obs(const TerrainObs& o){
    const auto& b=o.base;need(in(b.dir,0,3)&&in(b.initial_dir,0,3)&&in(b.holding,0,2)&&in(b.remaining,0,128)&&
       b.task==Task::Carry&&in(b.target_object,1,2)&&in(b.target_station,1,2),"public Carry observation fields");
    for(std::size_t i=0;i<25;++i){const auto& c=b.cells[i];int s=o.surface[i];
        need(in(c.wall,-1,1)&&in(c.station,0,2)&&in(c.object,0,2)&&
            (c.wall==0?in(s,0,2):(s==-1&&c.station==0&&c.object==0)),"observation cell");
    }need(b.cells[12].wall==0,"own center not visible");
}
void put_obs(Writer& w,const TerrainObs& o){
    valid_obs(o);const auto& b=o.base;
    w.u8(static_cast<std::uint8_t>(b.dir));w.u8(static_cast<std::uint8_t>(b.initial_dir));w.u8(static_cast<std::uint8_t>(b.holding));
    w.u8(static_cast<std::uint8_t>(b.remaining));w.u8(static_cast<std::uint8_t>(b.task));
    w.u8(static_cast<std::uint8_t>(b.target_object));w.u8(static_cast<std::uint8_t>(b.target_station));
    for(int i=0;i<25;++i){const auto& c=b.cells[i];
        w.u8(static_cast<std::uint8_t>(c.wall+1));w.u8(static_cast<std::uint8_t>(c.station));
        w.u8(static_cast<std::uint8_t>(c.object));w.u8(static_cast<std::uint8_t>(o.surface[i]+1));}
}
TerrainObs get_obs(Reader& r){
    TerrainObs o{};auto& b=o.base;b.dir=r.u8();b.initial_dir=r.u8();b.holding=r.u8();b.remaining=r.u8();
    const int t=r.u8();need(t==int(Task::Carry),"saved task");b.task=Task::Carry;
    b.target_object=r.u8();b.target_station=r.u8();
    for(int i=0;i<25;++i){auto& c=b.cells[i];c.wall=int(r.u8())-1;c.station=r.u8();c.object=r.u8();o.surface[i]=int(r.u8())-1;}
    valid_obs(o);return o;
}
void put_commit(Writer& w,const TerrainCommit& c){
    w.u64(c.base.owner);w.i32(c.base.step);w.u64(c.base.observation);w.u8(static_cast<std::uint8_t>(c.base.action));w.u64(c.observation);
}
TerrainCommit get_commit(Reader& r){TerrainCommit c{};c.base.owner=r.u64();c.base.step=r.i32();c.base.observation=r.u64();
    const int a=r.u8();need(in(a,int(Action::Forward),int(Action::Stop)),"last action");c.base.action=static_cast<Action>(a);
    c.observation=r.u64();return c;
}
}

Individual::Individual(std::uint64_t id):owner_(id){}
void Individual::begin_world(std::uint64_t wid,const TerrainObs& initial){
    need(!pending_&&!control_&&(!started_||(terminal_&&world_!=wid)),"cannot replace current live world");
    valid_obs(initial);need(initial.base.remaining==128&&initial.base.holding==0&&initial.base.dir==initial.base.initial_dir,
                            "not a new world observation");
    nav_.begin_empty_world();world_=wid;ob_=initial;step_=cost_total_=0;
    started_=true;pending_=success_=terminal_=has_last_=false;last_=Last{};current_=TerrainCommit{};
}
TerrainCommit Individual::decide(const TerrainObs& o,bool training){
    need(started_&&!terminal_&&!pending_&&step_<128,"decision boundary");
    need(same_obs(o,ob_),"observation not same as owner's latest receipt/initial view");
    std::array<bool,6> seen{};for(int h=0;h<2;++h)for(int s=0;s<3;++s)seen[3*h+s]=model_.known(s,h);
    // Same training navigation as GNLE03: unit travel and real entry coverage.
    const gnle3::CostModel unit(0);const auto a=nav_.decide(o,training?unit:model_,training?&seen:nullptr);
    current_={{owner_,step_,gnle::obs_hash(o.base),a},gnle3::obs_hash(o)};pending_=true;return current_;
}
void Individual::confirm(const gnle3::TerrainReceipt& r){
    need(started_&&pending_&&!terminal_&&r.base.accepted&&same_commit(r.commit.base,current_.base)&&
        same_commit(r.base.commit,current_.base)&&r.commit.observation==current_.observation,"not a receipt for owned pending action");
    valid_obs(r.next);need(same_base(r.base.next,r.next.base),"inconsistent receipt projections");
    const auto& a=ob_.base;const auto& b=r.next.base;const auto act=current_.base.action;
    const auto& f=a.cells[17];const bool open=f.wall==0;const int fs=ob_.surface[17];
    const bool move=act==Action::Forward&&open;
    const int newdir=act==Action::Left?(a.dir+3)%4:act==Action::Right?(a.dir+1)%4:a.dir;
    const bool pickup=act==Action::Pick&&open&&a.holding==0&&f.object!=0;
    const bool drop=act==Action::Drop&&open&&a.holding!=0&&f.object==0;
    int newhand=pickup?f.object:drop?0:a.holding;
    const bool won=drop&&a.holding==a.target_object&&f.station==a.target_station;
    need(a.remaining>0&&b.remaining==a.remaining-1&&a.task==b.task&&a.target_object==b.target_object&&
        a.target_station==b.target_station&&a.initial_dir==b.initial_dir&&b.dir==newdir&&b.holding==newhand&&
        r.base.moved==move&&r.base.success==won&&r.base.terminal==(won||act==Action::Stop||b.remaining==0),
        "receipt not consistent with own action, body and task");
    need(in(r.cost,1,6)&&(move?(in(fs,0,2)&&fs==r.next.surface[12]):r.cost==1)&&
         r.total==cost_total_+r.cost,"receipt cost inconsistent");
    need((!pickup||b.cells[17].object==0)&&(!drop||b.cells[17].object==a.holding),"receipt transfer mismatch");
    need(steps_!=std::numeric_limits<std::uint64_t>::max()&&
         (!move||(entries_!=std::numeric_limits<std::uint64_t>::max()&&model_.samples(fs,a.holding!=0)<65536)),
         "lifetime/learning capacity");
    nav_.confirm(ob_,r.next,move);
    if(move){model_.update(fs,a.holding!=0,r.cost);++entries_;}
    last_={current_,r.cost,a.holding,fs,move,gnle::obs_hash(b),gnle3::obs_hash(r.next)};
    ob_=r.next;++step_;++steps_;cost_total_=r.total;success_=won;terminal_=r.base.terminal;
    pending_=false;has_last_=true;current_=TerrainCommit{};
}
void Individual::validate_settled()const{
    need(started_&&!pending_&&!control_,"no settled persistable individual");valid_obs(ob_);
    need(in(step_,0,128)&&step_==128-ob_.base.remaining&&steps_>=std::uint64_t(step_)&&entries_<=steps_&&
        in(cost_total_,step_,step_*6)&&has_last_==(step_>0),"own step/age/expense");
    std::uint64_t ct=0;for(int h=0;h<2;++h)for(int s=0;s<3;++s)ct+=std::uint64_t(model_.samples(s,h));
    need(ct==entries_,"actual learnt-entry count");
    auto rel=nav_.relative_pos();need(in(rel.x,-step_,step_)&&in(rel.y,-step_,step_)&&
        std::abs(rel.x)+std::abs(rel.y)<=step_,"own pose exceeds elapsed steps");
    if(!has_last_){
        need(!terminal_&&!success_&&cost_total_==0&&ob_.base.holding==0&&ob_.base.dir==ob_.base.initial_dir&&
             nav_.known_cells()==0,"new world state");return;
    }
    const auto& p=last_.c.base;const auto a=p.action;
    need(p.owner==owner_&&p.step==step_-1&&in(int(a),0,5)&&in(last_.cost,1,6)&&
       in(last_.pre_hand,0,2)&&in(last_.front_surface,-1,2)&&
       (!last_.moved||(a==Action::Forward&&in(last_.front_surface,0,2)&&
            last_.front_surface==ob_.surface[12]&&ob_.base.holding==last_.pre_hand&&entries_>0&&
            model_.known(last_.front_surface,last_.pre_hand!=0)))&&
       (last_.moved||last_.cost==1)&&in(cost_total_-last_.cost,step_-1,(step_-1)*6)&&
       (a==Action::Pick||a==Action::Drop||ob_.base.holding==last_.pre_hand)&&
       last_.post_base==gnle::obs_hash(ob_.base)&&last_.post_terrain==gnle3::obs_hash(ob_)&&
       (!success_||(a==Action::Drop&&last_.pre_hand==ob_.base.target_object&&ob_.base.holding==0))&&
       terminal_==(success_||step_==128||a==Action::Stop)&&nav_.known_cells()!=0,"inconsistent last receipt");
}
Bytes Individual::export_state()const{
    validate_settled();Writer w;w.u8('G');w.u8('I');w.u8('7');w.u8(1);w.u64(owner_);w.u64(world_);
    w.u64(steps_);w.u64(entries_);w.i32(step_);w.i32(cost_total_);w.boolean(success_);w.boolean(terminal_);
    w.boolean(has_last_);put_obs(w,ob_);
    if(has_last_){put_commit(w,last_.c);w.u8(static_cast<std::uint8_t>(last_.cost));w.u8(static_cast<std::uint8_t>(last_.pre_hand));
        w.u8(static_cast<std::uint8_t>(last_.front_surface+1));w.boolean(last_.moved);w.u64(last_.post_base);w.u64(last_.post_terrain);}
    auto m=model_.export_state();auto n=nav_.export_state();w.u32(static_cast<std::uint32_t>(m.size()));w.blob(m);
    w.u32(static_cast<std::uint32_t>(n.size()));w.blob(n);return w.bytes;
}
Individual Individual::restore_state(const Bytes& data,std::uint64_t who,std::uint64_t wid){
    Reader r(data);need(r.u8()=='G'&&r.u8()=='I'&&r.u8()=='7'&&r.u8()==1,"individual schema");
    const auto owner=r.u64();const auto world=r.u64();need(owner==who&&world==wid,"owner/world mismatch");
    Individual v(owner);v.started_=true;v.world_=world;v.steps_=r.u64();v.entries_=r.u64();v.step_=r.i32();
    v.cost_total_=r.i32();v.success_=r.boolean();v.terminal_=r.boolean();v.has_last_=r.boolean();v.ob_=get_obs(r);
    if(v.has_last_){v.last_.c=get_commit(r);v.last_.cost=r.u8();v.last_.pre_hand=r.u8();v.last_.front_surface=int(r.u8())-1;
        v.last_.moved=r.boolean();v.last_.post_base=r.u64();v.last_.post_terrain=r.u64();}
    auto mlen=r.u32();need(mlen==32,"cost payload length");v.model_=gnle3::CostModel::restore_state(r.blob(mlen));
    auto nlen=r.u32();need(nlen==2503,"nav payload length");v.nav_.import_state(r.blob(nlen));
    r.end();v.validate_settled();return v;
}
void Individual::match_world(const TerrainObs& projection,int total,bool win,bool done)const{
    need(started_&&!pending_&&same_obs(ob_,projection)&&cost_total_==total&&success_==win&&terminal_==done,
         "individual disagrees with legal public world projection");
}
Individual Individual::unknown_cost_control()const{
    validate_settled();need(has_last_&&!terminal_&&last_.c.base.action==Action::Pick&&last_.pre_hand==0&&
                            ob_.base.holding==ob_.base.target_object,"control requires paid target-pick cut");
    Individual v=*this;v.model_=gnle3::CostModel(4);v.control_=true;return v;
}
} // namespace gnle7
