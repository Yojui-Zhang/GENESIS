#include "state.hpp"
#include <stdexcept>
#include <utility>

namespace preview03 {
namespace {
using A=gnle::Action;
const Bytes magic={'G','E','P','V','0','3','\n'};
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
bool token(int x){return x==1||x==2;}
bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
void check_limit(int n){need(n>0&&n<=128,"action limit must be 1..128");}
}
Session::Session(Carry c,Memory m,int f,int t,const std::array<std::uint64_t,3>& s):
    body_(std::move(c)),memory_(std::move(m)),first_(f),third_(t),selectors_(s){}
Session Session::birth(const Birth& b){
    need(b.owner&&b.world&&token(b.reference)&&(b.swap==0||b.swap==1)&&b.law>=0&&b.law<4&&token(b.first)&&token(b.third),"invalid birth parameters");
    auto c=Carry::birth(b.seed,b.reference,b.swap!=0,gnle3::law(b.law),b.owner,b.world);
    auto m=Memory::birth(b.owner,b.world);
    return Session(std::move(c),std::move(m),b.first,b.third,b.selectors);
}
bool Session::ready()const{
    const auto s=body_.scene();
    return s.object_seen[0]&&s.object_seen[1]; // no unobserved truth; station not required by this activity
}
bool Session::stable()const{
    if(body_.pending()||body_.view().holding||memory_.pending_move()||carrying_to_)return false;
    if(!memory_.granted())return ready();
    const auto n=memory_.event_count();
    return body_.step()==(n?memory_.event(n-1).drop_step+1:memory_.grant_step());
}
const char* Session::phase()const{
    if(memory_.finished())return "COMPLETE";
    if(!memory_.granted())return ready()?"AWAIT_ASSIGN":"EXPLORING";
    return memory_.event_count()<3?"TEMPORARY":"RESTORE";
}
int Session::next_temporary_id()const{
    int n=memory_.event_count();need(n>=0&&n<3,"no temporary placement due");
    return n==0?first_:n==1?3-first_:third_;
}
std::optional<int> Session::next_restore_id(const gnle12::RecoveryView& v,const char*& reason)const{
    if(!v.pending||!v.certifies_original||!v.destination[0]||!v.destination[1]){
        reason="UNKNOWN";return {};
    }
    if(same(*v.destination[0],*v.destination[1])){reason="UNKNOWN";return {};}
    int id=0;bool all=true;
    for(int i=0;i<2;++i){
        auto occupant=body_.item_at(*v.destination[i]);
        if(!occupant){reason="UNKNOWN";return {};}
        if(*occupant==i+1)continue;
        all=false;
        if(!id&&!*occupant)id=i+1;
    }
    if(all){reason="ENDPOINTS_OBSERVED";return 0;}
    if(!id){reason="BLOCKED";return {};}
    reason="FIRST_WITNESSED_ORIGIN";return id;
}
std::string Session::why()const{
    if(memory_.finished())return "Both objects were confirmed at their own first observed pickup positions; no more work is due.";
    if(body_.done()||!body_.view().remaining)return "No native steps remain; unfinished work is not a success.";
    if(!memory_.granted())return ready()?"Both objects have been observed; waiting for the user to assign work.":"Only local exploration is permitted; the two objects have not both been observed.";
    if(body_.view().holding){
        if(!carrying_to_)return "An object is in hand but there is no known reachable ordinary placement.";
        return memory_.event_count()<3?"Holding an object; moving to the neutral ordinary site chosen after pickup.":"Holding an object; returning it to its own first witnessed pickup position.";
    }
    if(memory_.event_count()<3)return "The assigned temporary placement is still outstanding for object "+std::to_string(next_temporary_id())+".";
    auto v=memory_.project(2);const char* reason=nullptr;const auto id=next_restore_id(v,reason);
    if(!id)return std::string("Cannot certify the next return from my observed map: ")+reason+".";
    if(!*id)return "I observe both objects already at the two remembered first pickup positions.";
    return "Object "+std::to_string(*id)+" is not at its first witnessed pickup position; that known destination is free.";
}
gnle11::Paid Session::pay(gnle::Action a){
    const auto pre=body_.view();const auto prebody=body_.scene().body;
    auto p=gnle12::paid_action(body_,a,{});
    memory_.paid(pre,prebody,p,body_);return p;
}
Result Session::explore(int limit){
    check_limit(limit);need(!memory_.granted()&&!memory_.pending_move(),"explore is available only before assignment");
    const int s=body_.step(),c=body_.cost();
    auto stop=[&](const char* label){return Result{label,body_.step()-s,body_.cost()-c,0};};
    while(!ready()&&!body_.done()&&body_.view().remaining&&body_.step()-s<limit){
        const auto a=body_.scout();if(!a)return stop("UNKNOWN");
        need(*a==A::Forward||*a==A::Left||*a==A::Right,"exploration attempted a nonnavigation action");
        pay(*a);
    }
    if(ready()&&!body_.done())return stop("READY_TO_ASSIGN");
    return stop(body_.done()?"INCOMPLETE":"LIMIT");
}
Result Session::assign(){
    need(!memory_.granted()&&ready()&&!body_.done()&&body_.view().remaining>0,"assignment requires two seen objects and no existing grant");
    memory_.grant(body_);
    return {"ASSIGNED",0,0,0};
}
Result Session::run(int limit){
    check_limit(limit);need(memory_.granted(),"user assignment required");
    if(memory_.finished())return {"ALREADY_COMPLETE",0,0,0};
    const int s=body_.step(),c=body_.cost(),n=memory_.event_count();
    auto stop=[&](const char* label){return Result{label,body_.step()-s,body_.cost()-c,memory_.event_count()-n};};
    // Stop after at most one *real* changed placement; limit is maximum paid actions, not simulated ticks.
    while(body_.step()-s<limit){
        if(body_.done()||!body_.view().remaining)return stop("INCOMPLETE");
        const bool temp=memory_.event_count()<3;
        if(!body_.view().holding){
            need(!carrying_to_&&!memory_.pending_move(),"unexpected unfinished transfer");
            int id=0;std::optional<Point> origin;
            if(temp)id=next_temporary_id();
            else{
                const auto v=memory_.project(2);const char* reason=nullptr;const auto j=next_restore_id(v,reason);
                if(!j)return stop(reason);
                if(!*j){need(memory_.finish_if_observed(body_,v),"unconfirmed completion");return stop("COMPLETE");}
                id=*j;origin=v.destination[id-1];
            }
            if(!body_.scene().object_seen[id-1])return stop("UNKNOWN");
            auto a=body_.pursue(id);if(!a)return stop("BLOCKED");
            auto r=pay(*a);
            if(*a==A::Pick){
                if(!r.picked)return stop("INCOMPLETE");
                need(r.picked_id==id&&body_.view().holding==id,"mismatched actual pickup");
                // Choose once against the own ordinary-site pool just after the genuine Pick.
                carrying_to_=temp?body_.choose_drop(selectors_[n]):origin;
                if(!carrying_to_)return stop(body_.done()?"INCOMPLETE":"BLOCKED");
            }
        }else{
            need(memory_.pending_move(),"hand lacks its own receipt");
            if(!carrying_to_)return stop("BLOCKED");
            const auto occ=body_.item_at(*carrying_to_);if(!occ)return stop("UNKNOWN");if(*occ)return stop("BLOCKED");
            auto a=body_.place(*carrying_to_);if(!a)return stop("BLOCKED");
            const int held=body_.view().holding;auto r=pay(*a);
            if(*a==A::Drop){
                if(!r.dropped)return stop("INCOMPLETE");
                need(r.dropped_id==held&&!body_.view().holding&&!memory_.pending_move()&&memory_.event_count()==n+1,"mismatched actual placement");
                carrying_to_.reset();
                if(!temp){
                    const auto v=memory_.project(2);
                    if(memory_.finish_if_observed(body_,v))return stop("COMPLETE");
                    return stop(body_.done()?"INCOMPLETE":"RESTORED_ONE");
                }
                if(body_.done())return stop("INCOMPLETE");
                return stop(memory_.event_count()==3?"READY_TO_RESTORE":"PLACED");
            }
        }
    }
    return stop(body_.done()?"INCOMPLETE":"LIMIT");
}
void Session::validate_settled()const{
    need(token(first_)&&token(third_)&&stable(),"unsettled or invalid preview checkpoint");
    const int n=memory_.event_count();need(n>=0&&n<=5&&(!n||memory_.granted()),"invalid preview event stage");
    std::array<std::optional<Point>,2> first{};std::array<bool,2> returned{};
    const std::array<int,3> ids{first_,3-first_,third_};
    for(int k=0;k<n;++k){
        const auto& e=memory_.event(k);const int j=e.id-1;
        need(j>=0&&j<2&&e.seq==k+1&&e.result,"invalid preview movement");
        if(k<3){
            need(e.id==ids[k],"assignment order disagrees with witnessed moves");
            if(!first[j])first[j]=e.from;
        }else{
            need(first[j]&&!returned[j]&&same(*first[j],e.to),"restoration event is not a first-origin return");
            returned[j]=true;
        }
    }
    if(memory_.granted())need(ready(),"assigned checkpoint lacks personally observed objects");
    if(memory_.finished())need(n>=3&&first[0]&&first[1]&&body_.item_at(*first[0])==1&&body_.item_at(*first[1])==2,"false completed activity");
}
Bytes Session::save()const{
    validate_settled();const auto joint=gnle12::pack_joint(body_,memory_);
    gnle7::Writer w;w.blob(magic);w.u32(1);w.u64(body_.owner());w.u64(body_.world());w.u8(first_);w.u8(third_);
    for(const auto x:selectors_)w.u64(x);
    w.u32(static_cast<std::uint32_t>(joint.size()));w.blob(joint);const auto tag=gnle7::checksum(w.bytes);w.u64(tag);
    need(w.bytes.size()<=Memory::JointLimit,"preview save too large");return std::move(w.bytes);
}
Session Session::open(const Bytes& b,std::uint64_t owner,std::uint64_t world){
    need(owner&&world&&b.size()<=Memory::JointLimit&&b.size()>=65,"invalid preview file size or identity");
    gnle7::Reader r(b);need(r.blob(magic.size())==magic&&r.u32()==1&&r.u64()==owner&&r.u64()==world,"preview schema/identity mismatch");
    const int f=r.u8(),t=r.u8();need(token(f)&&token(t),"invalid stored work order");
    std::array<std::uint64_t,3> sels{};for(auto& x:sels)x=r.u64();
    const auto z=r.u32();need(z<=Memory::JointLimit,"invalid nested size");auto joint=r.blob(z);const auto i=r.pos;const auto tag=r.u64();r.end();
    need(gnle7::checksum(Bytes(b.begin(),b.begin()+i))==tag,"damaged preview envelope");
    auto cm=gnle12::open_joint(joint,owner,world);
    Session state(std::move(cm.first),std::move(cm.second),f,t,sels);state.validate_settled();return state;
}
} // namespace preview03
