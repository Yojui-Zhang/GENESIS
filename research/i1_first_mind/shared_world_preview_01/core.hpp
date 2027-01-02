#pragma once
// GENESIS Shared World Preview v0.1: isolated B3-only administrative shell.
// Existing native world, private Mind, scheduler and contact codecs are pinned.
#include "../growth_31/b/private_mind.hpp"
#include "../growth_30/b/schedule.hpp"
#include "../growth_30/b/contact.hpp"
#include "../guided_preview_01/valid_label.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

namespace gmshared {
using U=std::uint64_t;
using Bytes=gnle26::Bytes;
using gnle26::Point;using gnle26::Obs;using gnle26::Request;using gnle26::Receipt;using gnle26::Action;
using gnle26::SharedWorld;using gnle28::Schedule;using gnle28::ContactAuthority;using gnle28::ContactCut;
using gnle28::MessageReceipt;using gnle28::MessageCode;using gnle28::MessageKind;using gnle28::ContactPhase;
using Mind=gnle29::Mind;
inline constexpr std::size_t SaveCap=64u*1024u,MetadataCap=512u;
inline void need(bool ok,const char*s){if(!ok)throw std::invalid_argument(s);}
inline U pin(const Bytes& b){U h=14695981039346656037ULL;for(auto x:b){h^=x;h*=1099511628211ULL;}return h;}
inline U number(const Bytes&b,std::size_t k,unsigned n){need(n<=8&&k<=b.size()&&n<=b.size()-k,"TRUNCATED_IMAGE");U x=0;for(unsigned i=0;i<n;++i)x|=U(b[k+i])<<(8*i);return x;}
inline void put(Bytes&b,U x,unsigned n){for(unsigned i=0;i<n;++i)b.push_back(std::uint8_t(x>>(8*i)));}
inline void blob(Bytes& b,const Bytes& x){put(b,x.size(),8);b.insert(b.end(),x.begin(),x.end());}
inline U read(const Bytes& b,std::size_t&k,unsigned n){U x=number(b,k,n);k+=n;return x;}
inline Bytes take(const Bytes&b,std::size_t&k,std::size_t n){need(n<=SaveCap&&k<=b.size()&&n<=b.size()-k,"TRUNCATED_NESTED_IMAGE");Bytes a(b.begin()+k,b.begin()+k+n);k+=n;return a;}
inline Bytes take_blob(const Bytes&b,std::size_t&k){return take(b,k,read(b,k,8));}
inline void checksum(const Bytes&b){need(b.size()>=8&&b.size()<=SaveCap&&number(b,b.size()-8,8)==pin(Bytes(b.begin(),b.end()-8)),"BAD_CHECKSUM");}
struct Identity {
    std::string name;
    U world=0;
    std::array<U,2> owners{},objects{};
    int base=0,rotation=0,start=0;
};
inline bool operator==(const Identity&a,const Identity&b){return a.name==b.name&&a.world==b.world&&a.owners==b.owners&&a.objects==b.objects&&a.base==b.base&&a.rotation==b.rotation&&a.start==b.start;}
inline bool operator!=(const Identity&a,const Identity&b){return !(a==b);}
inline Bytes identity_bytes(const Identity&i){
    need(guided01::label_ok(i.name)&&i.base>=0&&i.base<2&&i.rotation>=0&&i.rotation<4&&i.start>=0&&i.start<2,"BAD_IDENTITY");
    std::array<U,5> ids{{i.world,i.owners[0],i.owners[1],i.objects[0],i.objects[1]}};
    for(unsigned j=0;j<ids.size();++j){need(ids[j]!=0,"BAD_IDENTITY");for(unsigned k=0;k<j;++k)need(ids[j]!=ids[k],"DUPLICATE_IDENTITY");}
    Bytes b{'G','M','S','I','D','1',1};for(U x:ids)put(b,x,8);
    for(int x:{i.base,i.rotation,i.start,3,int(i.name.size())})put(b,unsigned(x),1);
    b.insert(b.end(),i.name.begin(),i.name.end());return b;
}
inline Identity identity_decode(const Bytes&b){
    need(b.size()>=53&&b.size()<=100&&std::string(b.begin(),b.begin()+6)=="GMSID1"&&b[6]==1,"BAD_IDENTITY_WIRE");
    std::size_t k=7;Identity i;i.world=read(b,k,8);for(auto&x:i.owners)x=read(b,k,8);for(auto&x:i.objects)x=read(b,k,8);
    i.base=int(read(b,k,1));i.rotation=int(read(b,k,1));i.start=int(read(b,k,1));need(read(b,k,1)==3,"NOT_B3");
    const auto n=read(b,k,1);need(n>0&&n<=48&&k+n==b.size(),"BAD_IDENTITY_NAME_SIZE");i.name.assign(b.begin()+k,b.end());
    need(identity_bytes(i)==b,"NONCANONICAL_IDENTITY");return i;
}
struct Geometry {gnle26::Layout layout;std::array<Point,2> dests;};
inline Point rotate(Point p,int r){while(r--)p={10-p.y,p.x};return p;}
inline Geometry geometry(const Identity&i){
    (void)identity_bytes(i);Geometry g{};auto& l=g.layout;l.n=11;l.object_ids=i.objects;
    std::array<Point,2> start=i.base==1?std::array<Point,2>{{{4,4},{6,6}}}:std::array<Point,2>{{{4,5},{6,5}}};
    std::array<Point,2> dest=i.base==1?std::array<Point,2>{{{2,3},{8,7}}}:std::array<Point,2>{{{2,5},{8,5}}};
    std::array<Point,2> token{{{5,4},{5,6}}};
    for(int a=0;a<2;++a){l.start[a]=rotate(start[a],i.rotation);g.dests[a]=rotate(dest[a],i.rotation);token[a]=rotate(token[a],i.rotation);}
    l.heading={(1+i.rotation)%4,(3+i.rotation)%4};
    for(int y=0;y<11;++y)for(int x=0;x<11;++x){bool wall=x==0||x==10||y==0||y==10||(i.base==1&&x==2&&y==8);auto p=rotate({x,y},i.rotation);l.cells[p.y*11+p.x]={int(wall),0,0,wall?-1:0,0};}
    for(int a=0;a<2;++a)l.cells[token[a].y*11+token[a].x].object=i.objects[a];return g;
}
inline Point own_point(const Obs&o,int n){constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};int h=o.dir,f=n/5-2,r=n%5-2;return {o.local.x+f*dx[h]+r*dx[(h+1)%4],o.local.y+f*dy[h]+r*dy[(h+1)%4]};}
inline bool has_token(const Obs&o,U t){for(const auto&c:o.cells)if(c.wall==0&&c.object==t)return true;return false;}
inline std::optional<gnle26::Cell> own_cell(const Obs&o,Point p){for(int n=0;n<25;++n)if(o.cells[n].wall>=0&&own_point(o,n)==p)return o.cells[n];return {};}

enum class Phase:std::uint8_t {Blank,First,Second,Finished};
inline const char* phase_name(Phase p){switch(p){case Phase::Blank:return "BLANK";case Phase::First:return "FIRST";case Phase::Second:return "SECOND";case Phase::Finished:return "FINISHED";}return "INVALID";}
struct Event {
    std::string kind,reason;
    int actor=-1;
    unsigned opportunity=0;
    U message_id=0;
    bool accepted=false,changed=false;
    std::optional<Request> request;
    std::optional<Receipt> receipt;
    std::optional<MessageReceipt> message;
    std::optional<gnle29::Decision> decision;
    std::optional<Obs> observation;
};
using Sink=std::function<void(const Event&)>;
struct Outer {Identity id;Phase phase=Phase::Blank;bool paused=true;Bytes inner;};
inline Outer outer_decode(const Bytes& b){
    checksum(b);need(b.size()>=20&&std::string(b.begin(),b.begin()+9)=="GMSHARED1"&&b[9]==1,"BAD_OUTER_VERSION");
    std::size_t k=10;const auto n=read(b,k,2);need(n<=100,"BAD_ANCHOR_LENGTH");Outer o;o.id=identity_decode(take(b,k,n));
    const auto p=read(b,k,1),pa=read(b,k,1);need(p<=unsigned(Phase::Finished)&&pa<=1,"BAD_OUTER_PHASE");o.phase=Phase(p);o.paused=bool(pa);
    const auto z=read(b,k,4);o.inner=take(b,k,z);need(k+8==b.size()&&b.size()-o.inner.size()<=MetadataCap,"BAD_OUTER_LENGTH");return o;
}
class Core {
    Identity id_;Phase phase_=Phase::Blank;bool paused_=true;
    std::unique_ptr<SharedWorld> w_;std::array<Mind,2> minds_;
    std::unique_ptr<Schedule> schedule_;std::unique_ptr<ContactAuthority> contact_;
    std::array<U,2> next_{{1,1}},next_msg_{{1,1}};
    std::array<bool,2> demand_{{false,false}};
    bool ready_=false,changed_=false,received_=false,ask_taken_=false;
    bool busy_=false,faulted_=false;
    Core(Identity i,std::unique_ptr<SharedWorld> w,std::array<Mind,2> m,
         std::unique_ptr<Schedule> s,std::unique_ptr<ContactAuthority> c):id_(std::move(i)),w_(std::move(w)),minds_(std::move(m)),schedule_(std::move(s)),contact_(std::move(c)){}
    static unsigned stage(Phase p){return 1u+unsigned(p);}
    static int role(const Identity&i,U owner){return owner==i.owners[0]?0:owner==i.owners[1]?1:-1;}
    static U token(const Identity&i,unsigned n){need(n<=2,"BAD_SHARED_TOKEN");return n?i.objects[n-1]:0;}
    static unsigned token_slot(const Identity&i,U t){if(!t)return 0;if(t==i.objects[0])return 1;if(t==i.objects[1])return 2;throw std::invalid_argument("FOREIGN_TOKEN");}
    Bytes inner()const{
        // Exact existing GN29BJT1 envelope/field order. Research comparison
        // flags fixed false; stage bound by the outer preview phase.
        Bytes b{'G','N','2','9','B','J','T','1'};
        for(U n:{U(id_.base+1),id_.world,id_.owners[0],id_.owners[1],id_.objects[0],id_.objects[1],U(id_.start),U(stage(phase_)),next_[0],next_[1],next_msg_[0],next_msg_[1],U(demand_[0]),U(demand_[1]),U(0),U(0),U(0),U(0),U(ready_),U(changed_),U(received_),U(ask_taken_),U(0),U(0),U(0)})put(b,n,8);
        blob(b,w_->save());blob(b,minds_[0].save());blob(b,minds_[1].save());blob(b,schedule_->save());blob(b,contact_->save());put(b,pin(b),8);need(b.size()<=SaveCap,"JOINT_CAP");return b;
    }
    Bytes envelope()const{
        Bytes b{'G','M','S','H','A','R','E','D','1',1};auto id=identity_bytes(id_);put(b,id.size(),2);b.insert(b.end(),id.begin(),id.end());
        put(b,unsigned(phase_),1);put(b,paused_,1);auto j=inner();put(b,j.size(),4);b.insert(b.end(),j.begin(),j.end());put(b,pin(b),8);
        need(b.size()<=SaveCap&&b.size()-j.size()<=MetadataCap,"OUTER_CAP");return b;
    }
    void budget()const{
        auto w=w_->audit();auto s=schedule_->audit();need(w_->invariant()&&w.paid<=128&&w.stock==64&&w.stock+w.dissipated+w.bodies[0].reserve+w.bodies[1].reserve==192&&s.opportunities<=Schedule::OpportunityCap&&w_->shared_bytes()+schedule_->bytes()+contact_->bytes()<=SaveCap,"SHARED_BUDGET");
        for(int a=0;a<2;++a)need(w.bodies[a].step<=128&&minds_[a].active_count()<=32&&minds_[a].observation_count()<=161&&minds_[a].memory_bytes()<=SaveCap&&minds_[a].communication_bytes()<=256&&minds_[a].search_units()<=12&&minds_[a].job_count()<=2,"PRIVATE_BUDGET");
    }
    // Read-only cross-check canonical stored actual paid/resource receipt
    // rows. No reconstructed live world, action submission or hidden feed.
    void check_lineage(const Bytes& sw,const std::array<Bytes,2>& pv)const{
        need(sw.size()>=688&&number(sw,676,4)==w_->ledger_count()&&sw.size()==688+103*w_->ledger_count(),"BAD_NATIVE_LEDGER");
        const auto g=geometry(id_);
        need(sw[45]==11,"FOREIGN_LAYOUT");
        for(int j=0;j<121;++j){const auto& c=g.layout.cells[j];const auto k=46+4*j;
            need(sw[k]==c.wall&&sw[k+1]==c.station&&sw[k+2]==c.terrain+1&&sw[k+3]==token_slot(id_,c.object),"FOREIGN_LAYOUT");}
        std::array<unsigned,2> at{{0,0}},used{{0,0}},count{};
        std::array<std::array<U,2>,2> labels{};
        for(int a=0;a<2;++a){const auto& p=pv[a];need(p.size()>=278&&p[21]==2,"PRIVATE_BIRTH_LABELS");labels[a]={number(p,22,8),number(p,30,8)};
            need(labels[a][0]!=labels[a][1]&&token_slot(id_,labels[a][0])&&token_slot(id_,labels[a][1]),"FOREIGN_PRIVATE_LABEL");
            count[a]=unsigned(number(p,39,4));need(count[a]==minds_[a].observation_count()&&p.size()==278+148*count[a],"PRIVATE_WIRE_COUNT");}
        auto lab=[&](int a,unsigned n)->U{need(n<=2,"BAD_PRIVATE_TOKEN");return n?labels[a][n-1]:0;};
        for(unsigned n=0;n<w_->ledger_count();++n){const unsigned k=680+103*n;int a=role(id_,number(sw,k,8));need(a>=0&&number(sw,k+8,8)==id_.world&&number(sw,k+16,8)==++used[a],"NONCONSECUTIVE_NATIVE_REQUEST");
            const auto code=sw[k+40],flags=sw[k+41];if(!(flags&1)&&code!=unsigned(gnle26::Code::Resource))continue;
            const auto& p=pv[a];while(at[a]<count[a]&&(p[196+148*at[a]]==0||p[196+148*at[a]]==1))++at[a];
            need(at[a]<count[a],"MISSING_OWN_NATIVE_RECEIPT");const unsigned q=196+148*at[a]++;
            need(p[q]==((flags&1)?2:3)&&number(p,q+1,8)==number(sw,k+16,8)&&p[q+9]==number(sw,k+36,4)&&p[q+10]==code&&p[q+11]==sw[k+42]&&p[q+12]==(flags>>1)&&lab(a,p[q+13])==token(id_,sw[k+43])&&lab(a,p[q+14])==token(id_,sw[k+44]),"PRIVATE_RECEIPT_LINEAGE");
            const auto o=k+45;
            need(int(p[q+15])-12==int(sw[o+6])-16&&int(p[q+16])-12==int(sw[o+7])-16&&p[q+17]==sw[o]&&p[q+18]==sw[o+1]&&lab(a,p[q+19])==token(id_,sw[o+2])&&p[q+20]==sw[o+3]&&p[q+21]==sw[o+4]&&p[q+22]==sw[o+5],"PRIVATE_NATIVE_BODY_ROW");
            for(unsigned j=0;j<25;++j){unsigned bits=unsigned(number(sw,o+8+2*j,2)),z=q+23+5*j;
                need(p[z]==(bits&3)&&p[z+1]==((bits>>2)&3)&&lab(a,p[z+2])==token(id_,(bits>>4)&3)&&p[z+3]==((bits>>6)&3)&&p[z+4]==((bits>>8)&1),"PRIVATE_NATIVE_VIEW_ROW");}
        }
        for(int a=0;a<2;++a){const auto& p=pv[a];while(at[a]<count[a]&&(p[196+148*at[a]]==0||p[196+148*at[a]]==1))++at[a];need(at[a]==count[a]&&next_[a]==U(used[a])+1,"EXTRA_OWN_NATIVE_RECEIPT_OR_REQUEST_COUNTER");}
    }
    void validate()const{
        budget();need(!faulted_&&!busy_,"UNSETTLED_PREVIEW");(void)identity_bytes(id_);
        const auto w=w_->audit();const auto s=schedule_->audit();const auto c=contact_->audit();const auto g=geometry(id_);
        need(w.world==id_.world&&w.object_ids==id_.objects&&s.world==id_.world&&s.owners==id_.owners&&s.start==id_.start&&c.world==id_.world&&c.owners==id_.owners,"FOREIGN_JOINT_IDENTITY");
        need(!ask_taken_&&(!changed_||ready_)&&ready_==received_,"UNSETTLED_MANAGER");
        need(!ready_||phase_==Phase::Second,"READY_OUTSIDE_SECOND");
        unsigned attempts=0,total_paid=0;
        for(int a=0;a<2;++a){
            const auto& b=w.bodies[a];const auto& m=minds_[a];const auto& o=m.current();const auto& z=s.actors[a];const auto& mc=m.communication();const auto& own=c.records[a];const auto& in=c.records[1-a];
            need(b.owner==id_.owners[a]&&b.start==g.layout.start[a]&&b.initial_dir==g.layout.heading[a]&&o.owner==b.owner&&o.world==id_.world&&o.local==Point{b.pos.x-b.start.x,b.pos.y-b.start.y}&&o.dir==b.dir&&o.initial_dir==b.initial_dir&&o.hand==b.hand&&o.step==b.step&&o.reserve==b.reserve&&o.stopped==b.stopped&&o.refused==b.refused,"OWN_BODY_CROSS_BIND");
            need(z.paid==unsigned(b.step)&&z.fees==unsigned(64-b.reserve)&&z.resources==unsigned(b.refused)&&z.demands+unsigned(demand_[a])==m.job_count()&&next_[a]==U(z.attempts)+1,"CROSS_COMPONENT_COUNTER");
            attempts+=z.attempts;total_paid+=z.paid;
            if(demand_[a])need(m.job_count()&&m.job(m.job_count()).start_ref==m.current_ref(),"PENDING_DEMAND_NOT_AT_GRANT_CUT");
            if(phase_==Phase::Blank)need(!m.job_count()&&!z.opportunities&&!c.issued&&!demand_[a],"NONBLANK_BIRTH");
            else{
                const auto& j=m.job(1);const Point dest{g.dests[a].x-b.start.x,g.dests[a].y-b.start.y};
                need(m.job_count()>=1&&j.kind==gnle29::Kind::RELOCATE&&j.object==id_.objects[a]&&j.destination==dest,"FOREIGN_FIRST_GRANT");
                if(phase_==Phase::First)need(m.job_count()==1&&!c.issued,"EARLY_SECOND_OR_MESSAGE");
                else{need(j.result!=gnle29::JobResult::ACTIVE&&j.result!=gnle29::JobResult::NONE,"SECOND_BEFORE_FIRST_END");if(m.job_count()==2)need(m.job(2).kind==gnle29::Kind::FIND&&m.job(2).object==id_.objects[1-a],"FOREIGN_SECOND_GRANT");}
            }
            need(mc.ask_accepted==(own.phase!=ContactPhase::None)&&(!mc.ask_accepted||(mc.ask_contact==own.contact&&mc.ask_token==own.token&&own.token==id_.objects[1-a]&&m.job_count()==2)),"ASK_LEDGER_CROSS_BIND");
            need(!mc.response_received||(own.phase==ContactPhase::Complete&&own.response_taken&&own.reply.kind==mc.received_kind&&own.reply.dx==mc.received_delta.x&&own.reply.dy==mc.received_delta.y),"RESPONSE_CROSS_BIND");
            if(own.phase==ContactPhase::Complete)need(mc.response_received,"MISSING_RECEIVED_RESPONSE");
            if(own.phase==ContactPhase::ExpiredNotified)need(m.clue().state==gnle29::ClueState::EXPIRED,"MISSING_EXPIRY_NOTICE");
            if(mc.inbound)need(in.ask_taken&&mc.inbound_contact==in.contact&&mc.inbound_token==in.token,"INBOUND_CROSS_BIND");
            if(mc.report_sent)need(mc.inbound&&in.reply_id&&in.reply.kind==mc.sent_kind&&in.reply.dx==mc.sent_delta.x&&in.reply.dy==mc.sent_delta.y&&!mc.report_ablated,"REPORT_CROSS_BIND");
            if(in.reply_id)need(mc.report_sent,"MISSING_AUTHENTIC_REPORT");
            if(mc.inbound_expired)need(in.phase==ContactPhase::Expired||in.phase==ContactPhase::ExpiredNotified,"MISSING_INBOUND_EXPIRY");
            need(z.signals==unsigned(mc.ask_accepted)+unsigned(mc.report_sent),"SIGNAL_COUNTER_CROSS_BIND");
            const unsigned received=unsigned(in.ask_taken)+unsigned(own.phase==ContactPhase::Complete||own.phase==ContactPhase::ExpiredNotified);
            need(z.received+unsigned(ready_&&s.next==a)==received,"RECEIVED_COUNTER_CROSS_BIND");
            const U message_base=1+unsigned(mc.attempted)+unsigned(mc.report_sent);
            need(next_msg_[a]>=message_base&&next_msg_[a]<=message_base+unsigned(mc.inbound_expired)&&next_msg_[a]<=3&&next_msg_[a]>own.ask_id&&next_msg_[a]>in.reply_id&&(!own.ask_id||!in.reply_id||own.ask_id!=in.reply_id),"MESSAGE_REQUEST_COUNTER");
            if(own.phase==ContactPhase::Complete)need(s.opportunities>=own.ask_opportunity+2+unsigned(!(ready_&&s.next==a)),"FUTURE_RESPONSE_CUT");
            if(own.phase==ContactPhase::ExpiredNotified)need(s.opportunities>=own.ask_opportunity+3,"FUTURE_EXPIRY_CUT");
            if(own.phase==ContactPhase::Asked)need(c.active==a&&s.opportunities==own.ask_opportunity+1&&s.next==1-a&&!ready_,"PENDING_ASK_PHASE");
            if(own.phase==ContactPhase::Replied)need(c.active==a&&s.opportunities==own.ask_opportunity+2&&s.next==a&&!ready_,"PENDING_REPLY_PHASE");
            need(own.phase!=ContactPhase::Taken,"UNSETTLED_TAKEN_ASK");
            if(own.phase==ContactPhase::Expired)need(s.opportunities==own.ask_opportunity+2&&s.next==a&&!ready_,"PENDING_EXPIRY_PHASE");
        }
        need(attempts==w_->ledger_count()&&total_paid==unsigned(w.paid),"NATIVE_SCHEDULE_TOTALS");
        if(phase_==Phase::Second||phase_==Phase::Finished)need(minds_[0].job_count()==2||minds_[1].job_count()==2,"MISSING_SECOND_GRANT");
        if(phase_==Phase::Finished)need(s.quiescent||s.cap_reached||w.paid>=128,"FALSE_TERMINAL");
        if(ready_){int a=s.next;const auto& m=minds_[a];const auto& r=c.records[a];auto actual=w_->port(id_.owners[a]).observe();
            need(paused_&&m.clue().state==gnle29::ClueState::UNVERIFIED_CLUE&&m.communication().receive_ref==m.current_ref()&&r.phase==ContactPhase::Complete&&r.ask_opportunity+2==s.opportunities&&gnle26::observation_bytes(m.current())==gnle26::observation_bytes(actual),"INVALID_UNVERIFIED_PAUSE");}
        check_lineage(w_->save(),{minds_[0].save(),minds_[1].save()});
    }
    ContactCut cut(){return {schedule_->audit().opportunities,{minds_[0].current(),minds_[1].current()},*w_,*schedule_,true};}
    Event event(const char* kind,int a,const char* reason="")const{Event e;e.kind=kind;e.reason=reason;e.actor=a;e.opportunity=schedule_->audit().opportunities;return e;}
    static void emit(const Sink& sink,const Event&e){if(sink)sink(e);}
    bool bound()const{return schedule_->cap_reached()||w_->audit().paid>=128;}
    void clear(int a){ready_=changed_=received_=ask_taken_=false;demand_[a]=false;}
    void after_op(){budget();if(bound()||schedule_->quiescent()){paused_=true;if(phase_==Phase::Second)phase_=Phase::Finished;}}
    void signal(int a,const char* reason,const Sink& sink){auto e=event("SIGNAL",a,reason);auto port=w_->port(id_.owners[a]);auto before=w_->save();schedule_->complete_signal(a,port,changed_,demand_[a],received_);clear(a);need(before==w_->save(),"SIGNAL_PHYSICS");e.accepted=true;after_op();emit(sink,e);}
    void settle(int a,const std::optional<Request>& request,const char* reason,const Sink& sink){auto e=event("SETTLE",a,reason);e.request=request;auto port=w_->port(id_.owners[a]);const auto peer=minds_[1-a].save();auto r=schedule_->complete(a,port,request,changed_,demand_[a],received_);e.receipt=r;if(r){e.accepted=r->accepted;if(gnle28::actor_receipt_allowed(*r))e.changed=minds_[a].receipt(*r);}e.observation=port.observe();clear(a);need(peer==minds_[1-a].save(),"PEER_PRIVATE_MUTATION");after_op();emit(sink,e);}
    bool take_response(int a,const Sink& sink){auto e=event("TAKE_RESPONSE",a);auto r=contact_->take_response(a,cut());e.message=r;e.accepted=r.accepted;
        if(r.accepted){e.changed=minds_[a].receive(r);need(e.changed,"MISSING_ACTUAL_RESPONSE");received_=true;}
        else if(r.code==MessageCode::Expired){e.changed=minds_[a].expire(r);received_=e.changed;}
        emit(sink,e);return r.accepted&&minds_[a].clue().state==gnle29::ClueState::UNVERIFIED_CLUE;}
    bool respond(int a,const Sink& sink){auto& m=minds_[a];const auto original=m.report();auto e=event("RESPOND",a);
        if(!original){e.kind="DECLINE";auto r=contact_->decline(a,cut());e.message=r;e.changed=m.expire(r);emit(sink,e);return false;}
        e.message_id=next_msg_[a]++;auto r=contact_->respond(a,e.message_id,*original,cut());e.message=r;e.accepted=r.accepted;e.changed=r.accepted?m.accept_report(r,false):m.expire(r);if(r.accepted)need(e.changed,"MISSING_ACTUAL_REPORT");emit(sink,e);
        if(r.accepted){signal(a,r.packet.kind==MessageKind::REPORT_PLACEMENT?"REPORT_PLACEMENT":"ACTUAL_UNKNOWN",sink);return true;}return false;}
    std::string advance(const Sink& sink){
        int a=schedule_->next();auto& m=minds_[a];const bool resumed=ready_&&received_;
        if(!ready_){auto e=event("OBSERVE",a);auto o=w_->port(id_.owners[a]).observe();changed_=m.observe(o);ready_=true;e.observation=o;e.changed=changed_;emit(sink,e);}
        if(phase_==Phase::Second&&!resumed){
            if(!received_&&(contact_->report_pending_for(a)||(m.communication().ask_accepted&&!m.communication().response_received&&m.clue().state==gnle29::ClueState::AWAITING))){
                if(take_response(a,sink)){paused_=true;auto e=event("UNVERIFIED_PAUSE",a);e.accepted=true;emit(sink,e);return "UNVERIFIED_PAUSE";}}
            if(contact_->request_pending_for(a)){auto e=event("TAKE_ASK",a);auto r=contact_->take_ask(a,cut());e.message=r;e.accepted=r.accepted;
                if(r.accepted){e.changed=m.receive_ask(r);received_=true;ask_taken_=e.changed;}emit(sink,e);
                if(r.accepted&&!e.changed){auto d=event("DECLINE",a,"UNBOUND_ASK");d.message=contact_->decline(a,cut());emit(sink,d);}}
            if(ask_taken_&&respond(a,sink))return "SIGNAL";
        }
        // B3 ONLY: first RELOCATE no communication, second FIND with exact
        // grounded communication + orientation rule. Resumed cut skips
        // contact intake once, never disables orientation or re-observes.
        bool mode=phase_==Phase::Second;auto d=m.next(mode,mode);
        auto decision=[&](const gnle29::Decision& z){auto e=event("DECISION",a,z.reason);e.decision=z;e.observation=m.current();emit(sink,e);};decision(d);
        if(d.ask){need(mode&&!d.action,"ASK_MOTOR_CONFLICT");auto e=event("ASK",a);e.message_id=next_msg_[a]++;auto r=contact_->ask(a,e.message_id,m.job_object(),cut());e.message=r;e.accepted=r.accepted;e.changed=r.accepted?m.accept_ask(r):m.deny_ask(r);if(r.accepted)need(e.changed,"MISSING_ASK_COST");emit(sink,e);
            if(r.accepted){signal(a,"ASK_LOCATION",sink);return "SIGNAL";}d=m.next(false,mode);need(!d.ask,"REPEATED_ASK");decision(d);}
        std::optional<Request> q;if(d.action){const auto&o=m.current();q=Request{o.owner,o.world,next_[a]++,gnle26::obs_digest(o),o.step,*d.action};}
        settle(a,q,d.reason,sink);return q?"SETTLED":"WAIT";
    }
public:
    Core(const Core&)=delete;Core&operator=(const Core&)=delete;Core(Core&&)=default;Core&operator=(Core&&)=default;
    static Core birth(const Identity& i){auto g=geometry(i);auto w=std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::birth(g.layout,i.world,i.owners)));auto a=w->port(i.owners[0]).observe(),b=w->port(i.owners[1]).observe();
        for(const auto& o:{a,b})for(U t:i.objects)need(has_token(o,t),"BLANK_OWN_TOKEN_NOT_VISIBLE");
        Core c(i,std::move(w),{Mind::birth(a),Mind::birth(b)},std::unique_ptr<Schedule>(new Schedule(Schedule::birth(i.world,i.owners,i.start))),std::unique_ptr<ContactAuthority>(new ContactAuthority(ContactAuthority::birth(i.world,i.owners))));c.validate();return c;}
    static Core restore(const Bytes& image,const Identity& expected){auto o=outer_decode(image);need(o.id==expected,"FOREIGN_IDENTITY");const auto& b=o.inner;checksum(b);need(b.size()>=216&&std::string(b.begin(),b.begin()+8)=="GN29BJT1","BAD_INNER_VERSION");
        std::size_t k=8;need(read(b,k,8)==U(expected.base+1)&&read(b,k,8)==expected.world&&read(b,k,8)==expected.owners[0]&&read(b,k,8)==expected.owners[1]&&read(b,k,8)==expected.objects[0]&&read(b,k,8)==expected.objects[1]&&read(b,k,8)==U(expected.start)&&read(b,k,8)==stage(o.phase),"FOREIGN_INNER_IDENTITY");
        std::array<U,2> next{{read(b,k,8),read(b,k,8)}},msg{{read(b,k,8),read(b,k,8)}};std::array<bool,2> demands{};for(auto& d:demands){auto q=read(b,k,8);need(q<=1,"BAD_DEMAND_FLAG");d=bool(q);}
        for(int a=0;a<4;++a)need(read(b,k,8)==0,"RESEARCH_COMPARISON_FLAG");
        std::array<bool,4> f{};for(auto& x:f){auto q=read(b,k,8);need(q<=1,"BAD_MANAGER_FLAG");x=bool(q);}for(int a=0;a<3;++a)need(read(b,k,8)==0,"RESEARCH_PAUSE_FLAG");
        auto w=take_blob(b,k),ma=take_blob(b,k),mb=take_blob(b,k),sc=take_blob(b,k),ch=take_blob(b,k);need(k+8==b.size(),"BAD_INNER_LENGTH");
        Core c(expected,std::unique_ptr<SharedWorld>(new SharedWorld(SharedWorld::restore(w,expected.world,expected.owners,expected.objects))),{Mind::restore(ma,expected.owners[0],expected.world),Mind::restore(mb,expected.owners[1],expected.world)},std::unique_ptr<Schedule>(new Schedule(Schedule::restore(sc,expected.world,expected.owners,expected.start))),std::unique_ptr<ContactAuthority>(new ContactAuthority(ContactAuthority::restore(ch,expected.world,expected.owners))));
        c.phase_=o.phase;c.paused_=o.paused;c.next_=next;c.next_msg_=msg;c.demand_=demands;c.ready_=f[0];c.changed_=f[1];c.received_=f[2];c.ask_taken_=f[3];c.validate();need(c.envelope()==image,"NONCANONICAL_JOINT");
        // Cold open has no observation/decision/motor; only the preview's
        // administrative pause changes if the saved session was active.
        c.paused_=true;return c;}
    Bytes save()const{validate();return envelope();}
    const Identity& identity()const{return id_;}const Mind& mind(int a)const{need(a==0||a==1,"BAD_ACTOR");return minds_[a];}
    gnle26::Audit world()const{return w_->audit();}gnle28::ScheduleAudit schedule()const{return schedule_->audit();}gnle28::ContactAudit contact()const{return contact_->audit();}
    U world_pin()const{return pin(w_->save());}U schedule_pin()const{return pin(schedule_->save());}U contact_pin()const{return pin(contact_->save());}U joint_pin()const{return pin(inner());}
    std::array<U,2> next_ids()const{return next_;}std::array<U,2> next_message_ids()const{return next_msg_;}
    Phase phase()const{return phase_;}bool paused()const{return paused_;}bool ready()const{return ready_;}bool received()const{return received_;}
    bool pause(){if(busy_||faulted_||paused_)return false;paused_=true;return true;}
    bool resume(){if(busy_||faulted_||phase_==Phase::Blank||phase_==Phase::Finished||bound()||schedule_->quiescent()||!paused_)return false;paused_=false;return true;}
    bool grant_first(const Sink& sink={}){
        if(busy_||faulted_||phase_!=Phase::Blank)return false;
        busy_=true;try{const auto g=geometry(id_);for(int a=0;a<2;++a){const Point d{g.dests[a].x-g.layout.start[a].x,g.dests[a].y-g.layout.start[a].y};const auto& o=minds_[a].current();auto c=own_cell(o,d);need(c&&c->wall==0&&!c->object&&!c->station&&!c->peer&&has_token(o,id_.objects[a]),"FIRST_GRANT_NOT_OWN_OBSERVED");need(minds_[a].begin_relocate(id_.objects[a],d),"FIRST_GRANT_REFUSED");demand_[a]=true;}
            phase_=Phase::First;for(int a=0;a<2;++a){auto e=event("GRANT_FIRST",a,"RELOCATE");e.accepted=e.changed=true;emit(sink,e);}busy_=false;validate();return true;
        }catch(...){busy_=false;faulted_=true;throw;}}
    bool grant_second(const Sink& sink={}){
        if(busy_||faulted_||phase_!=Phase::First||ready_||!schedule_->quiescent()||bound()||!minds_[0].job_done()||!minds_[1].job_done())return false;
        busy_=true;try{bool any=false;for(int a=0;a<2;++a){need(minds_[a].belief(id_.objects[1-a]).first_ref>0,"SECOND_TOKEN_NOT_OWN_SEEN");demand_[a]=minds_[a].begin_find(id_.objects[1-a]);any=any||demand_[a];}
            if(any){phase_=Phase::Second;for(int a=0;a<2;++a)if(demand_[a]){need(schedule_->wake(a,gnle28::WakeReason::NewDemand),"NEW_DEMAND_WAKE_REFUSED");break;}}
            for(int a=0;a<2;++a){auto e=event("GRANT_SECOND",a,"FIND");e.accepted=e.changed=demand_[a];emit(sink,e);}busy_=false;validate();return any;
        }catch(...){busy_=false;faulted_=true;throw;}}
    std::string step(const Sink& sink={}){
        if(busy_||faulted_)return "UNSETTLED";if(phase_==Phase::Blank)return "NO_ACTIVE_WORK";if(phase_==Phase::Finished)return "TERMINAL";if(bound())return "LIMIT";if(schedule_->quiescent())return "QUIESCENT";
        paused_=false;busy_=true;try{auto r=advance(sink);busy_=false;budget();return r;}catch(...){busy_=false;faulted_=true;throw;}}
    std::string run(unsigned n,const Sink& sink={}){
        if(n<1||n>32)return "INVALID_RUN_COUNT";std::string r="NO_ACTIVE_WORK";
        for(unsigned k=0;k<n;++k){r=step(sink);if(r=="UNVERIFIED_PAUSE"||r=="UNSETTLED"||r=="NO_ACTIVE_WORK"||r=="TERMINAL"||r=="LIMIT"||r=="QUIESCENT"||paused_)break;}return r;}
};
} // namespace gmshared
