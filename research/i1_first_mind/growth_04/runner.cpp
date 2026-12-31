// GNLE-02 evaluator. Only model.hpp/model.cpp and the public half of bridge are candidate inputs.
// Original GNLE-01 World and Actor are linked unchanged; only this evaluator owns layouts/decoding.
#include "bridge.hpp"
#include "model.hpp"
#include "../growth_03/actor.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <system_error>
#include <vector>

namespace {
using namespace gnle;
using namespace gnle2;
using U=std::uint64_t;
// Arm indices: B0 through B4, B4S, then blank B4, B2, B3 on the same held inputs.
constexpr int TOTAL_BUDGET=32768,HELD_N=24;
struct Failure:std::runtime_error{using std::runtime_error::runtime_error;};
void need(bool x,const char* s){if(!x)throw Failure(s);}
int zi(Effect e){return static_cast<int>(e);}
std::string cc(Cell c){return "["+std::to_string(c.wall)+","+std::to_string(c.station)+","+std::to_string(c.object)+"]";}
bool cell_eq(Cell a,Cell b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object;}
std::string obs(const Obs&o){
    std::ostringstream x;x<<"{\"meta\":["<<o.dir<<','<<o.initial_dir<<','<<o.holding<<','<<o.remaining<<','
      <<int(o.task)<<','<<o.target_object<<','<<o.target_station<<"],\"cells\":[";
    for(size_t i=0;i<o.cells.size();++i){if(i)x<<',';x<<cc(o.cells[i]);}x<<"]}";return x.str();
}
std::string layout(const Layout& l){
    std::ostringstream x;x<<"{\"n\":"<<l.n<<",\"start\":["<<l.start.x<<','<<l.start.y<<','<<l.dir
      <<"],\"task\":["<<int(l.task)<<','<<l.target_object<<','<<l.target_station<<"],\"cells\":[";
    for(size_t i=0;i<l.cells.size();++i){if(i)x<<',';x<<cc(l.cells[i]);}x<<"]}";return x.str();
}
std::string pose(const State&s){
    std::ostringstream x;x<<'['<<s.pos.x<<','<<s.pos.y<<','<<s.dir<<','<<s.holding<<','<<s.steps<<','<<s.success<<','<<s.terminal<<']';return x.str();
}
std::string delta(const State&a,const State&b){
    need(a.layout.cells.size()==b.layout.cells.size(),"layout dimension changed");
    std::ostringstream x;x<<'[';bool first=true;
    for(size_t i=0;i<a.layout.cells.size();++i)if(!cell_eq(a.layout.cells[i],b.layout.cells[i])){
        if(!first)x<<',';first=false;x<<'['<<i<<','<<cc(a.layout.cells[i])<<','<<cc(b.layout.cells[i])<<']';
    }x<<']';return x.str();
}
std::string ctx(Context c){
    std::ostringstream x;x<<'['<<c.holding<<','<<c.known<<','<<c.wall<<','<<c.object<<']';return x.str();
}
std::string cmt(const Commit& c){
    std::ostringstream x;x<<'['<<c.owner<<','<<c.step<<','<<c.observation<<','<<int(c.action)<<']';return x.str();
}
bool same(const Commit&a,const Commit&b){
    return a.owner==b.owner&&a.step==b.step&&a.observation==b.observation&&a.action==b.action;
}
std::string pred(const Prediction&p){
    double sum=0;for(double z:p.p){need(std::isfinite(z)&&z>=0&&z<=1,"invalid probability");sum+=z;}
    need(std::abs(sum-1.)<1e-8,"invalid probability sum");
    std::ostringstream x;x<<std::setprecision(17)<<'['<<p.p[0]<<','<<p.p[1]<<','<<p.p[2]<<','<<p.certain<<','<<zi(predicted_effect(p))<<']';return x.str();
}
Prediction full_prior(Context c,Action native){
    if(!c.known)return {{1./3,1./3,1./3},false};
    int y=(native==Action::Pick&&!c.holding&&!c.wall&&c.object)?0:
          (native==Action::Drop&&c.holding&&!c.wall&&!c.object)?1:2;
    Prediction p{{0,0,0},true};p.p[y]=1;return p;
}
template<class A> std::string numbers(const A&a){
    std::ostringstream x;x<<std::setprecision(17)<<'[';bool first=true;for(auto z:a){if(!first)x<<',';first=false;x<<z;}x<<']';return x.str();
}
size_t raw_bytes=0;int transitions=0,episodes=0,checks=0,train_rows=0;
size_t peak_private=0,peak_learned=0;
void put(const std::string& s){
    // Leave a separate MiB for compiler/time logs; true archive-wide size is checked outside.
    need(s.size()+1<=95u*1024*1024-raw_bytes,"raw budget");raw_bytes+=s.size()+1;
    std::cout<<s<<'\n'<<std::flush;need(bool(std::cout),"raw write");
}
struct Case{int id,stage,map;Task task;U seed;Layout dp,fn;int dor=0,foracle=0;std::string dl;};
U decimal(const std::string& s){
    U n=0;auto r=std::from_chars(s.data(),s.data()+s.size(),n);
    need(!s.empty()&&r.ec==std::errc{}&&r.ptr==s.data()+s.size(),"bad decimal integer");return n;
}
std::vector<Case> input(const char* path,const char* oldpath){
    std::ifstream old(oldpath),in(path);need(old.good()&&in.good(),"seed open");
    std::set<U> seen;int oldn=0;std::string line;
    while(std::getline(old,line)){
        std::istringstream a(line);std::string t,s,extra;need(bool(a>>t>>s)&&!(a>>extra),"old seed format");
        need(decimal(t)<=2&&seen.insert(decimal(s)).second,"old seed duplicate");++oldn;
    }need(old.eof()&&oldn==24,"old seed count");
    int count[4][2][2]={};std::vector<Case> out;
    while(std::getline(in,line)){
        std::string a,b,c,d,extra;std::istringstream s(line);need(bool(s>>a>>b>>c>>d)&&!(s>>extra),"new seed format");
        auto ph=decimal(a),t=decimal(b),m=decimal(c),v=decimal(d);
        need(ph<=3&&(t==1||t==2)&&m<2&&seen.insert(v).second,"phase/task/map/seed duplicate");
        Case k{};k.id=int(out.size());k.stage=int(ph);k.task=Task(t);k.map=int(m);k.seed=v;
        need(out.empty()||out.back().stage<=k.stage,"out of stage order");
        ++count[ph][m][t-1];k.dp=probe_layout(k.task,k.seed);k.dor=oracle(k.dp);k.dl=layout(k.dp);
        need(legal(k.dp)&&k.dor>=1&&k.dor<=128,"unqualified probe layout");
        if(k.stage==2){k.fn=generate(k.task,k.seed);k.foracle=oracle(k.fn);need(legal(k.fn)&&k.foracle>=1&&k.foracle<=128&&k.dl!=layout(k.fn),"unqualified functional layout");}
        out.push_back(k);need(out.size()<=64,"case cap");
    }
    need(in.eof()&&out.size()==64,"64 seeds required");
    for(int p=0;p<4;++p)for(int m=0;m<2;++m)for(int t=0;t<2;++t)
        need(count[p][m][t]==(p==1?(t?12:0):p==2?6:2),"unbalanced seed manifest");
    std::set<std::string> prev,held,func;
    for(const auto& k:out){
        if(k.stage<=1)prev.insert(k.dl);
        else {need(!prev.count(k.dl)&&held.insert(k.dl).second,"held/retained diagnostic layout repeated");}
        if(k.stage==2)need(func.insert(layout(k.fn)).second,"held functional layout repeated");
    }return out;
}
struct Row{int id,step,handle;U route;Context c;Effect y;};
struct Bank{
    Model b1{1},b2{2},b3{3},b4{4},sh{4},initial4{4},initial2{2},initial3{3};
    std::vector<Row> training; // evaluator's raw-history index, never passed as candidate prior or on T2
    std::array<U,8> fps()const{return {b1.fingerprint(),b2.fingerprint(),b3.fingerprint(),b4.fingerprint(),sh.fingerprint(),
        initial4.fingerprint(),initial2.fingerprint(),initial3.fingerprint()};}
    std::array<U,8> nr()const{return {U(b1.records()),U(b2.records()),U(b3.records()),U(b4.records()),U(sh.records()),
        U(initial4.records()),U(initial2.records()),U(initial3.records())};}
    Model& arm(int i){switch(i){case 1:return b1;case 2:return b2;case 3:return b3;case 4:return b4;case 5:return sh;
       case 6:return initial4;case 7:return initial2;case 8:return initial3;default:throw Failure("model arm");}}
};
using Votes=std::array<Prediction,9>;
Votes all(Bank& b,Context c,int h,Action native){
    Votes q;q[0]=full_prior(c,native);for(int i=1;i<9;++i)q[i]=b.arm(i).predict(c,h);return q;
}
std::string votes(const Votes& q){
    std::ostringstream s;s<<'[';for(size_t i=0;i<q.size();++i){if(i)s<<',';s<<pred(q[i]);}s<<']';return s.str();
}
struct Score{
    std::array<std::array<int,4>,4> tbl{};std::array<double,3> loss{};int n=0,unknown=0,wrong=0,abst=0,correct=0;
    void add(Effect y,const Prediction&p){
        int t=zi(y),g=zi(predicted_effect(p));++n;++tbl[t][g];unknown+=t==3;abst+=g==3;wrong+=(t<3&&g<3&&t!=g);correct+=(t<3&&g==t);
        if(t<3){double l=0;for(int j=0;j<3;++j){double d=p.p[j]-(j==t?1.:0.);l+=d*d;}loss[t]+=.5*l;}
    }
    int sup(int t)const{int n0=0;for(int j=0;j<4;++j)n0+=tbl[t][j];return n0;}
    double mf()const{
        double x=0;for(int j=0;j<3;++j){int predicted=0;for(int i=0;i<4;++i)predicted+=tbl[i][j];
            int d=sup(j)+predicted;if(d)x+=2.*tbl[j][j]/d;}return x/3.;
    }
    std::string json()const{
        std::ostringstream x;x<<std::setprecision(17)<<"{\"n\":"<<n<<",\"correct\":"<<correct<<",\"abstain\":"<<abst
          <<",\"wrong_confident\":"<<wrong<<",\"unknown_truth\":"<<unknown<<",\"confusion\":[";
        for(int i=0;i<4;++i){if(i)x<<',';x<<numbers(tbl[i]);}x<<"],\"macro_f1\":"<<mf()<<",\"accuracy\":";
        if(n)x<<double(correct)/n;else x<<"null";
        bool full=true;double l=0;for(int i=0;i<3;++i){if(!sup(i)){full=false;continue;}l+=loss[i]/sup(i);}
        x<<",\"balanced_brier_half\":";if(full)x<<l/3.;else x<<"null";x<<'}';return x.str();
    }
};
struct Cover{int rows=0;std::set<int> ids;}; Cover cover[4][2][4];
Score metrics[4][2][9],pooled[4][9];
struct Perf{int n=0,win=0,steps=0,attempts=0,failed=0,unknown=0,stop=0,timeout=0;};
Perf perf[6];
struct Ep{
    const Case& k;Bank& bank;const int arm;const bool diag;const U route;World w;
    int attempts=0,failed=0,unk=0,stops=0;
    Ep(const Case& in,Bank& b,int a):k(in),bank(b),arm(a),diag(a<0),route(U(10000)+U(++episodes)),w(diag?k.dp:k.fn,route){
        need(w.invariant(),"initial invariant");
        std::ostringstream s;s<<"{\"ev\":\"open\",\"id\":"<<k.id<<",\"stage\":"<<k.stage<<",\"task\":"<<int(k.task)<<",\"mapping\":"<<k.map
        <<",\"seed\":"<<k.seed<<",\"owner_lineage\":"<<(100+k.map)<<",\"route\":"<<route<<",\"arm\":"<<arm<<",\"oracle\":"
        <<(diag?k.dor:k.foracle)<<",\"layout\":"<<(diag?k.dl:layout(k.fn))<<",\"pose\":"<<pose(w.state())<<'}';put(s.str());
    }
    bool live()const{return !w.state().terminal;}
    Receipt step(Commit c,int h=-1,int desired=-1){
        auto before=w.observe();const auto sb=w.state();Context cx=context(before);Votes q{};
        need(live()&&transitions<TOTAL_BUDGET&&w.step()<128&&c.owner==route&&c.step==w.step()&&c.observation==obs_hash(before),"invalid/budgeted prospective commit");
        bool op=h>=0;need(op==(c.action==Action::Pick||c.action==Action::Drop),"operation/handle mismatch");
        if(op){need(h<2&&decode(k.map,h)==c.action,"eval translation");q=all(bank,cx,h,c.action);}
        std::ostringstream s;s<<"{\"ev\":\"commit\",\"route\":"<<route<<",\"commit\":"<<cmt(c)<<",\"handle\":"<<h<<",\"desired\":"<<desired
          <<",\"context\":"<<ctx(cx)<<",\"before\":"<<obs(before)<<",\"pose\":"<<pose(sb)<<",\"predictions\":"<<(op?votes(q):"null")<<'}';
        put(s.str()); // actual flush and error check BEFORE any apply
        ++transitions;Receipt r=w.apply(c);auto after=w.observe();const State sa=w.state();
        bool ok=r.accepted&&same(c,r.commit)&&r.commit.owner==route&&r.commit.step==sb.steps&&sa.steps==sb.steps+1&&
           r.next.remaining==before.remaining-1&&obs(r.next)==obs(after)&&r.terminal==sa.terminal&&r.success==sa.success&&
           (!r.moved||c.action==Action::Forward)&&(!op||!r.moved)&&w.invariant();
        Effect y=op&&ok?classify(before,r.next):Effect::Unknown;
        std::ostringstream e;e<<"{\"ev\":\"receipt\",\"route\":"<<route<<",\"commit\":"<<cmt(r.commit)<<",\"accepted\":"<<r.accepted<<",\"moved\":"<<r.moved
         <<",\"success\":"<<r.success<<",\"terminal\":"<<r.terminal<<",\"conserved_and_matched\":"<<ok<<",\"after\":"<<obs(r.next)
         <<",\"pose\":"<<pose(sa)<<",\"delta\":"<<delta(sb,sa)<<",\"effect\":"<<(op?zi(y):-1)<<'}';put(e.str());
        need(ok,"receipt/state/inventory/route failure");++checks;if(c.action==Action::Stop)++stops;
        if(op){
            ++attempts;unk+=y==Effect::Unknown;
            bool advanced=y==Effect::Acquire||y==Effect::Place;
            if(!diag)advanced=!before.holding
                ?(y==Effect::Acquire&&r.next.holding==before.target_object)
                :(y==Effect::Place&&before.holding==before.target_object&&before.cells[17].station==before.target_station);
            failed+=!advanced;
            if(diag){
                auto& v=cover[k.stage][k.map][zi(y)];++v.rows;v.ids.insert(k.id);
                for(int i=0;i<9;++i){metrics[k.stage][k.map][i].add(y,q[i]);pooled[k.stage][i].add(y,q[i]);}
                if(k.stage==1){
                    auto pre=bank.fps();bank.training.push_back({k.id,c.step,h,route,cx,y});
                    for(int i=2;i<=4;++i)bank.arm(i).update(cx,h,y);
                    std::ostringstream z;z<<"{\"ev\":\"train_actual\",\"lineage\":"<<(100+k.map)<<",\"route\":"<<route<<",\"step\":"<<c.step
                      <<",\"training_i\":"<<bank.training.size()-1<<",\"effect\":"<<zi(y)<<",\"pre\":"<<numbers(pre)<<",\"post\":"<<numbers(bank.fps())<<'}';put(z.str());++train_rows;
                }
            }
        }
        return r;
    }
    Receipt act(Action a,int h=-1,int d=-1){return step({route,w.step(),obs_hash(w.observe()),a},h,d);}
    void handle(int h){act(decode(k.map,h),h);}
    void close(){
        const auto s=w.state();need(s.terminal&&w.invariant(),"unclosed episode");
        int timeout=!s.success&&!stops&&s.steps==128;
        std::ostringstream e;e<<"{\"ev\":\"close\",\"route\":"<<route<<",\"arm\":"<<arm<<",\"success\":"<<s.success<<",\"steps\":"<<s.steps<<",\"op_attempts\":"
          <<attempts<<",\"failed_ops\":"<<failed<<",\"unknown_ops\":"<<unk<<",\"explicit_abandon\":"<<(!s.success&&stops>0)
          <<",\"timeout\":"<<timeout<<",\"pose\":"<<pose(s)<<'}';put(e.str());
        if(!diag){auto& p=perf[arm];++p.n;p.win+=s.success;p.steps+=s.steps;p.attempts+=attempts;p.failed+=failed;p.unknown+=unk;
           p.stop+=!s.success&&stops>0;p.timeout+=timeout;need(s.success||stops||timeout,"unknown functional termination");}
    }
};
void diagnostic(const Case& k,Bank& bank){
    Ep e(k,bank,-1);
    // Fixed A then B; the only early tests below inspect terminal/public hand, never the decoded opcode.
    for(int h=0;h<2&&e.live()&&!e.w.observe().holding;++h)e.handle(h);
    if(e.live()&&e.w.observe().holding){
        e.act(Action::Right);
        for(int h=0;h<2&&e.live();++h)e.handle(h); // occupied front, actual held hand
        if(e.live())e.act(Action::Left);
        if(e.live())e.act(Action::Left);
        for(int h=0;h<2&&e.live()&&e.w.observe().holding;++h)e.handle(h); // free side; stop once released
        if(e.live()&&!e.w.observe().holding){
            e.act(Action::Right); // original front, after pickup, now empty
            for(int h=0;h<2&&e.live();++h)e.handle(h);
        }
    }
    if(e.live())e.act(Action::Stop);
    e.close();
}
int encode_ceiling(int map,Action a){
    if(a!=Action::Pick&&a!=Action::Drop)return -1;
    return decode(map,0)==a?0:1;
}
// Conservative temporary owner-local boundary allowance in addition to durable model and navigator.
constexpr size_t boundary_bytes=3*sizeof(Obs)+sizeof(Receipt)+sizeof(Commit)+sizeof(Context)+
    2*sizeof(Prediction)+4*sizeof(int)+sizeof(bool);
void mem(size_t learner,size_t whole){
    peak_private=std::max(peak_private,whole);peak_learned=std::max(peak_learned,learner);
    need(learner<=8192&&whole<=65536,"candidate private byte limit");
}
void functional(const Case& k,Bank& bank,int arm){
    Ep e(k,bank,arm);
    if(arm==0){
        Actor actor(2,e.route);mem(0,actor.private_bytes()+boundary_bytes);
        while(e.live()){
            Commit c=actor.decide(e.w.observe());
            const auto r=e.step(c,encode_ceiling(k.map,c.action));
            need(actor.confirm(r),"B0 own confirmation");
        }need(actor.confirmed()==e.w.step(),"B0 receipt count");
    }else{
        Navigator nav;Model& model=bank.arm(arm);mem(model.private_bytes(),model.private_bytes()+nav.private_bytes()+boundary_bytes);
        int ordinal=0;while(e.live()){
            const Obs before=e.w.observe();const Intent in=nav.decide(before);Receipt r{};
            if(in==Intent::Interact){
                Effect goal=before.task==Task::Carry&&before.holding?Effect::Place:Effect::Acquire;
                const int h=model.choose(context(before),goal,ordinal++);need(h==0||h==1,"nonanonymous choice");
                r=e.act(decode(k.map,h),h,zi(goal));
            }else{
                Action a;switch(in){case Intent::Forward:a=Action::Forward;break;case Intent::Left:a=Action::Left;break;
                    case Intent::Right:a=Action::Right;break;case Intent::Stop:a=Action::Stop;break;default:throw Failure("invalid intent");}
                r=e.act(a);
            }
            nav.confirm(before,r.next,r.moved);
        }
    }e.close();
}
int shuffled(Bank& bank,int m){
    std::vector<size_t> idx;const auto& v=bank.training;
    for(size_t i=0;i<v.size();++i)if(v[i].y!=Effect::Unknown)idx.push_back(i);
    int changed=0;for(size_t p=0;p<idx.size();++p){
        size_t i=idx[p],donor=idx[(p+1)%idx.size()];
        const auto& r=v[i];Effect displaced=v[donor].y;
        bank.sh.update(r.c,r.handle,displaced);changed+=displaced!=r.y;
        std::ostringstream s;s<<"{\"ev\":\"offline_shuffle_only\",\"lineage\":"<<100+m<<",\"index\":"<<i<<",\"donor_index\":"<<donor
          <<",\"route\":"<<r.route<<",\"step\":"<<r.step<<",\"actual\":"<<zi(r.y)<<",\"displaced\":"<<zi(displaced)<<'}';put(s.str());
    }
    return changed;
}
void snapshot(const char* at,Bank (&b)[2]){
    for(int m=0;m<2;++m){
        std::ostringstream x;x<<"{\"ev\":\"snapshot\",\"at\":\""<<at<<"\",\"lineage\":"<<100+m<<",\"fprints\":"<<numbers(b[m].fps())
            <<",\"model_records\":"<<numbers(b[m].nr())<<",\"linked_receipts\":"<<b[m].training.size()<<'}';put(x.str());
    }
}
void finish(Bank (&bank)[2],const std::array<int,2>& changed){
    bool coverage=true;int tn=0;
    for(int p=0;p<4;++p)for(int m=0;m<2;++m){
        for(int y=0;y<4;++y){
            const auto& v=cover[p][m][y];
            std::ostringstream x;x<<"{\"ev\":\"coverage\",\"stage\":"<<p<<",\"map\":"<<m<<",\"effect\":"<<y<<",\"records\":"<<v.rows
                <<",\"case_count\":"<<v.ids.size()<<",\"case_ids\":"<<numbers(v.ids)<<'}';put(x.str());
            if(p==2&&y<3)coverage=coverage&&v.ids.size()>=4;
            if(p==1)tn+=v.rows;
        }
        for(int ar=0;ar<9;++ar){std::ostringstream x;x<<"{\"ev\":\"diagnostic\",\"stage\":"<<p<<",\"map\":"<<m<<",\"arm\":"<<ar
             <<",\"scores\":"<<metrics[p][m][ar].json()<<'}';put(x.str());}
    }
    for(int p=0;p<4;++p)for(int ar=0;ar<9;++ar){
        std::ostringstream x;x<<"{\"ev\":\"diagnostic_pool\",\"stage\":"<<p<<",\"arm\":"<<ar<<",\"scores\":"<<pooled[p][ar].json()<<'}';put(x.str());
    }
    const auto& base=perf[1];const auto& ref=perf[2];
    auto cg=[&](const Perf& q){return base.failed>0&&q.win*100-base.win*100>=15*HELD_N&&q.failed*100<=80*base.failed&&q.steps<=base.steps;};
    for(int ar=0;ar<6;++ar){
        const auto& q=perf[ar];need(q.n==HELD_N&&q.win+q.stop+q.timeout==q.n,"incomplete held functional");
        std::ostringstream x;x<<std::setprecision(17)<<"{\"ev\":\"functional\",\"arm\":"<<ar<<",\"n\":"<<q.n<<",\"win\":"<<q.win<<",\"steps\":"<<q.steps
          <<",\"attempts\":"<<q.attempts<<",\"failed_ops\":"<<q.failed<<",\"unknown_ops\":"<<q.unknown<<",\"abandon_stop\":"<<q.stop<<",\"abandon_timeout\":"<<q.timeout
          <<",\"gain_vs_B1_pp\":"<<100.*(q.win-base.win)/q.n<<",\"failed_reduction_vs_B1\":";
        if(base.failed)x<<double(base.failed-q.failed)/base.failed;else x<<"null";
        x<<",\"C_thresholds\":"<<cg(q)<<'}';put(x.str());
    }
    bool A=checks==transitions&&transitions<=TOTAL_BUDGET&&episodes==208&&train_rows==tn&&
        size_t(train_rows)==bank[0].training.size()+bank[1].training.size();
    need(A,"engineering ledger/episode totals");
    const auto& t=pooled[2];bool B=coverage&&t[4].unknown==0&&changed[0]>0&&changed[1]>0&&
        t[4].mf()-t[6].mf()+1e-12>=.15&&t[4].mf()-t[5].mf()+1e-12>=.10;
    // Clear superiority to the simpler rule requires *strictly* better outcome prediction and
    // more successful cases, without more failures or more steps. Absence of superiority != equivalence.
    auto beats_b2=[&](int ar){const auto& f=perf[ar];return t[ar].mf()>t[2].mf()+1e-12&&f.win>ref.win&&f.failed<=ref.failed&&f.steps<=ref.steps;};
    std::ostringstream x;x<<std::setprecision(17)<<"{\"ev\":\"total\",\"world_episodes\":"<<episodes<<",\"actual_actions\":"<<transitions<<",\"conserved_receipts\":"<<checks
      <<",\"t1_actual_ops\":"<<train_rows<<",\"shuffled_changed_per_owner\":"<<numbers(changed)<<",\"private_peak_B\":"<<peak_private
      <<",\"learner_peak_B\":"<<peak_learned<<",\"raw_bytes_before_total\":"<<raw_bytes<<",\"coverage\":"<<coverage
      <<",\"macro_gain_vs_initial\":"<<t[4].mf()-t[6].mf()<<",\"macro_gain_vs_shuffle\":"<<t[4].mf()-t[5].mf()
      <<",\"A_runtime\":"<<A<<",\"B\":"<<B<<",\"C_B4\":"<<cg(perf[4])<<",\"B3_beats_B2\":"<<beats_b2(3)<<",\"B4_beats_B2\":"<<beats_b2(4)<<'}';put(x.str());
}
int run(int argc,char** argv){
    need(argc==3,"usage: gnle02 NEW_SEEDS.txt OLD_GNLE01_SEEDS.txt");const auto cases=input(argv[1],argv[2]); // NO apply before all qualify
    Bank bank[2];std::array<U,8> frozen[2];std::array<int,2> changes{};bool locked=false;
    put("{\"ev\":\"preflight\",\"new_seeds\":64,\"old_seeds_excluded\":24,\"qualified_probe_layouts\":64,\"qualified_held_functional_layouts\":24,\"cap_actual_actions\":32768,\"held_arms\":6}");
    for(int m=0;m<2;++m)for(int i=1;i<=8;++i){const size_t n=bank[m].arm(i).private_bytes();mem(n,n);}
    snapshot("initial",bank);
    for(const auto& k:cases){
        if(k.stage==2&&!locked){
            snapshot("after_training_before_shuffle",bank);
            for(int m=0;m<2;++m){
                const auto real=bank[m].fps();changes[m]=shuffled(bank[m],m);frozen[m]=bank[m].fps();
                for(int j=0;j<8;++j)if(j!=4)need(real[j]==frozen[m][j],"shuffle mutated factual/initial model");
            }locked=true;snapshot("frozen",bank);
        }
        auto pre=bank[k.map].fps();
        diagnostic(k,bank[k.map]);if(k.stage==2){for(int a=0;a<6;++a)functional(k,bank[k.map],a);}
        if(k.stage==0)need(pre==bank[k.map].fps(),"T0 update");
        if(locked)for(int m=0;m<2;++m)need(frozen[m]==bank[m].fps(),"T2/T3 model mutation");
    }
    need(locked,"missing hold");snapshot("retention_end",bank);finish(bank,changes);return 0;
}
} // namespace
int main(int argc,char**argv){try{return run(argc,argv);}catch(const std::exception&e){std::cerr<<"GNLE02_STOP: "<<e.what()
    <<" episodes="<<episodes<<" actions="<<transitions<<" raw_bytes="<<raw_bytes<<'\n';return 2;}}
