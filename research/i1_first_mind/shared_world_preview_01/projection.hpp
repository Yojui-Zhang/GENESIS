#pragma once
// Observer-only text projections; never supply a command, world truth, or
// private state to an actor. Existing G8M1 own rows are read without mutation.
#include "../growth_31/b/private_mind.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace preview_ui {
using U=std::uint64_t;using Bytes=gnle26::Bytes;using Point=gnle26::Point;
using Mind=gnle29::Mind;using Obs=gnle26::Obs;using Cell=gnle26::Cell;
using Action=gnle26::Action;using Request=gnle26::Request;using Receipt=gnle26::Receipt;
inline void need(bool b,const char*s){if(!b)throw std::runtime_error(s);}
inline U pin(const Bytes&b){return gnle7::checksum(b);}
inline const char* bit(bool b){return b?"true":"false";}
inline std::string qs(const std::string&s){
    static const char* hex="0123456789abcdef";std::string o="\"";
    for(unsigned char c:s){
        if(c=='"'||c=='\\'){o+='\\';o+=char(c);}
        else if(c<32){o+="\\u00";o+=hex[c>>4];o+=hex[c&15];}
        else o+=char(c);
    }
    o+='"';return o;
}
inline std::string xy(Point p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
inline std::string token(U t){return t?("物件 "+std::to_string(t)):"無";}
inline const char* actor(int i){return i==0?"A":i==1?"B":"—";}
inline const char* dir(int d){switch(d){case 0:return "北";case 1:return "東";case 2:return "南";case 3:return "西";}return "未知";}
inline const char* action_name(Action a){
    switch(a){case Action::Forward:return "前進";case Action::Left:return "左轉";case Action::Right:return "右轉";
    case Action::Pick:return "拿取";case Action::Drop:return "放置";case Action::Stop:return "停止";}
    return "未知動作";
}
inline std::string oa(const std::optional<Action>&a){return a?std::to_string(int(*a)):"null";}
inline const char* code(gnle26::Code c){
    switch(c){case gnle26::Code::Paid:return "PAID";case gnle26::Code::Stale:return "STALE";
    case gnle26::Code::Foreign:return "FOREIGN";case gnle26::Code::Conflict:return "CONFLICT";
    case gnle26::Code::Resource:return "RESOURCE";case gnle26::Code::Stopped:return "STOPPED";
    case gnle26::Code::Budget:return "BUDGET";case gnle26::Code::Illegal:return "ILLEGAL";}
    return "UNKNOWN_CODE";
}
inline const char* mk(gnle28::MessageKind k){
    switch(k){case gnle28::MessageKind::ASK_LOCATION:return "ASK_LOCATION";case gnle28::MessageKind::REPORT_PLACEMENT:return "REPORT_PLACEMENT";case gnle28::MessageKind::UNKNOWN:return "UNKNOWN";}
    return "INVALID";
}
inline const char* mc(gnle28::MessageCode c){
    using C=gnle28::MessageCode;switch(c){case C::Accepted:return "ACCEPTED";case C::NoContact:return "NO_CONTACT";case C::Expired:return "EXPIRED";
    case C::Duplicate:return "DUPLICATE";case C::Conflict:return "CONFLICT";case C::Wrong:return "WRONG";case C::Limit:return "LIMIT";
    case C::NoPending:return "NO_PENDING";case C::Invalid:return "INVALID";}return "INVALID";
}
inline std::string cell(const Cell&c){std::ostringstream o;o<<'['<<c.wall<<','<<c.station<<','<<c.object<<','<<c.terrain<<','<<c.peer<<']';return o.str();}
template<class T>inline std::string cells(const T&a){std::ostringstream o;o<<'[';bool f=true;for(const auto&c:a){if(!f)o<<',';f=false;o<<cell(c);}o<<']';return o.str();}
inline std::string obs(const Obs&v){std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"world\":"<<v.world<<",\"local\":"<<xy(v.local)<<",\"dir\":"<<v.dir<<",\"initial_dir\":"<<v.initial_dir<<",\"hand\":"<<v.hand<<",\"step\":"<<v.step<<",\"reserve\":"<<v.reserve<<",\"stopped\":"<<bit(v.stopped)<<",\"refused\":"<<bit(v.refused)<<",\"cells\":"<<cells(v.cells)<<",\"digest\":"<<gnle26::obs_digest(v)<<'}';return o.str();}
inline std::string body(const gnle26::BodyRow&v){std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"start\":"<<xy(v.start)<<",\"pos\":"<<xy(v.pos)<<",\"initial_dir\":"<<v.initial_dir<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.hand<<",\"step\":"<<v.step<<",\"reserve\":"<<v.reserve<<",\"stopped\":"<<bit(v.stopped)<<",\"refused\":"<<bit(v.refused)<<'}';return o.str();}
inline std::string world_json(const gnle26::Audit&v){std::ostringstream o;o<<"{\"world\":"<<v.world<<",\"n\":"<<v.n<<",\"paid\":"<<v.paid<<",\"stock\":"<<v.stock<<",\"dissipated\":"<<v.dissipated<<",\"objects\":["<<v.object_ids[0]<<','<<v.object_ids[1]<<"],\"bodies\":["<<body(v.bodies[0])<<','<<body(v.bodies[1])<<"],\"cells\":"<<cells(v.cells)<<'}';return o.str();}
inline std::string req(const Request&v){std::ostringstream o;o<<"{\"owner\":"<<v.owner<<",\"world\":"<<v.world<<",\"request_id\":"<<v.id<<",\"observation\":"<<v.observation<<",\"step\":"<<v.step<<",\"action\":"<<int(v.action)<<'}';return o.str();}
inline std::string receipt(const Receipt&v){std::ostringstream o;o<<"{\"request\":"<<req(v.request)<<",\"code\":"<<qs(code(v.code))<<",\"accepted\":"<<bit(v.accepted)<<",\"moved\":"<<bit(v.moved)<<",\"picked\":"<<bit(v.picked)<<",\"dropped\":"<<bit(v.dropped)<<",\"picked_id\":"<<v.picked_id<<",\"dropped_id\":"<<v.dropped_id<<",\"fee\":"<<v.fee<<",\"next\":"<<obs(v.next)<<",\"receipt_pin\":"<<pin(gnle26::receipt_bytes(v))<<'}';return o.str();}
inline std::string message(const gnle28::Message&m){std::ostringstream o;o<<"{\"kind\":"<<qs(mk(m.kind))<<",\"contact\":"<<m.contact<<",\"token\":"<<m.token<<",\"dx\":"<<m.dx<<",\"dy\":"<<m.dy<<",\"historical\":"<<bit(m.historical)<<'}';return o.str();}
inline std::string message_receipt(const gnle28::MessageReceipt&r){return "{\"code\":"+qs(mc(r.code))+",\"accepted\":"+bit(r.accepted)+",\"packet\":"+message(r.packet)+"}";}
inline std::string job(const gnle29::JobRecord&j){std::ostringstream o;o<<"{\"kind\":"<<qs(gnle29::kind_name(j.kind))<<",\"result\":"<<qs(gnle29::job_result_name(j.result))<<",\"object\":"<<j.object<<",\"destination\":"<<xy(j.destination)<<",\"fixed_position\":"<<xy(j.fixed_position)<<",\"refs\":["<<j.object_ref<<','<<j.destination_ref<<','<<j.start_ref<<','<<j.end_ref<<','<<j.pick_ref<<','<<j.effect_ref<<','<<j.search_start<<','<<j.search_end<<','<<j.freeze_ref<<','<<j.fixed_ref<<','<<j.wait_ref<<"],\"revise\":"<<bit(j.revise)<<",\"wait_code\":"<<int(j.wait_code)<<'}';return o.str();}
inline std::string belief(const Mind&m,U t){auto b=m.belief(t);std::ostringstream o;o<<"{\"token\":"<<t<<",\"status\":"<<qs(gnle29::status_name(b.status))<<",\"first\":"<<(b.first_ref?xy(b.first):"null")<<",\"last\":"<<(b.last_ref?xy(b.last):"null")<<",\"first_ref\":"<<b.first_ref<<",\"last_ref\":"<<b.last_ref<<",\"invalid_ref\":"<<b.invalid_ref<<",\"empty_ref\":"<<b.empty_ref<<'}';return o.str();}
inline std::string comm(const Mind&m){const auto&c=m.communication();const auto&k=m.clue();std::ostringstream o;
 o<<"{\"attempted\":"<<bit(c.attempted)<<",\"ask_accepted\":"<<bit(c.ask_accepted)<<",\"response_received\":"<<bit(c.response_received)<<",\"inbound\":"<<bit(c.inbound)<<",\"report_sent\":"<<bit(c.report_sent)<<",\"report_ablated\":"<<bit(c.report_ablated)<<",\"inbound_expired\":"<<bit(c.inbound_expired)<<",\"ask_contact\":"<<c.ask_contact<<",\"ask_token\":"<<c.ask_token<<",\"inbound_contact\":"<<c.inbound_contact<<",\"inbound_token\":"<<c.inbound_token<<",\"ask_ref\":"<<c.ask_ref<<",\"receive_ref\":"<<c.receive_ref<<",\"inbound_ref\":"<<c.inbound_ref<<",\"report_ref\":"<<c.report_ref<<",\"report_evidence\":"<<c.report_evidence<<",\"received_kind\":"<<qs(mk(c.received_kind))<<",\"sent_kind\":"<<qs(mk(c.sent_kind))<<",\"received_delta\":"<<xy(c.received_delta)<<",\"receive_anchor\":"<<xy(c.receive_anchor)<<",\"sent_delta\":"<<xy(c.sent_delta)<<",\"clue\":{\"state\":"<<qs(gnle29::clue_state_name(k.state))<<",\"candidate\":"<<xy(k.candidate)<<",\"ref\":"<<k.ref<<"}}";return o.str();}
inline std::string activity(const gnle28::ActorActivity&a){std::ostringstream o;o<<"{\"opportunities\":"<<a.opportunities<<",\"attempts\":"<<a.attempts<<",\"paid\":"<<a.paid<<",\"waits\":"<<a.waits<<",\"fees\":"<<a.fees<<",\"observation_changes\":"<<a.observation_changes<<",\"demands\":"<<a.demands<<",\"resources\":"<<a.resources<<",\"signals\":"<<a.signals<<",\"received\":"<<a.received<<'}';return o.str();}
inline std::string schedule_json(const gnle28::ScheduleAudit&a){std::ostringstream o;o<<"{\"world\":"<<a.world<<",\"owners\":["<<a.owners[0]<<','<<a.owners[1]<<"],\"start\":"<<a.start<<",\"next\":"<<a.next<<",\"opportunities\":"<<a.opportunities<<",\"cycles\":"<<a.cycles<<",\"cycle_active\":"<<bit(a.cycle_active)<<",\"last_cycle_active\":"<<bit(a.last_cycle_active)<<",\"quiescent\":"<<bit(a.quiescent)<<",\"wake_pending\":"<<bit(a.wake_pending)<<",\"cap_reached\":"<<bit(a.cap_reached)<<",\"wakes\":"<<a.wakes<<",\"last_wake_actor\":"<<a.last_wake_actor<<",\"last_wake_reason\":"<<int(a.last_wake_reason)<<",\"actors\":["<<activity(a.actors[0])<<','<<activity(a.actors[1])<<"]}";return o.str();}
inline std::string crecord(const gnle28::ContactRecord&r){std::ostringstream o;o<<"{\"phase\":"<<int(r.phase)<<",\"ask_id\":"<<r.ask_id<<",\"token\":"<<r.token<<",\"contact\":"<<r.contact<<",\"reply_id\":"<<r.reply_id<<",\"ask_opportunity\":"<<r.ask_opportunity<<",\"pose\":["<<xy(r.pose[0])<<','<<xy(r.pose[1])<<"],\"heading\":["<<r.heading[0]<<','<<r.heading[1]<<"],\"peer_offset\":"<<xy(r.peer_offset)<<",\"ask_taken\":"<<bit(r.ask_taken)<<",\"response_taken\":"<<bit(r.response_taken)<<",\"reply\":"<<message(r.reply)<<'}';return o.str();}
inline std::string contact_json(const gnle28::ContactAudit&a){std::ostringstream o;o<<"{\"world\":"<<a.world<<",\"owners\":["<<a.owners[0]<<','<<a.owners[1]<<"],\"issued\":"<<a.issued<<",\"active\":"<<a.active<<",\"records\":["<<crecord(a.records[0])<<','<<crecord(a.records[1])<<"]}";return o.str();}
inline std::string planning(const gnle29::PlanningTelemetry&p){std::ostringstream o;o<<"{\"eligible\":"<<bit(p.eligible)<<",\"candidate\":"<<bit(p.candidate)<<",\"fits\":"<<bit(p.fits)<<",\"original_shortest\":"<<bit(p.original_shortest)<<",\"peer_at_target\":"<<bit(p.peer_at_target)<<",\"used\":"<<bit(p.used)<<",\"changed\":"<<bit(p.changed)<<",\"steps\":"<<p.steps<<",\"fee\":"<<p.fee<<",\"original_shortest_fee\":"<<p.original_shortest_fee<<",\"original_steps\":"<<p.original_steps<<",\"original_fee\":"<<p.original_fee<<",\"old_first\":"<<oa(p.old_first)<<",\"new_first\":"<<oa(p.new_first)<<'}';return o.str();}
inline std::string decision(const gnle29::Decision&d){std::ostringstream o;o<<"{\"reason\":"<<qs(d.reason)<<",\"action\":"<<oa(d.action)<<",\"ask\":"<<bit(d.ask)<<",\"has_target\":"<<bit(d.has_target)<<",\"target\":"<<(d.has_target?xy(d.target):"null")<<",\"searching\":"<<bit(d.searching)<<",\"planning\":"<<planning(d.planning)<<'}';return o.str();}

// Tiny interpreter for the frozen own G8M1 snapshot only. No replay, no
// address into SharedWorld, no label learned by displaying a file.
class OwnProjection {
    Bytes wire_;unsigned count_=0,n_=0;
    std::array<U,2> labels_{};
    U owner_=0,world_=0;
    U read(std::size_t at,unsigned n)const{need(n<=8&&at<=wire_.size()&&n<=wire_.size()-at,"OWN_PROJECTION_RANGE");U v=0;for(unsigned k=0;k<n;++k)v|=U(wire_[at+k])<<(8*k);return v;}
    U label(unsigned n)const{need(n<=n_,"OWN_PROJECTION_LABEL");return n?labels_[n-1]:0;}
public:
    struct Row {unsigned ref=0,kind=0;U request=0;int action=0,code=0,fee=0;bool moved=false,picked=false,dropped=false;U picked_id=0,dropped_id=0;Obs view{};};
    struct Map {std::array<std::uint8_t,625> terrain{},station{};};
    explicit OwnProjection(const Mind&m):wire_(m.save()),owner_(m.current().owner),world_(m.current().world){
        need(wire_.size()>=278&&wire_.size()<=32768&&read(0,4)==0x314d3847u&&read(4,1)==1&&read(5,8)==owner_&&read(13,8)==world_,"OWN_PROJECTION_FORMAT");
        n_=unsigned(read(21,1));labels_={read(22,8),read(30,8)};count_=unsigned(read(39,4));
        need(n_<=2&&count_>=1&&count_<=161&&count_==m.observation_count()&&wire_.size()==204+148*count_+74,"OWN_PROJECTION_LENGTH");
        need(read(wire_.size()-8,8)==pin(Bytes(wire_.begin(),wire_.end()-8)),"OWN_PROJECTION_CHECKSUM");
    }
    unsigned count()const{return count_;}unsigned label_count()const{return n_;}
    U known(unsigned k)const{need(k<n_,"OWN_PROJECTION_UNKNOWN_TOKEN");return labels_[k];}
    U hash()const{return pin(wire_);}std::size_t size()const{return wire_.size();}
    Row row(unsigned ref)const{
        need(ref>=1&&ref<=count_,"OWN_PROJECTION_REF");const std::size_t p=196+148*(ref-1);Row r;r.ref=ref;r.kind=unsigned(read(p,1));r.request=read(p+1,8);
        r.action=int(read(p+9,1));r.code=int(read(p+10,1));r.fee=int(read(p+11,1));const auto f=read(p+12,1);
        r.moved=bool(f&1);r.picked=bool(f&2);r.dropped=bool(f&4);r.picked_id=label(unsigned(read(p+13,1)));r.dropped_id=label(unsigned(read(p+14,1)));
        auto&o=r.view;o.owner=owner_;o.world=world_;o.local={int(read(p+15,1))-12,int(read(p+16,1))-12};o.dir=int(read(p+17,1));o.initial_dir=int(read(p+18,1));o.hand=label(unsigned(read(p+19,1)));o.step=int(read(p+20,1));o.reserve=int(read(p+21,1));const auto flags=read(p+22,1);o.stopped=flags&1;o.refused=flags&2;
        need(r.kind<=3&&f<8&&flags<4&&o.dir>=0&&o.dir<4,"OWN_PROJECTION_ROW");
        for(unsigned j=0;j<25;++j){auto&c=o.cells[j];const auto i=p+23+5*j;c.wall=int(read(i,1))-1;c.station=int(read(i+1,1));c.object=label(unsigned(read(i+2,1)));c.terrain=int(read(i+3,1))-1;c.peer=int(read(i+4,1));}
        return r;
    }
    static Point at(const Obs&o,int i){constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};const int f=i/5-2,r=i%5-2,d=o.dir,g=(d+1)%4;return {o.local.x+f*dx[d]+r*dx[g],o.local.y+f*dy[d]+r*dy[g]};}
    static int ix(Point p){return p.x>=-12&&p.x<=12&&p.y>=-12&&p.y<=12?(p.y+12)*25+p.x+12:-1;}
    Map map()const{
        Map m;for(unsigned ref=1;ref<=count_;++ref){const auto o=row(ref).view;for(int j=0;j<25;++j){const auto&c=o.cells[j];if(c.wall<0)continue;
            const int i=ix(at(o,j));need(i>=0,"OWN_PROJECTION_MAP_RANGE");const auto v=std::uint8_t(c.wall==1?1:c.terrain+2);
            need(!m.terrain[i]||(m.terrain[i]==v&&m.station[i]==c.station),"OWN_PROJECTION_STATIC_TERRAIN");m.terrain[i]=v;m.station[i]=std::uint8_t(c.station);}}
        return m;
    }
    char glyph(const Cell&c)const{
        if(c.wall<0)return '?';if(c.wall==1)return '#';if(c.peer)return 'P';
        if(c.object){for(unsigned k=0;k<n_;++k)if(c.object==labels_[k])return char('1'+k);return '?';}
        if(c.station)return 'S';return c.terrain==1?':':c.terrain==2?'~':'.';
    }
};
inline std::string own(const Mind&m){
    const auto&o=m.current();OwnProjection p(m);std::ostringstream s;
    s<<"{\"pin\":"<<p.hash()<<",\"size\":"<<p.size()<<",\"logical_bytes\":"<<m.memory_bytes()<<",\"observations\":"<<m.observation_count()<<",\"active_observations\":"<<m.active_count()<<",\"ref\":"<<m.current_ref()<<",\"local\":"<<xy(o.local)<<",\"dir\":"<<o.dir<<",\"hand\":"<<o.hand<<",\"step\":"<<o.step<<",\"reserve\":"<<o.reserve<<",\"stopped\":"<<bit(o.stopped)<<",\"refused\":"<<bit(o.refused)<<",\"known_tokens\":[";
    for(unsigned k=0;k<p.label_count();++k)s<<(k?",":"")<<p.known(k);
    s<<"],\"beliefs\":[";for(unsigned k=0;k<p.label_count();++k)s<<(k?",":"")<<belief(m,p.known(k));
    s<<"],\"jobs\":["<<job(m.job(1))<<','<<job(m.job(2))<<"],\"job_count\":"<<m.job_count()<<",\"job_id\":"<<m.job_id()<<",\"job_kind\":"<<qs(gnle29::kind_name(m.job_kind()))<<",\"job_object\":"<<m.job_object()<<",\"job_destination\":"<<xy(m.job_destination())<<",\"job_reason\":"<<qs(m.job_reason())<<",\"job_active\":"<<bit(m.job_active())<<",\"job_done\":"<<bit(m.job_done())<<",\"job_success\":"<<bit(m.job_success())<<",\"job_waiting\":"<<bit(m.job_waiting())<<",\"search_paid\":"<<m.search_paid()<<",\"search_units\":"<<m.search_units()<<",\"communication\":"<<comm(m)<<",\"view\":"<<obs(o)<<'}';return s.str();
}
inline std::string own_row(const OwnProjection::Row&r){std::ostringstream o;o<<"{\"ref\":"<<r.ref<<",\"kind\":"<<r.kind<<",\"request_id\":"<<r.request<<",\"action\":"<<(r.kind>=2?std::to_string(r.action):"null")<<",\"code\":"<<(r.kind>=2?qs(code(gnle26::Code(r.code))):"null")<<",\"fee\":"<<r.fee<<",\"moved\":"<<bit(r.moved)<<",\"picked\":"<<bit(r.picked)<<",\"dropped\":"<<bit(r.dropped)<<",\"picked_id\":"<<r.picked_id<<",\"dropped_id\":"<<r.dropped_id<<",\"view\":"<<obs(r.view)<<'}';return o.str();}
} // namespace preview_ui
