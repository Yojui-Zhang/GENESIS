#include "learner.hpp"
#include <stdexcept>

namespace gnle3 {
namespace {
using gnle::Action;
using gnle::Cell;
using gnle::Obs;
using gnle::Task;
constexpr int dx[]={0,1,0,-1},dy[]={-1,0,1,0};
constexpr double prior=3.5;
constexpr std::uint8_t start=255;
void check_input(int s,int h){
    if(h<0||h>1||s < -1||s>2)throw std::invalid_argument("not a surface/hand condition");
}
bool pickup_phase(const Obs& o){
    return o.task==Task::Pick||(o.task==Task::Carry&&o.holding==0);
}
bool goal_feature(const Cell& c,const Obs& o){
    if(c.wall!=0)return false;
    if(pickup_phase(o))return o.target_object>0&&c.object==o.target_object;
    if(o.task==Task::Reach)return o.target_station>0&&c.station==o.target_station;
    return o.holding==o.target_object&&o.target_station>0&&
           c.station==o.target_station&&c.object==0;
}
} // namespace

CostModel::CostModel(int arm):arm_(arm){
    if(arm<0||arm>5)throw std::invalid_argument("unknown cost-model arm");
}
void CostModel::set_known(const Law& law){
    if(arm_!=1)throw std::logic_error("only the explicit prior comparator takes a law");
    for(int h=0;h<2;++h)for(int s=0;s<3;++s){
        int v=law[h][s];
        if(v<1||v>6)throw std::invalid_argument("oracle cost outside [1,6]");
        if(initialized_&&value_[3*h+s]!=v)throw std::logic_error("replacement of live law");
    }
    for(int h=0;h<2;++h)for(int s=0;s<3;++s)
        value_[3*h+s]=static_cast<std::uint8_t>(law[h][s]);
    initialized_=true;
}
bool CostModel::known(int s,int h) const{
    check_input(s,h);
    if(s<0)return false;
    if(arm_==0)return true; // defined geometric distance, not empirical evidence
    if(arm_==1)return initialized_;
    if(arm_==2)return count_[s]!=0||count_[3+s]!=0;
    return count_[3*h+s]!=0;
}
int CostModel::samples(int s,int h) const{
    check_input(s,h);
    return s<0?0:static_cast<int>(count_[3*h+s]);
}
double CostModel::predict(int s,int h) const{
    check_input(s,h);
    if(arm_==0)return 1.0;
    if(!known(s,h))return prior;
    const int k=3*h+s;
    if(arm_==1||arm_==4)return value_[k];
    if(arm_==2)return static_cast<double>(sum_[s])/(count_[s]+count_[3+s]);
    return static_cast<double>(sum_[k])/count_[k];
}
void CostModel::update(int s,int h,int v){
    check_input(s,h);
    if(s<0||v<1||v>6)throw std::invalid_argument("not a valid observed entry cost");
    if(arm_==0||arm_==1)return;
    const int k=3*h+s;
    if(count_[k]>=65536U)throw std::overflow_error("entry capacity");
    if(arm_==4){
        if(count_[k]==0)value_[k]=static_cast<std::uint8_t>(v);
    }else if(arm_==2){
        sum_[s]+=static_cast<unsigned>(v); // per surface, no hand-specific value sums
    }else{
        sum_[k]+=static_cast<unsigned>(v);
    }
    ++count_[k];
}
std::uint64_t CostModel::fingerprint() const{
    // Logical fields in a fixed order, no pointers or padding. Provenance aid,
    // not an authentication scheme. Does not expose a law to the navigator.
    std::uint64_t out=14695981039346656037ULL;
    auto word=[&out](std::uint32_t v){
        for(int j=0;j<4;++j){out^=v&255U;out*=1099511628211ULL;v>>=8;}
    };
    word(static_cast<std::uint32_t>(arm_));word(initialized_?1U:0U);
    for(auto v:count_)word(v);
    for(auto v:sum_)word(v);
    for(auto v:value_)word(v);
    return out;
}

Navigator::Navigator(){
    for(auto& c:map_)c.wall=-1;
    surface_.fill(-1);
}
void Navigator::ingest(const TerrainObs& observation){
    const Obs& o=observation.base;
    const int d=o.dir,right=(d+1)%4;
    for(int f=-2;f<=2;++f)for(int r=-2;r<=2;++r){
        const int slot=(f+2)*5+r+2;
        const auto& c=o.cells[slot];
        const int s=observation.surface[slot];
        if(c.wall < -1||c.wall>1||(c.wall==0?(s<0||s>2):s!=-1))
            throw std::logic_error("invalid public surface or visibility");
        const int k=key(x_+f*dx[d]+r*dx[right],y_+f*dy[d]+r*dy[right]);
        if(k>=0&&c.wall>=0){map_[k]=c;surface_[k]=static_cast<std::int8_t>(s);}
    }
}
bool Navigator::less(int a,int b) const{
    return distance_[a]<distance_[b]||
           (distance_[a]==distance_[b]&&serial_[a]<serial_[b]);
}
void Navigator::ascend(int i,int pose){
    while(i>0){
        int parent=(i-1)/2,other=heap_[parent];
        if(!less(pose,other))break;
        heap_[i]=static_cast<std::uint16_t>(other);
        index_[other]=static_cast<std::int16_t>(i);i=parent;
    }
    heap_[i]=static_cast<std::uint16_t>(pose);
    index_[pose]=static_cast<std::int16_t>(i);
}
void Navigator::put(int pose){
    // One slot per pose. On a strictly cheaper route keep first insertion
    // serial; equal relaxations never displace the established first action.
    int i=index_[pose];
    if(i==-1){i=heap_size_++;serial_[pose]=next_serial_++;}
    ascend(i,pose);
}
int Navigator::pop(){
    const int out=heap_[0],last=heap_[--heap_size_];
    index_[out]=-2; // settled; positive expenses prohibit a cheaper later route
    if(heap_size_!=0){
        int i=0;
        for(;;){
            int child=i*2+1;
            if(child>=heap_size_)break;
            if(child+1<heap_size_&&less(heap_[child+1],heap_[child]))++child;
            int other=heap_[child];
            if(!less(other,last))break;
            heap_[i]=static_cast<std::uint16_t>(other);
            index_[other]=static_cast<std::int16_t>(i);i=child;
        }
        heap_[i]=static_cast<std::uint16_t>(last);index_[last]=static_cast<std::int16_t>(i);
    }
    return out;
}

Action Navigator::decide(const TerrainObs& observation,const CostModel& model,
                         const std::array<bool,6>* training_seen){
    const Obs& o=observation.base;
    if(o.remaining<=0||o.dir<0||o.dir>3||o.holding<0)
        throw std::logic_error("no live public observation");
    ingest(observation);
    const int home=key(x_,y_),origin=4*home+o.dir,h=int(o.holding!=0);
    if(map_[home].wall!=0)throw std::logic_error("agent must observe its own floor");
    bool need=false;
    if(training_seen)for(int s=0;s<3;++s)if(!(*training_seen)[3*h+s])need=true;
    index_.fill(-1);heap_size_=0;next_serial_=0;
    distance_[origin]=0.0;first_[origin]=start;put(origin);
    Action frontier=Action::Stop,goal=Action::Stop;
    while(heap_size_!=0){
        int p=pop(),k=p/4,d=p%4,x=k%Side,y=k/Side;
        int front=key(x+dx[d],y+dy[d]);
        auto first=first_[p];
        const bool open=front>=0&&map_[front].wall==0;
        auto action=[first](Action last){
            return first==start?last:static_cast<Action>(first);
        };
        // A turn or an observation alone is not surface experience. Select a
        // reachable actual ENTER edge, including lawful re-entry into the
        // original floor. Under common T1 unit weight all such edges cost 1.
        if(need&&open&&!(*training_seen)[3*h+surface_[front]])
            return action(Action::Forward);
        if(goal==Action::Stop){
            if(o.task==Task::Reach){
                if(k!=home&&goal_feature(map_[k],o))goal=action(Action::Forward);
            }else if(open&&goal_feature(map_[front],o)){
                goal=action(pickup_phase(o)?Action::Pick:Action::Drop);
            }
            if(goal!=Action::Stop&&!need)return goal;
        }
        if(frontier==Action::Stop&&k!=home){
            for(int j=0;j<4;++j){
                int q=key(x+dx[j],y+dy[j]);
                if(q>=0&&map_[q].wall==-1){frontier=action(Action::Forward);break;}
            }
        }
        auto relax=[&](int q,Action step,double price){
            if(index_[q]==-2)return;
            double next=distance_[p]+price;
            if(index_[q]!=-1&&!(next<distance_[q]))return;
            first_[q]=static_cast<std::uint8_t>(action(step));
            distance_[q]=next;put(q);
        };
        if(open)relax(front*4+d,Action::Forward,
                      training_seen?1.0:model.predict(surface_[front],h));
        relax(4*k+(d+3)%4,Action::Left,1.0);
        relax(4*k+(d+1)%4,Action::Right,1.0);
    }
    if(need&&frontier!=Action::Stop)return frontier;
    return goal!=Action::Stop?goal:frontier;
}
void Navigator::confirm(const TerrainObs& before,const TerrainObs& after,bool moved){
    const Obs& a=before.base;const Obs& b=after.base;
    if(a.dir<0||a.dir>3||b.dir<0||b.dir>3||a.remaining<=0||
       b.remaining!=a.remaining-1||a.initial_dir!=b.initial_dir||a.task!=b.task||
       a.target_object!=b.target_object||a.target_station!=b.target_station)
        throw std::logic_error("navigation observation gap");
    if(moved){
        if(a.dir!=b.dir||a.holding!=b.holding||a.cells[17].wall!=0||
           b.cells[12].wall!=0||before.surface[17]!=after.surface[12])
            throw std::logic_error("not a witnessed own displacement");
        const int nx=x_+dx[a.dir],ny=y_+dy[a.dir];
        if(key(nx,ny)<0)throw std::logic_error("relative map capacity");
        x_=nx;y_=ny;
    }
}
} // namespace gnle3

// GNLE-07: canonical semantic state only. No legacy policy/learning change.
namespace gnle3 {
gnle7::Bytes CostModel::export_state() const {
    if(arm_!=4||initialized_)throw std::logic_error("not First Exact");
    gnle7::Writer w;w.u8(1);w.u8(4);
    for(int i=0;i<6;++i){
        if(sum_[i]||count_[i]>65536u||(!count_[i]&&value_[i])||
           (count_[i]&&(value_[i]<1||value_[i]>6)))throw std::logic_error("bad live cost state");
        w.u32(count_[i]);w.u8(value_[i]);
    }return w.bytes;
}
CostModel CostModel::restore_state(const gnle7::Bytes& b) {
    gnle7::Reader r(b);if(r.u8()!=1||r.u8()!=4)throw std::runtime_error("cost schema/arm");
    CostModel out(4);
    for(int i=0;i<6;++i){
        auto n=r.u32();auto v=r.u8();
        if(n>65536u||(!n&&v)||(n&&(v<1||v>6)))throw std::runtime_error("cost count/value");
        out.count_[i]=n;out.value_[i]=v;
    }r.end();return out;
}
namespace {
void check_saved_cell(const gnle::Cell& c,int surf){
    if(c.wall< -1||c.wall>1||c.station<0||c.station>2||c.object<0||c.object>2||
       (c.wall==0?(surf<0||surf>2):(surf!=-1||c.station||c.object)))
        throw std::runtime_error("bad remembered cell");
}
}
gnle7::Bytes Navigator::export_state()const{
    if(key(x_,y_)<0)throw std::logic_error("relative position");
    gnle7::Writer w;w.u8(1);w.u8(static_cast<std::uint8_t>(x_));w.u8(static_cast<std::uint8_t>(y_));
    for(int i=0;i<N;++i){const auto& c=map_[i];const int s=surface_[i];check_saved_cell(c,s);
        w.u8(static_cast<std::uint8_t>(c.wall+1));w.u8(static_cast<std::uint8_t>(c.station));
        w.u8(static_cast<std::uint8_t>(c.object));w.u8(static_cast<std::uint8_t>(s+1));
    }return w.bytes;
}
Navigator Navigator::restore_state(const gnle7::Bytes& b){
    Navigator n;n.import_state(b);return n;
}
void Navigator::begin_empty_world(){
    x_=Mid;y_=Mid;map_.fill(gnle::Cell{-1,0,0});surface_.fill(-1);
    heap_size_=0;next_serial_=0; // index and reachable search data initialized by next decide()
}
void Navigator::import_state(const gnle7::Bytes& b){
    gnle7::Reader r(b);if(r.u8()!=1)throw std::runtime_error("nav schema");
    x_=r.u8();y_=r.u8();if(key(x_,y_)<0)throw std::runtime_error("relative position");
    for(int i=0;i<N;++i){auto& c=map_[i];c.wall=int(r.u8())-1;c.station=r.u8();c.object=r.u8();
        int s=int(r.u8())-1;check_saved_cell(c,s);surface_[i]=static_cast<std::int8_t>(s);
    }r.end();heap_size_=0;next_serial_=0;
}
std::size_t Navigator::known_cells()const{
    std::size_t n=0;for(const auto& c:map_)if(c.wall!=-1)++n;return n;
}
} // namespace gnle3
