#pragma once
#include "../../growth_28/b/shared_world.hpp"
#include "../../growth_30/b/contact.hpp"
#include "orientation_bfs.hpp"
#include <utility>
#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <vector>

namespace gnle29 {
using gnle26::Obs;using gnle26::Request;using gnle26::Receipt;using gnle26::Point;using gnle26::Cell;
using gnle26::Action;using gnle26::Code;using gnle26::obs_digest;
using gnle28::Message;using gnle28::MessageKind;using gnle28::MessageReceipt;using gnle28::MessageCode;
// This file sees only actor-local projections/receipts, not SharedWorld,
// layout, global revision, peer receipt, absolute origin or object index.
enum class Status:std::uint8_t { VISIBLE,LAST_SEEN,INVALIDATED,UNKNOWN,HELD_SELF };
inline const char* status_name(Status s){
    switch(s){
    case Status::VISIBLE:return "VISIBLE";case Status::LAST_SEEN:return "LAST_SEEN";
    case Status::INVALIDATED:return "INVALIDATED";case Status::UNKNOWN:return "UNKNOWN";
    case Status::HELD_SELF:return "HELD_SELF";
    }return "UNKNOWN";
}
struct Belief {
    Status status=Status::UNKNOWN;
    Point first{},last{};
    unsigned first_ref=0,last_ref=0,invalid_ref=0,empty_ref=0;
};
enum class Kind:std::uint8_t { NONE,RELOCATE,FIND };
enum class JobResult:std::uint8_t { NONE,ACTIVE,COMPLETE,ALREADY_SATISFIED,UNKNOWN,SEARCH_LIMIT,STALE_FAILED,SAFE_REFUSAL,RESOURCE,NO_RESERVE,STOPPED,REFUSED };
inline const char* kind_name(Kind k){switch(k){case Kind::NONE:return "NONE";case Kind::RELOCATE:return "RELOCATE";case Kind::FIND:return "FIND";}return "NONE";}
inline const char* job_result_name(JobResult r){
    switch(r){
    case JobResult::NONE:return "NONE";case JobResult::ACTIVE:return "ACTIVE";case JobResult::COMPLETE:return "COMPLETE";
    case JobResult::ALREADY_SATISFIED:return "ALREADY_SATISFIED";case JobResult::UNKNOWN:return "UNKNOWN";
    case JobResult::SEARCH_LIMIT:return "SEARCH_LIMIT";case JobResult::STALE_FAILED:return "STALE_NO_EFFECT";
    case JobResult::SAFE_REFUSAL:return "SAFE_REFUSAL";case JobResult::RESOURCE:return "RESOURCE";
    case JobResult::NO_RESERVE:return "NO_RESERVE";case JobResult::STOPPED:return "STOPPED";case JobResult::REFUSED:return "REFUSED";
    }return "UNKNOWN";
}
struct JobRecord {
    Kind kind=Kind::NONE;JobResult result=JobResult::NONE;std::uint64_t object=0;
    Point destination{},fixed_position{};
    // Every ref is an actual own observation ordinal, never global time.
    unsigned object_ref=0,destination_ref=0,start_ref=0,end_ref=0,pick_ref=0,effect_ref=0;
    unsigned search_start=0,search_end=0,freeze_ref=0,fixed_ref=0,wait_ref=0;
    bool revise=true;
    std::uint8_t wait_code=0; // 0 none / 1 occupied / 2 known route absent
};
// Ephemeral decision recorder only: no new persistent private fields.
struct PlanningTelemetry {
    bool eligible=false,candidate=false,fits=false,original_shortest=false,peer_at_target=false,used=false,changed=false;
    int steps=-1,fee=-1,original_shortest_fee=-1,original_steps=-1,original_fee=-1;
    std::optional<Action> old_first{},new_first{};
};
struct Decision {
    std::optional<Action> action;
    const char* reason="NONE";
    bool has_target=false;
    Point target{};
    bool searching=false;
    bool ask=false; // separate communication proposal, never native action
    PlanningTelemetry planning{};
};
enum class ClueState:std::uint8_t { NONE,AWAITING,UNVERIFIED_CLUE,VERIFIED,REFUTED,UNKNOWN,EXPIRED,NO_ROUTE,LIMIT,NO_CONTACT,OWN_PRIOR_FALLBACK };
inline const char* clue_state_name(ClueState s){
    switch(s){
    case ClueState::NONE:return "NONE";case ClueState::AWAITING:return "AWAITING";
    case ClueState::UNVERIFIED_CLUE:return "UNVERIFIED_CLUE";case ClueState::VERIFIED:return "VERIFIED";
    case ClueState::REFUTED:return "REFUTED";case ClueState::UNKNOWN:return "UNKNOWN";
    case ClueState::EXPIRED:return "EXPIRED";case ClueState::NO_ROUTE:return "NO_ROUTE";
    case ClueState::LIMIT:return "LIMIT";case ClueState::NO_CONTACT:return "NO_CONTACT";
    case ClueState::OWN_PRIOR_FALLBACK:return "OWN_PRIOR_FALLBACK";
    }return "NONE";
}
struct Clue {ClueState state=ClueState::NONE;Point candidate{};unsigned ref=0;};
struct Communication {
    bool attempted=false,ask_accepted=false,response_received=false;
    bool inbound=false,report_sent=false,report_ablated=false,inbound_expired=false;
    std::uint64_t ask_contact=0,ask_token=0,inbound_contact=0,inbound_token=0;
    unsigned ask_ref=0,receive_ref=0,inbound_ref=0,report_ref=0,report_evidence=0;
    MessageKind received_kind=MessageKind::UNKNOWN,sent_kind=MessageKind::UNKNOWN;
    Point received_delta{},receive_anchor{},sent_delta{};
    Clue clue{};
};
static_assert(sizeof(Communication)<=256,"bounded additional private communication state");
namespace mind_detail {
using U=std::uint64_t;using Bytes=std::vector<std::uint8_t>;
constexpr int OwnN=25,OwnK=OwnN*OwnN,OwnR=OwnN/2;
constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
inline void ck(bool ok,const char* why){if(!ok)throw std::invalid_argument(why);}
inline bool same(Point a,Point b){return a.x==b.x&&a.y==b.y;}
inline bool inside(Point p){return p.x>=-OwnR&&p.x<=OwnR&&p.y>=-OwnR&&p.y<=OwnR;}
inline int ix(Point p){return inside(p)?(p.y+OwnR)*OwnN+p.x+OwnR:-1;}
inline Point xy(int i){ck(i>=0&&i<OwnK,"unknown own point");return {i%OwnN-OwnR,i/OwnN-OwnR};}
inline Point plus(Point p,int d){return {p.x+dx[d],p.y+dy[d]};}
inline Point at(const Obs&o,int i){int f=i/5-2,r=i%5-2,h=o.dir;return {o.local.x+f*dx[h]+r*dx[(h+1)%4],o.local.y+f*dy[h]+r*dy[(h+1)%4]};}
inline int md(Point a,Point b){return std::abs(a.x-b.x)+std::abs(a.y-b.y);}
inline bool eq(const Cell&a,const Cell&b){return a.wall==b.wall&&a.station==b.station&&a.object==b.object&&a.terrain==b.terrain&&a.peer==b.peer;}
inline bool body_eq(const Obs&a,const Obs&b){return a.owner==b.owner&&a.world==b.world&&same(a.local,b.local)&&a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.hand==b.hand&&a.step==b.step&&a.reserve==b.reserve&&a.stopped==b.stopped&&a.refused==b.refused;}
inline bool obs_eq(const Obs&a,const Obs&b){return body_eq(a,b)&&std::equal(a.cells.begin(),a.cells.end(),b.cells.begin(),eq);}
inline bool nav(Action a){return a==Action::Forward||a==Action::Left||a==Action::Right;}
inline bool known_action(Action a){return nav(a)||a==Action::Pick||a==Action::Drop||a==Action::Stop;}
inline Action align(int from,int to,Action a){return from==to?a:((to-from+4)%4==3?Action::Left:Action::Right);}
inline U checksum(const Bytes&b){U h=14695981039346656037ull;for(auto x:b){h^=x;h*=1099511628211ull;}return h;}
struct Writer {Bytes b;void u(U v,unsigned n){for(unsigned k=0;k<n;++k){b.push_back(std::uint8_t(v));v>>=8;}}};
struct Reader {
    const Bytes& b;std::size_t i=0;
    U u(unsigned n){ck(i+n<=b.size(),"truncated private observation");U x=0;for(unsigned k=0;k<n;++k)x|=U(b[i++])<<(8*k);return x;}
    bool flag(){auto x=u(1);ck(x<2,"noncanonical private flag");return x!=0;}
};
}
class Mind {
    using U=mind_detail::U;using Bytes=mind_detail::Bytes;
    static constexpr unsigned Limit=161,RecordSize=148,ActiveLimit=32;
    static constexpr unsigned Birth=0,Read=1,Paid=2,Reject=3;
    static constexpr std::uint32_t Magic=0x314d3847u; // G8M1, old own history plus communication tail
    using Row=std::array<std::uint8_t,RecordSize>;
    // Only IDs actually present in own observations/hand can enter this
    // table. Packed ordinals are PRIVATE local dictionary indexes, never
    // world object indexes. Decode reconstructs the exact discovery order.
    U owner_=0,world_=0;
    std::array<U,2> labels_{};
    unsigned labels_n_=0,count_=0,active_=0;
    std::array<Row,Limit> rows_{};
    Obs current_{};
    // 0 unknown,1 wall,2..4 own observed static terrain. Station is
    // immutable only, mutable peer/object occupancy lives in observations.
    std::array<std::uint8_t,mind_detail::OwnK> map_{},station_{};
    std::array<Belief,2> belief_{};
    std::array<JobRecord,2> jobs_{};
    unsigned jobs_n_=0;
    Communication comm_{};
    explicit Mind(U owner,U world):owner_(owner),world_(world){mind_detail::ck(owner&&world,"private owner/world");}
    JobRecord& latest(){mind_detail::ck(jobs_n_>0,"no private demand");return jobs_[jobs_n_-1];}
    const JobRecord& latest()const{mind_detail::ck(jobs_n_>0,"no private demand");return jobs_[jobs_n_-1];}
    static bool success(JobResult r){return r==JobResult::COMPLETE||r==JobResult::ALREADY_SATISFIED;}
    const Obs observation_at(unsigned ref)const{mind_detail::ck(ref>0&&ref<=count_,"absent own observation");return decode(rows_[ref-1],owner_,world_,labels_,labels_n_).obs;}
    static const char* wait_name(unsigned code){return code==1?"WAIT_OCCUPIED":"WAIT_NO_KNOWN_ROUTE";}
    bool searching()const{return jobs_n_&&latest().search_start&&!latest().search_end;}
    void clear_wait(JobRecord& j){j.wait_code=0;j.wait_ref=0;}
    int known(U token)const{if(!token)return 0;for(unsigned i=0;i<labels_n_;++i)if(labels_[i]==token)return int(i+1);return -1;}
    unsigned learn_label(U token){
        int i=known(token);if(i>=0)return unsigned(i);
        mind_detail::ck(labels_n_<2,"too many privately seen object IDs");
        labels_[labels_n_++]=token;return labels_n_;
    }
    U token(unsigned i)const{mind_detail::ck(i<=labels_n_,"absent own token reference");return i?labels_[i-1]:0;}
    void valid(const Obs&o)const{
        using namespace mind_detail;
        ck(o.owner==owner_&&o.world==world_&&inside(o.local)&&o.dir>=0&&o.dir<4&&o.initial_dir>=0&&o.initial_dir<4&&
           o.step>=0&&o.step<=128&&o.reserve>=0&&o.reserve<=64&&o.cells[12].wall==0&&!o.cells[12].peer,"invalid own observation");
        std::array<U,2> seen{};unsigned n=0;
        for(unsigned j=0;j<25;++j){
            const auto& c=o.cells[j];
            ck(c.wall>=-1&&c.wall<=1&&c.station>=0&&c.station<=2&&c.peer>=0&&c.peer<=1&&
               (c.wall==0?(c.terrain>=0&&c.terrain<=2):(!c.station&&!c.object&&!c.peer&&c.terrain==-1))&&
               (c.wall<0||inside(at(o,int(j)))),"invalid masked local cell");
            if(c.object){ck(c.object!=o.hand&&n<2&&std::find(seen.begin(),seen.end(),c.object)==seen.end(),"invalid visible possession");seen[n++]=c.object;}
        }
    }
    std::optional<Cell> visible(const Obs&o,Point p)const{
        for(int j=0;j<25;++j)if(o.cells[j].wall>=0&&mind_detail::same(mind_detail::at(o,j),p))return o.cells[j];
        return {};
    }
    std::optional<Point> seeing(const Obs&o,U id)const{
        for(int j=0;j<25;++j)if(o.cells[j].wall==0&&o.cells[j].object==id&&id)return mind_detail::at(o,j);
        return {};
    }
    void ingest(const Obs&o,unsigned ref){
        using namespace mind_detail;
        // Only static geometry uses equality across observations. Mutable
        // occupancy is never imported from another actor or a full map.
        for(int j=0;j<25;++j){
            const auto& c=o.cells[j];if(c.wall<0)continue;int i=ix(at(o,j));ck(i>=0,"outside local map");
            unsigned t=c.wall==1?1:unsigned(c.terrain+2);
            ck(!map_[i]||(map_[i]==t&&station_[i]==c.station),"static own terrain changed");
            map_[i]=std::uint8_t(t);station_[i]=std::uint8_t(c.station);
        }
        for(unsigned k=0;k<labels_n_;++k){
            U id=labels_[k];auto& b=belief_[k];auto now=seeing(o,id);
            // Only a genuinely visible old ordinary cell can be an empty
            // witness. A masked cell NEVER supplies negative evidence.
            if(b.first_ref&&!b.empty_ref){auto f=visible(o,b.first);if(f&&f->wall==0&&!f->object)b.empty_ref=ref;}
            if(b.last_ref&&b.invalid_ref<b.last_ref){
                const auto old=visible(o,b.last);
                if((old&&old->wall==0&&old->object!=id)||(now&&!same(*now,b.last)))b.invalid_ref=ref;
            }
            if(now){
                if(!b.first_ref){b.first=*now;b.first_ref=ref;}
                b.last=*now;b.last_ref=ref;b.status=Status::VISIBLE;
            }else if(o.hand==id)b.status=Status::HELD_SELF;
            else if(b.last_ref&&b.invalid_ref>=b.last_ref)b.status=b.invalid_ref==ref?Status::INVALIDATED:Status::UNKNOWN;
            else b.status=b.last_ref?Status::LAST_SEEN:Status::UNKNOWN;
        }
        current_=o;
        refresh_clue();
    }
    Row encode(unsigned kind,const Obs&o,U id,Action action,Code code,int fee,bool moved,U picked,U dropped){
        using namespace mind_detail;valid(o);Row out{};unsigned at=0;
        auto put=[&](U x,unsigned bytes=1){for(unsigned n=0;n<bytes;++n){ck(at<out.size(),"private record range");out[at++]=std::uint8_t(x);x>>=8;}};
        put(kind);put(id,8);put(unsigned(action));put(unsigned(code));put(unsigned(fee));
        put(unsigned(moved)|(unsigned(picked!=0)<<1)|(unsigned(dropped!=0)<<2));
        // Canonical discovery order: own hand, then own literal masked cells.
        unsigned h=learn_label(o.hand);for(const auto& c:o.cells)learn_label(c.object);
        auto pk=known(picked),dp=known(dropped);ck(pk>=0&&dp>=0,"hand effect references unknown own object");put(unsigned(pk));put(unsigned(dp));
        put(unsigned(o.local.x+OwnR));put(unsigned(o.local.y+OwnR));put(unsigned(o.dir));put(unsigned(o.initial_dir));put(h);put(unsigned(o.step));put(unsigned(o.reserve));
        put(unsigned(o.stopped)|(unsigned(o.refused)<<1));
        for(const auto& c:o.cells){put(unsigned(c.wall+1));put(unsigned(c.station));put(unsigned(known(c.object)));put(unsigned(c.terrain+1));put(unsigned(c.peer));}
        ck(at==RecordSize,"private packed observation size");return out;
    }
    struct Decoded{unsigned kind=0;U id=0,pick=0,drop=0;Action action=Action::Forward;Code code=Code::Paid;int fee=0;bool moved=false;Obs obs{};};
    static Decoded decode(const Row& raw,U owner,U world,const std::array<U,2>& ids,unsigned count){
        using namespace mind_detail;unsigned at=0;auto read=[&](unsigned n=1){U v=0;for(unsigned k=0;k<n;++k){ck(at<raw.size(),"truncated private row");v|=U(raw[at++])<<(8*k);}return v;};
        auto object=[&](unsigned j)->U{ck(j<=count,"invalid private object lookup");return j?ids[j-1]:0;};
        Decoded d;d.kind=unsigned(read());d.id=read(8);d.action=Action(read());d.code=Code(read());d.fee=int(read());auto flags=read();
        ck(flags<8,"invalid private receipt flags");d.moved=bool(flags&1);d.pick=object(unsigned(read()));d.drop=object(unsigned(read()));
        ck(bool(flags&2)==bool(d.pick)&&bool(flags&4)==bool(d.drop),"invalid private hand receipt");
        auto&o=d.obs;o.owner=owner;o.world=world;o.local={int(read())-OwnR,int(read())-OwnR};o.dir=int(read());o.initial_dir=int(read());o.hand=object(unsigned(read()));o.step=int(read());o.reserve=int(read());flags=read();ck(flags<4,"invalid private body flags");o.stopped=bool(flags&1);o.refused=bool(flags&2);
        for(auto& c:o.cells){c.wall=int(read())-1;c.station=int(read());c.object=object(unsigned(read()));c.terrain=int(read())-1;c.peer=int(read());}
        ck(at==RecordSize&&d.kind<=Reject&&known_action(d.action)&&unsigned(d.code)<=unsigned(Code::Illegal)&&
           (d.kind==Reject?d.code!=Code::Paid:d.code==Code::Paid),"bad private observation record");return d;
    }
    void append(unsigned kind,const Obs&o,U id=0,Action act=Action::Forward,Code code=Code::Paid,int fee=0,bool moved=false,U pk=0,U dp=0){
        using namespace mind_detail;
        ck(count_<Limit,"private observation history cap");
        if(kind==Read||kind==Reject){ck(active_<ActiveLimit,"independent observation limit");++active_;}
        auto record=encode(kind,o,id,act,code,fee,moved,pk,dp);rows_[count_++]=record;ingest(o,count_);
    }
    static bool same_own_pose(const Obs&a,const Obs&b){
        using namespace mind_detail;return a.owner==b.owner&&a.world==b.world&&same(a.local,b.local)&&a.dir==b.dir&&a.initial_dir==b.initial_dir&&a.hand==b.hand&&a.step==b.step&&a.reserve==b.reserve&&a.stopped==b.stopped;
    }
    void valid_paid(const Receipt&r)const{
        using namespace mind_detail;
        const auto&p=current_;const auto&o=r.next;const auto a=r.request.action;
        valid(o);ck(r.accepted&&r.code==Code::Paid&&known_action(a)&&r.fee>=1&&r.fee<=6&&
           r.request.id&&r.request.step==p.step&&r.request.observation==obs_digest(p)&&!p.stopped&&!p.refused&&
           o.step==p.step+1&&o.reserve==p.reserve-r.fee&&o.initial_dir==p.initial_dir&&!o.refused,"bad actual own paid receipt");
        const auto f=p.cells[17];
        const bool move=a==Action::Forward&&f.wall==0&&!f.peer;
        const bool pick=a==Action::Pick&&f.wall==0&&!p.hand&&f.object;
        const bool drop=a==Action::Drop&&f.wall==0&&p.hand&&!f.object;
        ck(o.dir==(p.dir+(a==Action::Right?1:a==Action::Left?3:0))%4&&
           same(o.local,move?plus(p.local,p.dir):p.local)&&r.moved==move&&(move||r.fee==1)&&
           r.picked==pick&&r.dropped==drop&&r.picked==bool(r.picked_id)&&r.dropped==bool(r.dropped_id)&&
           o.stopped==(a==Action::Stop),"bad receipt odometry/hand");
        if(r.picked)ck(a==Action::Pick&&!p.hand&&p.cells[17].wall==0&&p.cells[17].object==r.picked_id&&o.hand==r.picked_id,"false actual Pick evidence");
        else if(r.dropped)ck(a==Action::Drop&&p.hand==r.dropped_id&&!o.hand&&p.cells[17].wall==0&&!p.cells[17].object,"false actual Drop evidence");
        else ck(o.hand==p.hand,"unconfirmed native hand change");
    }
    Decision stop(JobResult w){
        auto& j=latest();j.result=w;j.end_ref=count_;clear_wait(j);
        return {{},job_result_name(w),false,{},searching()};
    }
    Decision wait(unsigned code){
        auto& j=latest();j.wait_code=std::uint8_t(code);j.wait_ref=count_;
        return {{},wait_name(code),false,{},searching()};
    }
    // Only the connected component of actor's own known floors. Visible peer
    // occupancy blocks a route; do not retain unseen peer positions as facts.
    struct Routes{std::array<std::int16_t,mind_detail::OwnK> dist{},q{};std::array<std::int8_t,mind_detail::OwnK> first{};};
    Routes routes()const{
        using namespace mind_detail;Routes r;r.dist.fill(-1);r.first.fill(-1);int start=ix(current_.local);ck(start>=0&&map_[start]>=2,"own route origin");
        std::array<bool,OwnK> blocked{};for(int j=0;j<25;++j)if(current_.cells[j].wall==0&&current_.cells[j].peer){int t=ix(at(current_,j));if(t>=0)blocked[t]=true;}
        unsigned h=0,t=0;r.q[t++]=std::int16_t(start);r.dist[start]=0;
        while(h<t){int i=r.q[h++];for(int d=0;d<4;++d){int k=ix(plus(xy(i),d));if(k<0||r.dist[k]>=0||map_[k]<2||blocked[k])continue;
            r.dist[k]=std::int16_t(r.dist[i]+1);r.first[k]=std::int8_t(i==start?d:r.first[i]);r.q[t++]=std::int16_t(k);}}
        return r;
    }
    // The exact old shortest-hop stance/tie is shared by the real old
    // executor and read-only telemetry. No full private-state scratch copy.
    struct LegacyStance {int hops=-1,first=-1,face=-1;};
    LegacyStance legacy_stance(Point target)const{
        using namespace mind_detail;const auto r=routes();int best=-1,face=-1;
        for(int d=0;d<4;++d){int j=ix(plus(target,(d+2)%4));if(j<0||r.dist[j]<0)continue;
            if(best<0||r.dist[j]<r.dist[best]||(r.dist[j]==r.dist[best]&&j<best)){best=j;face=d;}}
        return best<0?LegacyStance{}:LegacyStance{r.dist[best],r.first[best],face};
    }
    std::optional<Action> legacy_visible_first(Point target)const{
        using namespace mind_detail;const auto r=legacy_stance(target);
        if(r.hops<0)return {};
        if(r.hops)return align(current_.dir,r.first,Action::Forward);
        if(current_.dir!=r.face)return align(current_.dir,r.face,Action::Forward);
        if(!same(at(current_,17),target))return {};
        const auto& c=current_.cells[17];
        if(c.wall!=0||current_.hand||c.object!=latest().object||c.peer)return {};
        return Action::Pick;
    }
    Decision approach(Point target,bool fixed,bool placing=false) {
        using namespace mind_detail;const auto r=legacy_stance(target);
        if(r.hops<0)return fixed?stop(JobResult::SAFE_REFUSAL):wait(2);
        const char* desc=fixed?"STALE_FIXED":placing?"CARRY_TO_KNOWN_DEST":"SEEK_OWN_OBSERVATION";
        Decision out{{},desc,true,target,searching()};
        if(r.hops){out.action=align(current_.dir,r.first,Action::Forward);return out;}
        if(current_.dir!=r.face){out.action=align(current_.dir,r.face,Action::Forward);return out;}
        if(!same(at(current_,17),target))return stop(JobResult::SAFE_REFUSAL);
        const auto& c=current_.cells[17];U id=latest().object;
        if(placing){
            if(c.wall!=0||c.station||current_.hand!=id)return stop(JobResult::SAFE_REFUSAL);
            if(c.peer||c.object)return wait(1);
            out.action=Action::Drop;out.reason="VISIBLE_LEGAL_DROP";return out;
        }
        if(c.wall!=0||current_.hand||(c.object!=id&&(!fixed||c.object)))return stop(JobResult::SAFE_REFUSAL);
        if(c.peer)return fixed?stop(JobResult::SAFE_REFUSAL):wait(1);
        out.action=Action::Pick;out.reason=fixed?"STALE_PICK":"VISIBLE_PICK";return out;
    }
    std::optional<Point> peer_anchor(const Obs&o)const{
        using namespace mind_detail;std::optional<Point> p;
        for(int j=0;j<25;++j)if(o.cells[j].wall==0&&o.cells[j].peer){
            if(p)return {};p=at(o,j);
        }
        return p;
    }
    static bool same_message(const Message&a,const Message&b){
        return a.kind==b.kind&&a.contact==b.contact&&a.token==b.token&&a.dx==b.dx&&a.dy==b.dy&&a.historical==b.historical;
    }
    static bool admitted(const MessageReceipt&r){return r.accepted&&r.code==MessageCode::Accepted;}
    static bool ask_shape(const Message&m){return m.kind==MessageKind::ASK_LOCATION&&m.contact&&m.token&&!m.dx&&!m.dy&&!m.historical;}
    static bool response_shape(const Message&m){
        return m.contact&&m.token&&(m.kind==MessageKind::UNKNOWN?(!m.dx&&!m.dy&&!m.historical):
            m.kind==MessageKind::REPORT_PLACEMENT&&m.historical&&m.dx>=-10&&m.dx<=10&&m.dy>=-10&&m.dy<=10);
    }
    bool sender_live(const Obs&o)const{return !o.stopped&&!o.refused&&o.reserve>0&&o.step<128;}
    bool contradiction(const Obs&o,U token,Point q)const{
        const auto c=visible(o,q);const auto other=seeing(o,token);
        return (c&&c->wall==0&&c->object!=token)||(other&&!mind_detail::same(*other,q))||o.hand==token;
    }
    // Actual own Drop provenance only; a past placement is not current truth.
    unsigned placement_evidence(U token,unsigned through)const{
        using namespace mind_detail;
        if(!jobs_n_||!through||through>count_)return 0;
        const auto&j=jobs_[0];
        if(j.kind!=Kind::RELOCATE||j.result!=JobResult::COMPLETE||j.object!=token||
           !j.pick_ref||j.effect_ref!=j.end_ref||j.pick_ref>=j.effect_ref||j.effect_ref>through)return 0;
        const auto p=decode(rows_[j.pick_ref-1],owner_,world_,labels_,labels_n_);
        const auto d=decode(rows_[j.effect_ref-1],owner_,world_,labels_,labels_n_);
        if(p.kind!=Paid||p.action!=Action::Pick||p.pick!=token||p.obs.hand!=token||
           d.kind!=Paid||d.action!=Action::Drop||d.drop!=token||d.obs.hand||
           !same(at(d.obs,17),j.destination)||d.obs.cells[17].wall!=0||d.obs.cells[17].object!=token)return 0;
        if(j.pick_ref<2||j.effect_ref<2)return 0;
        const auto pp=observation_at(j.pick_ref-1),dp=observation_at(j.effect_ref-1);
        if(pp.hand||pp.cells[17].wall!=0||pp.cells[17].object!=token||
           dp.hand!=token||dp.cells[17].wall!=0||dp.cells[17].object)return 0;
        for(unsigned ref=j.effect_ref+1;ref<=through;++ref)
            if(contradiction(observation_at(ref),token,j.destination))return 0;
        return j.effect_ref;
    }
    std::pair<Message,unsigned> own_report(U contact,U token,unsigned ref)const{
        const auto evidence=placement_evidence(token,ref);
        if(!evidence)return {Message{MessageKind::UNKNOWN,contact,token,0,0,false},0};
        const auto q=mind_detail::at(observation_at(evidence),17),p=observation_at(ref).local;
        return {Message{MessageKind::REPORT_PLACEMENT,contact,token,q.x-p.x,q.y-p.y,true},evidence};
    }
    ClueState clue_evidence(const Obs&o,Point q,U token)const{
        const auto c=visible(o,q);
        if(c&&c->wall==0&&c->object==token)return ClueState::VERIFIED;
        if(c&&c->wall==0&&c->object!=token)return ClueState::REFUTED;
        return ClueState::UNVERIFIED_CLUE;
    }
    void refresh_clue(){
        if(comm_.clue.state!=ClueState::UNVERIFIED_CLUE||count_<=comm_.receive_ref)return;
        const auto state=clue_evidence(current_,comm_.clue.candidate,comm_.ask_token);
        if(state!=ClueState::UNVERIFIED_CLUE){comm_.clue.state=state;comm_.clue.ref=count_;}
    }
    void finish_clue(ClueState state){
        if(comm_.clue.state==ClueState::UNVERIFIED_CLUE){comm_.clue.state=state;comm_.clue.ref=count_;}
    }
    // Optimistic geometry from OWN known static blockers alone. Unknown
    // intermediate floor is not assumed traversable; it only gives possible
    // additional sight from a reachable known viewpoint.
    bool could_see(Point p,Point q)const{
        using namespace mind_detail;
        if(md(p,q)==0)return true;int x=std::abs(q.x-p.x),y=std::abs(q.y-p.y);
        if(x>2||y>2||!inside(q))return false;
        int sx=(q.x>p.x)-(q.x<p.x),sy=(q.y>p.y)-(q.y<p.y),i=0,j=0;
        auto wall=[&](Point a){int k=ix(a);return k<0||map_[k]==1;};
        while(i<x||j<y){
            int c=(2*i+1)*y-(2*j+1)*x;
            if(!c){if(wall({p.x+sx,p.y})||wall({p.x,p.y+sy}))return false;p.x+=sx;p.y+=sy;++i;++j;}
            else if(c<0){p.x+=sx;++i;}else{p.y+=sy;++j;}
            if((i<x||j<y)&&wall(p))return false;
        }return true;
    }
    std::optional<Decision> clue_step(){
        using namespace mind_detail;
        if(comm_.clue.state!=ClueState::UNVERIFIED_CLUE)return {};
        refresh_clue();if(comm_.clue.state!=ClueState::UNVERIFIED_CLUE)return {};
        const auto q=comm_.clue.candidate;const int k=ix(q);
        // An existing packet at the receive cut may make a clue unnecessary
        // or inconsistent. It is NOT a subsequent verification/refutation.
        if(count_==comm_.receive_ref&&visible(current_,q)){finish_clue(ClueState::OWN_PRIOR_FALLBACK);return {};}
        if(k<0||map_[k]==1||station_[k]){finish_clue(ClueState::NO_ROUTE);return {};}
        const auto r=routes();int best=-1;
        // Reachable own known stance with possible own sight, not a claim of
        // exact route success; never turn a clue into known floor or a Pick.
        const unsigned left=12-search_units();
        for(int j=0;j<OwnK;++j)if(r.dist[j]>0&&unsigned(r.dist[j])<=left&&
            r.dist[j]<=current_.reserve&&could_see(xy(j),q)){
            if(best<0||r.dist[j]<r.dist[best]||(r.dist[j]==r.dist[best]&&j<best))best=j;
        }
        if(best<0){finish_clue(ClueState::NO_ROUTE);return {};}
        return Decision{align(current_.dir,r.first[best],Action::Forward),"UNVERIFIED_CLUE_VERIFY",true,q,true,false};
    }
    Decision search(){
        using namespace mind_detail;
        auto r=routes();std::array<bool,OwnK> covered{},visited{};
        for(unsigned i=latest().search_start;i<=count_;++i){
            auto o=decode(rows_[i-1],owner_,world_,labels_,labels_n_).obs;int here=ix(o.local);ck(here>=0,"own search position");visited[here]=true;
            for(int j=0;j<25;++j)if(o.cells[j].wall>=0){int k=ix(at(o,j));if(k>=0)covered[k]=true;}
        }
        int best=-1,bestgain=0,bestnear=0;const Point lost=belief_[unsigned(known(latest().object)-1)].last;
        for(int j=0;j<OwnK;++j)if(r.dist[j]>0&&!visited[j]){
            Point p=xy(j);int gain=0;
            // Occupancy may have changed even on old known floors. Coverage
            // is only of legitimate observations AFTER invalidation.
            for(int y=-2;y<=2;++y)for(int x=-2;x<=2;++x){Point q{p.x+x,p.y+y};int k=ix(q);if(k>=0&&!covered[k]&&could_see(p,q))++gain;}
            if(!gain)continue;
            const int near=md(p,lost);
            if(best<0||r.dist[j]<r.dist[best]||(r.dist[j]==r.dist[best]&&(near<bestnear||(near==bestnear&&gain>bestgain)))){
                best=j;bestgain=gain;bestnear=near;
            }
        }
        if(best<0)return wait(2);
        return {align(current_.dir,r.first[best],Action::Forward),"UNKNOWN_SEARCH",true,xy(best),true};
    }
    unsigned paid_after(unsigned ref,unsigned until)const{
        unsigned n=0;for(unsigned i=ref;i<until;++i)if(rows_[i][0]==Paid)++n;return n;
    }
    unsigned job_search_paid(const JobRecord&j)const{
        if(!j.search_start)return 0;
        return paid_after(j.search_start,j.search_end?j.search_end:j.end_ref?j.end_ref:count_);
    }
    void update_job(const Receipt&r){
        if(!jobs_n_||latest().result!=JobResult::ACTIVE)return;auto& j=latest();
        if(!r.accepted){(void)stop(r.code==Code::Resource?JobResult::RESOURCE:r.code==Code::Stopped?JobResult::STOPPED:JobResult::REFUSED);return;}
        clear_wait(j);
        if(r.request.action==Action::Stop){(void)stop(JobResult::STOPPED);return;}
        if(r.picked_id){
            if(r.picked_id!=j.object){(void)stop(JobResult::SAFE_REFUSAL);return;}
            j.pick_ref=count_;if(j.search_start&&!j.search_end)j.search_end=count_;
            if(j.kind==Kind::FIND){j.effect_ref=count_;(void)stop(JobResult::COMPLETE);return;}
        }
        if(r.dropped_id){
            auto q=visible(current_,j.destination);
            if(j.kind!=Kind::RELOCATE||r.dropped_id!=j.object||!q||q->wall||q->object!=j.object||
               !mind_detail::same(mind_detail::at(current_,17),j.destination)||current_.hand){(void)stop(JobResult::SAFE_REFUSAL);return;}
            j.effect_ref=count_;(void)stop(JobResult::COMPLETE);return;
        }
        if(r.request.action==Action::Pick&&!j.revise){(void)stop(JobResult::STALE_FAILED);return;}
        // Accepted no-effect is a true paid event, not a reason to retry
        // indefinitely. Wait for a genuinely new own observation.
        if((r.request.action==Action::Forward&&!r.moved)||(r.request.action==Action::Pick&&!r.picked)||
           (r.request.action==Action::Drop&&!r.dropped))(void)wait(1);
    }
    bool grant_ready(U id)const{
        int k=known(id);return k>0&&belief_[unsigned(k-1)].first_ref&&!current_.hand&&!current_.stopped&&!current_.refused&&current_.reserve>0;
    }
    unsigned empty_site_reference(Point site)const{
        using namespace mind_detail;int k=ix(site);if(k<0||map_[k]<2||station_[k])return 0;
        for(unsigned r=count_;r>0;--r){
            auto c=visible(observation_at(r),site);if(c&&c->wall==0&&!c->station&&!c->object&&!c->peer)return r;
        }
        return 0;
    }
    bool current_fulfilled(const JobRecord&j)const{
        if(j.kind!=Kind::RELOCATE||current_.hand)return false;
        auto c=visible(current_,j.destination);return c&&c->wall==0&&c->object==j.object;
    }
    bool contrast_candidate()const{
        if(!job_active()||latest().kind!=Kind::FIND||!latest().revise||current_.hand)return false;
        auto b=belief(latest().object);
        if(!b.last_ref||b.invalid_ref<b.last_ref||seeing(current_,latest().object))return false;
        auto old=visible(current_,b.last);return old&&old->wall==0&&!old->object;
    }
    void fix_last(){
        auto& j=latest();auto b=belief(j.object);j.revise=false;j.fixed_position=b.last;j.fixed_ref=b.last_ref;j.freeze_ref=count_;clear_wait(j);
    }

public:
    static constexpr unsigned FirstReferenceOffset=43;
    static Mind birth(const Obs&o){
        using namespace mind_detail;Mind m(o.owner,o.world);m.valid(o);ck(o.step==0&&o.reserve==64&&!o.hand&&!o.stopped&&!o.refused&&same(o.local,{}),"nonblank private birth");
        m.append(Birth,o);return m;
    }
    const Obs& current()const{return current_;}
    unsigned current_ref()const{return count_;}
    unsigned observation_count()const{return count_;}
    unsigned active_count()const{return active_;}
    std::size_t memory_bytes()const{return sizeof(Mind);}
    Belief belief(U id)const{
        int k=known(id);if(k<=0)return {};
        auto b=belief_[unsigned(k-1)];
        if(b.status==Status::INVALIDATED&&jobs_n_&&latest().revise&&latest().object==id&&latest().search_start>=b.invalid_ref)b.status=Status::UNKNOWN;
        return b;
    }
    static const char* status_name(Status s){return gnle29::status_name(s);}
    bool observe(const Obs&o){
        using namespace mind_detail;valid(o);ck(body_eq(o,current_),"active observation changed own physical state");
        if(obs_eq(o,current_))return false;
        append(Read,o);return true;
    }
    bool receipt(const Receipt&r){
        using namespace mind_detail;
        ck(r.request.owner==owner_&&r.request.world==world_&&r.request.id,"foreign private receipt");
        if(r.code==Code::Stale){
            ck(!r.accepted&&!r.fee&&!r.moved&&!r.picked&&!r.dropped&&!r.picked_id&&!r.dropped_id,"stale contains physical effect");
            // Exact GNLE27 N04 contract: not even an intent or waiting flag
            // may change. Any fresh packet attached to the denial is ignored.
            // Only a subsequent independent legal observe() can update us.
            return false;
        }
        // An exact owned replay may return an old pre-existing projection;
        // never overwrite current memory or add another paid observation.
        for(unsigned i=1;i<count_;++i){
            auto d=decode(rows_[i],owner_,world_,labels_,labels_n_);if(!d.id||d.id!=r.request.id)continue;
            auto pre=decode(rows_[i-1],owner_,world_,labels_,labels_n_).obs;
            ck(r.request.step==pre.step&&r.request.observation==obs_digest(pre)&&d.action==r.request.action&&d.code==r.code&&
               r.accepted==(d.kind==Paid)&&r.fee==d.fee&&r.moved==d.moved&&r.picked_id==d.pick&&r.dropped_id==d.drop&&obs_eq(r.next,d.obs),"different receipt under old own request ID");
            return false;
        }
        if(r.accepted){
            valid_paid(r);
            append(Paid,r.next,r.request.id,r.request.action,r.code,r.fee,r.moved,r.picked_id,r.dropped_id);
            update_job(r);return true;
        }
        ck(r.code!=Code::Paid&&unsigned(r.code)<=unsigned(Code::Illegal)&&!r.fee&&!r.moved&&!r.picked&&!r.dropped&&!r.picked_id&&!r.dropped_id,"denial contains physical effect");
        ck(r.request.step==current_.step&&r.request.observation==obs_digest(current_),"denial not from own outstanding observation");
        if(r.code==Code::Resource){
            ck(r.next.owner==owner_&&r.next.world==world_,"missing own actual resource guard");valid(r.next);
            ck(same_own_pose(current_,r.next)&&r.next.refused,"resource refusal changed own physical state");
            // Resource admission was bound to the current own projection:
            // the only change is our actual irreversible refusal flag.
            Obs expected=current_;expected.refused=true;
            ck(obs_eq(expected,r.next),"resource receipt contains unauthorised observation change");
            if(!obs_eq(current_,r.next)){append(Reject,r.next,r.request.id,r.request.action,r.code);update_job(r);return true;}
        }
        return false;
    }
    bool begin_relocate(U object,Point destination){
        if(jobs_n_||!grant_ready(object))return false;
        unsigned found=empty_site_reference(destination);if(!found)return false;
        auto& j=jobs_[jobs_n_++];j.kind=Kind::RELOCATE;j.result=JobResult::ACTIVE;j.object=object;j.destination=destination;
        j.object_ref=belief_[unsigned(known(object)-1)].last_ref;j.destination_ref=found;j.start_ref=count_;
        if(current_fulfilled(j)){j.effect_ref=count_;(void)stop(JobResult::ALREADY_SATISFIED);}
        return true;
    }
    bool begin_find(U object){
        if(jobs_n_!=1||!success(jobs_[0].result)||!jobs_[0].end_ref||object==jobs_[0].object||!grant_ready(object))return false;
        auto& j=jobs_[jobs_n_++];j.kind=Kind::FIND;j.result=JobResult::ACTIVE;j.object=object;
        j.object_ref=belief_[unsigned(known(object)-1)].last_ref;j.start_ref=count_;return true;
    }
    unsigned job_count()const{return jobs_n_;}
    unsigned job_id()const{return jobs_n_;}
    const JobRecord& job(unsigned id)const{mind_detail::ck(id>=1&&id<=2,"invalid private demand number");return jobs_[id-1];}
    bool job_active()const{return jobs_n_&&latest().result==JobResult::ACTIVE;}
    bool job_done()const{return jobs_n_&&latest().result!=JobResult::ACTIVE;}
    bool job_success()const{return jobs_n_&&success(latest().result);}
    bool job_waiting()const{return job_active()&&latest().wait_code;}
    U job_object()const{return jobs_n_?latest().object:0;}
    Point job_destination()const{return jobs_n_?latest().destination:Point{};}
    Kind job_kind()const{return jobs_n_?latest().kind:Kind::NONE;}
    const char* job_reason()const{return !jobs_n_?"NONE":job_waiting()?wait_name(latest().wait_code):job_result_name(latest().result);}
    unsigned search_paid()const{return jobs_n_?job_search_paid(latest()):0;}
    unsigned search_units()const{return search_paid()+unsigned(comm_.ask_accepted);}
    const Communication& communication()const{return comm_;}
    std::size_t communication_bytes()const{return sizeof(Communication);}
    const Clue& clue()const{return comm_.clue;}
    bool can_ask()const{
        if(!job_active()||jobs_n_!=2||latest().kind!=Kind::FIND||!latest().revise||
           comm_.attempted||current_.hand||!sender_live(current_)||search_paid()+1>=12||
           count_>=Limit||!peer_anchor(current_)||seeing(current_,latest().object))return false;
        const auto b=belief(latest().object);
        return b.last_ref&&(b.status==Status::INVALIDATED||b.status==Status::UNKNOWN);
    }
    std::optional<Message> make_ask(U contact)const{
        if(!contact||!can_ask())return {};
        return Message{MessageKind::ASK_LOCATION,contact,latest().object,0,0,false};
    }
    bool accept_ask(const MessageReceipt&r){
        if(!admitted(r)||!ask_shape(r.packet)||!can_ask()||!latest().search_start||r.packet.token!=latest().object)return false;
        comm_.attempted=comm_.ask_accepted=true;comm_.ask_contact=r.packet.contact;
        comm_.ask_token=r.packet.token;comm_.ask_ref=count_;comm_.clue.state=ClueState::AWAITING;
        clear_wait(latest()); // own search intent was established by next(), not this message
        return true;
    }
    bool deny_ask(const MessageReceipt&r){
        if(r.accepted||(r.code!=MessageCode::NoContact&&r.code!=MessageCode::Expired)||!can_ask()||!latest().search_start)return false;
        if(r.packet.token&&r.packet.token!=latest().object)return false;
        comm_.attempted=true;comm_.ask_token=latest().object;comm_.ask_ref=count_;
        comm_.clue.state=ClueState::NO_CONTACT;comm_.clue.ref=count_;
        return true;
    }
    bool receive_ask(const MessageReceipt&r){
        if(!admitted(r)||!ask_shape(r.packet)||comm_.inbound||!sender_live(current_)||!peer_anchor(current_))return false;
        comm_.inbound=true;comm_.inbound_contact=r.packet.contact;comm_.inbound_token=r.packet.token;
        comm_.inbound_ref=count_;return true;
    }
    std::optional<Message> report()const{
        if(!comm_.inbound||comm_.report_sent||comm_.inbound_expired||!sender_live(current_)||!peer_anchor(current_))return {};
        return own_report(comm_.inbound_contact,comm_.inbound_token,count_).first;
    }
    bool accept_report(const MessageReceipt&r,bool ablated=false){
        if(!admitted(r)||!response_shape(r.packet)||!comm_.inbound||comm_.report_sent||comm_.inbound_expired||
           !sender_live(current_)||!peer_anchor(current_))return false;
        const auto own=own_report(comm_.inbound_contact,comm_.inbound_token,count_);
        const auto want=ablated?Message{MessageKind::UNKNOWN,own.first.contact,own.first.token,0,0,false}:own.first;
        if((ablated&&own.first.kind!=MessageKind::REPORT_PLACEMENT)||!same_message(want,r.packet))return false;
        comm_.report_sent=true;comm_.report_ablated=ablated;comm_.report_ref=count_;
        comm_.report_evidence=own.second;comm_.sent_kind=r.packet.kind;comm_.sent_delta={r.packet.dx,r.packet.dy};
        return true;
    }
    bool receive(const MessageReceipt&r){
        if(!admitted(r)||!response_shape(r.packet)||!comm_.ask_accepted||comm_.response_received||
           comm_.clue.state!=ClueState::AWAITING||jobs_n_!=2||latest().object!=comm_.ask_token||
           r.packet.contact!=comm_.ask_contact||r.packet.token!=comm_.ask_token||!sender_live(current_))return false;
        const auto anchor=peer_anchor(current_);if(!anchor)return false;
        comm_.response_received=true;comm_.receive_ref=count_;comm_.receive_anchor=*anchor;comm_.received_kind=r.packet.kind;
        comm_.received_delta={r.packet.dx,r.packet.dy};if(job_active())clear_wait(latest());
        if(r.packet.kind==MessageKind::UNKNOWN){comm_.clue.state=ClueState::UNKNOWN;comm_.clue.ref=count_;return true;}
        comm_.clue.candidate={anchor->x+r.packet.dx,anchor->y+r.packet.dy};
        comm_.clue.state=ClueState::UNVERIFIED_CLUE;return true;
    }
    bool expire(const MessageReceipt&r){
        if(r.accepted||r.code!=MessageCode::Expired||!ask_shape(r.packet))return false;
        if(comm_.ask_accepted&&!comm_.response_received&&comm_.clue.state==ClueState::AWAITING&&
           r.packet.contact==comm_.ask_contact&&r.packet.token==comm_.ask_token){
            comm_.clue.state=ClueState::EXPIRED;comm_.clue.ref=count_;if(job_active())clear_wait(latest());return true;
        }
        if(comm_.inbound&&!comm_.report_sent&&!comm_.inbound_expired&&
           r.packet.contact==comm_.inbound_contact&&r.packet.token==comm_.inbound_token){
            comm_.inbound_expired=true;comm_.report_ref=count_;return true;
        }
        return false;
    }
    bool content_choice_differs(const MessageReceipt&actualReport)const{
        if(!admitted(actualReport)||actualReport.packet.kind!=MessageKind::REPORT_PLACEMENT)return false;
        Mind direct=*this,unknown=*this;
        auto hypothetical=actualReport;hypothetical.packet.kind=MessageKind::UNKNOWN;
        hypothetical.packet.dx=hypothetical.packet.dy=0;hypothetical.packet.historical=false;
        // Pure own-private decision comparison only. No transport call,
        // physical request, receipt history, world access or actual event.
        if(!direct.receive(actualReport)||!unknown.receive(hypothetical))return false;
        auto a=direct.next(false),b=unknown.next(false);
        return a.action&&b.action&&*a.action!=*b.action;
    }
    bool seek_done()const{return job_done();}bool seek_success()const{return job_success();}
    const char* seek_reason()const{return job_reason();}
    bool contrast_ready()const{
        if(!contrast_candidate())return false;
        // Two pure choices on copies of ONLY the same private actor state.
        // Never submit, obtain new sight, copy a world, or choose by later
        // physical outcome. Both proposals must exist and truly differ.
        Mind normal=*this,fixed=*this;auto a=normal.next();fixed.fix_last();auto b=fixed.next();
        return a.action&&b.action&&*a.action!=*b.action;
    }
    bool freeze_stale(){if(!contrast_ready())return false;fix_last();return true;}
    Decision next_impl(bool communication,bool orientation){
        using namespace mind_detail;
        if(!job_active())return {{},job_reason(),false,{},searching()};
        auto& j=latest();
        if(current_.refused)return stop(JobResult::REFUSED);
        if(current_.stopped||current_.step>=128)return stop(JobResult::STOPPED);
        if(!current_.reserve)return stop(JobResult::NO_RESERVE);
        if(communication&&can_ask()){
            // The existing own transition to search intent happens at the
            // actor decision, before the communication authority accepts or
            // denies it. Neither message can revise actual private belief.
            if(!j.search_start)j.search_start=count_;
            return {{},"ASK_LOCATION",false,{},true,true};
        }
        if(comm_.clue.state==ClueState::AWAITING&&!seeing(current_,j.object))return {{},"AWAITING_RESPONSE",false,{},true,false};
        if(job_waiting()){
            if(j.wait_ref==count_)return {{},wait_name(j.wait_code),false,{},searching()};
            clear_wait(j); // actual distinct own observation has arrived
        }
        if(current_.hand){
            if(j.kind!=Kind::RELOCATE||current_.hand!=j.object)return stop(JobResult::SAFE_REFUSAL);
            const auto dest=visible(current_,j.destination);
            if(dest&&(dest->object||dest->peer))return wait(1);
            return approach(j.destination,false,true);
        }
        if(current_fulfilled(j)){
            j.effect_ref=count_;return stop(JobResult::ALREADY_SATISFIED);
        }
        auto b=belief(j.object);
        if(!j.revise){
            if(searching()&&search_units()>=12){finish_clue(ClueState::LIMIT);return stop(JobResult::SEARCH_LIMIT);}
            return approach(j.fixed_position,true);
        }
        if((b.status==Status::INVALIDATED||b.status==Status::UNKNOWN)&&!j.search_start)j.search_start=count_;
        if(searching()&&search_units()>=12){finish_clue(ClueState::LIMIT);return stop(JobResult::SEARCH_LIMIT);}
        if(b.status==Status::VISIBLE){
            finish_clue(ClueState::OWN_PRIOR_FALLBACK); // exact old own-information precedence
            const auto actual=seeing(current_,j.object);
            if(jobs_n_==2&&j.kind==Kind::FIND&&!current_.hand&&search_units()<12&&
               actual&&same(*actual,b.last)){
                // An initially visible FIND can have no latched search.
                // Screen temporary feasibility against the existing 12-unit
                // scale without starting a search or changing its payment.
                // Read-only old first on the same own state, sharing the
                // original BFS stance rule; no full Mind copy or mutation.
                // No world, peer intent, or future input.
                const auto original=legacy_visible_first(*actual);
                const auto p=complete_route(current_,map_,*actual,j.object,int(12-search_units()),original);
                PlanningTelemetry t;
                t.eligible=true;t.candidate=p.candidate;t.fits=p.fits;
                t.original_shortest=p.original_shortest;t.peer_at_target=p.peer_at_target;
                t.steps=p.steps;t.fee=p.fee;t.original_shortest_fee=p.original_shortest_fee;
                t.original_steps=p.original_steps;t.original_fee=p.original_fee;
                t.old_first=original;t.new_first=p.first;
                if(orientation&&p.fits&&p.first){
                    t.used=true;t.changed=p.first!=original;
                    if(t.changed){
                        Decision d{p.first,*p.first==Action::Pick?"VISIBLE_PICK":"VISIBLE_ORIENTED_ROUTE",true,*actual,searching(),false};
                        d.planning=t;return d;
                    }
                }
                // Old arm, same first, or no legal affordable complete route:
                // invoke the real old choice exactly, including old waits.
                auto d=approach(*actual,false);ck(d.action==original,"read-only old first must equal actual fallback");d.planning=t;return d;
            }
            return approach(b.last,false);
        }
        if(auto clue=clue_step())return *clue;
        if(b.status==Status::LAST_SEEN)return approach(b.last,false);
        return search();
    }
    Decision next(bool communication=false,bool orientation=false){
        auto d=next_impl(communication,orientation);
        if(!d.planning.eligible)d.planning.old_first=d.action;
        return d;
    }
    static constexpr unsigned CommunicationBytes=74;
private:
    static void write_communication(mind_detail::Writer&w,const Communication&c){
        using namespace mind_detail;const auto start=w.b.size();
        for(bool f:{c.attempted,c.ask_accepted,c.response_received,c.inbound,c.report_sent,c.report_ablated,c.inbound_expired})w.u(f,1);
        for(auto id:{c.ask_contact,c.ask_token,c.inbound_contact,c.inbound_token})w.u(id,8);
        for(auto ref:{c.ask_ref,c.receive_ref,c.inbound_ref,c.report_ref,c.report_evidence})w.u(ref,4);
        w.u(unsigned(c.received_kind),1);w.u(unsigned(c.sent_kind),1);
        auto point=[&](Point p){ck(p.x>=-32&&p.x<=32&&p.y>=-32&&p.y<=32,"private communication point range");w.u(unsigned(p.x+32),1);w.u(unsigned(p.y+32),1);};
        point(c.received_delta);point(c.receive_anchor);point(c.sent_delta);
        w.u(unsigned(c.clue.state),1);point(c.clue.candidate);w.u(c.clue.ref,4);
        ck(w.b.size()==start+CommunicationBytes,"private communication tail length");
    }
    static Communication read_communication(mind_detail::Reader&r){
        using namespace mind_detail;Communication c;
        for(bool*f:{&c.attempted,&c.ask_accepted,&c.response_received,&c.inbound,&c.report_sent,&c.report_ablated,&c.inbound_expired})*f=r.flag();
        for(auto*id:{&c.ask_contact,&c.ask_token,&c.inbound_contact,&c.inbound_token})*id=r.u(8);
        for(auto*ref:{&c.ask_ref,&c.receive_ref,&c.inbound_ref,&c.report_ref,&c.report_evidence})*ref=unsigned(r.u(4));
        auto k=r.u(1),l=r.u(1);ck(k<=unsigned(MessageKind::UNKNOWN)&&l<=unsigned(MessageKind::UNKNOWN),"unknown communication kind");
        c.received_kind=MessageKind(k);c.sent_kind=MessageKind(l);
        auto point=[&](){Point p{int(r.u(1))-32,int(r.u(1))-32};ck(p.x>=-32&&p.x<=32&&p.y>=-32&&p.y<=32,"invalid private communication point");return p;};
        c.received_delta=point();c.receive_anchor=point();c.sent_delta=point();
        auto q=r.u(1);ck(q<=unsigned(ClueState::OWN_PRIOR_FALLBACK),"unknown clue state");c.clue.state=ClueState(q);
        c.clue.candidate=point();c.clue.ref=unsigned(r.u(4));return c;
    }
    void validate_communication(const Communication&c,bool ask_ok)const{
        using namespace mind_detail;
        for(auto ref:{c.ask_ref,c.receive_ref,c.inbound_ref,c.report_ref,c.report_evidence,c.clue.ref})ck(ref<=count_,"private communication references future evidence");
        ck(bool(c.attempted)==bool(c.ask_ref)&&c.ask_accepted<=c.attempted&&c.response_received<=c.ask_accepted,
           "invalid one-ask lifetime");
        if(!c.attempted){
            ck(!c.ask_token&&!c.ask_contact&&!c.receive_ref&&!c.clue.ref&&c.clue.state==ClueState::NONE,"ungiven ask contains state");
        }else{
            ck(jobs_n_==2&&jobs_[1].kind==Kind::FIND&&jobs_[1].object==c.ask_token&&ask_ok&&
               c.ask_ref>=jobs_[1].start_ref&&(!jobs_[1].end_ref||c.ask_ref<=jobs_[1].end_ref),"ask is not bound to actual own unresolved second job");
            const auto& j=jobs_[1];
            if(c.ask_accepted)ck(c.ask_contact&&j.search_start&&j.search_start<=c.ask_ref&&
              paid_after(j.search_start,c.ask_ref)+1<12&&job_search_paid(j)+1<=12,"ASK extended original search budget");
            else ck(!c.ask_contact&&c.clue.state==ClueState::NO_CONTACT&&c.clue.ref==c.ask_ref,"unadmitted ask manufactured response");
        }
        if(!c.response_received){
            ck(!c.receive_ref&&c.received_kind==MessageKind::UNKNOWN&&same(c.received_delta,{})&&
               same(c.receive_anchor,{})&&same(c.clue.candidate,{}),"undelivered message has private clue data");
            if(c.ask_accepted)ck((c.clue.state==ClueState::AWAITING&&!c.clue.ref)||
               (c.clue.state==ClueState::EXPIRED&&c.clue.ref>=c.ask_ref),"unreceived ASK has false clue outcome");
        }else{
            ck(c.receive_ref&&c.receive_ref>=c.ask_ref,"response before admitted ASK");
            auto o=observation_at(c.receive_ref);auto anchor=peer_anchor(o);
            ck(sender_live(o)&&anchor&&same(*anchor,c.receive_anchor),"no own legitimate receiver contact anchor");
            Message packet{c.received_kind,c.ask_contact,c.ask_token,c.received_delta.x,c.received_delta.y,c.received_kind==MessageKind::REPORT_PLACEMENT};
            ck(response_shape(packet),"invalid received message shape");
            if(c.received_kind==MessageKind::UNKNOWN){
                ck(c.clue.state==ClueState::UNKNOWN&&c.clue.ref==c.receive_ref&&same(c.clue.candidate,{}),"UNKNOWN fabricated placement");
            }else{
                ck(same(c.clue.candidate,{anchor->x+packet.dx,anchor->y+packet.dy}),"claimed clue not derived from own contact-relative anchor");
                const auto state=c.clue.state;
                ck(state==ClueState::UNVERIFIED_CLUE||state==ClueState::VERIFIED||state==ClueState::REFUTED||
                   state==ClueState::NO_ROUTE||state==ClueState::LIMIT||state==ClueState::OWN_PRIOR_FALLBACK,"invalid report clue state");
                if(state==ClueState::UNVERIFIED_CLUE)ck(!c.clue.ref,"unverified clue claims own confirmation");
                else ck(c.clue.ref>=c.receive_ref,"clue outcome before receipt");
                const unsigned through=c.clue.ref?c.clue.ref:count_;
                ClueState first=ClueState::UNVERIFIED_CLUE;unsigned first_ref=0;
                for(unsigned ref=c.receive_ref+1;ref<=through;++ref){
                    auto got=clue_evidence(observation_at(ref),c.clue.candidate,c.ask_token);
                    if(got!=ClueState::UNVERIFIED_CLUE){first=got;first_ref=ref;break;}
                }
                if(state==ClueState::VERIFIED||state==ClueState::REFUTED)ck(c.clue.ref>c.receive_ref&&first==state&&first_ref==c.clue.ref,"clue outcome lacks subsequent actual own sight");
                else ck(!first_ref,"contradicted clue retained as unverified or fallback");
                if(state==ClueState::OWN_PRIOR_FALLBACK){
                    const auto o=observation_at(c.clue.ref);
                    ck(seeing(o,c.ask_token)||(c.clue.ref==c.receive_ref&&visible(o,c.clue.candidate)),
                       "prior own fallback lacks own sight");
                }
            }
        }
        ck(c.report_sent<=c.inbound&&c.inbound_expired<=c.inbound&&!(c.report_sent&&c.inbound_expired)&&c.report_ablated<=c.report_sent,
           "invalid one-response lifetime");
        if(!c.inbound)ck(!c.inbound_ref&&!c.inbound_contact&&!c.inbound_token,"ungiven incoming ASK contains data");
        else{
            ck(c.inbound_ref&&c.inbound_contact&&c.inbound_token,"unbound incoming ASK");
            const auto o=observation_at(c.inbound_ref);ck(sender_live(o)&&peer_anchor(o),"incoming ASK lacks own actual peer contact");
            ck(!c.ask_accepted||c.inbound_contact!=c.ask_contact,"one contact given two private directions");
        }
        if(!c.report_sent){
            ck(!c.report_evidence&&!c.report_ablated&&c.sent_kind==MessageKind::UNKNOWN&&same(c.sent_delta,{}),"unemitted report claims own evidence");
            ck(c.inbound_expired?(c.report_ref>=c.inbound_ref):!c.report_ref,"invalid incoming ASK expiration");
        }else{
            ck(c.report_ref>=c.inbound_ref,"response before incoming ASK");
            const auto o=observation_at(c.report_ref);ck(sender_live(o)&&peer_anchor(o),"emitted report lacks own actual peer contact");
            const auto own=own_report(c.inbound_contact,c.inbound_token,c.report_ref);
            const auto want=c.report_ablated?Message{MessageKind::UNKNOWN,own.first.contact,own.first.token,0,0,false}:own.first;
            ck(c.report_evidence==own.second&&(!c.report_ablated||own.first.kind==MessageKind::REPORT_PLACEMENT)&&
               c.sent_kind==want.kind&&same(c.sent_delta,{want.dx,want.dy}),"emitted report lacks actual unrefuted own Drop provenance");
        }
    }
public:
    Bytes save()const{
        using namespace mind_detail;Writer w;
        w.u(Magic,4);w.u(1,1);w.u(owner_,8);w.u(world_,8);w.u(labels_n_,1);for(auto id:labels_)w.u(id,8);
        w.u(active_,1);w.u(count_,4);
        ck(w.b.size()==FirstReferenceOffset,"private reference header offset");
        for(const auto& b:belief_)for(unsigned n:{b.first_ref,b.last_ref,b.invalid_ref,b.empty_ref})w.u(n,4);
        w.u(jobs_n_,1);
        for(const auto& j:jobs_){
            w.u(unsigned(j.kind),1);w.u(unsigned(j.result),1);w.u(j.object,8);
            w.u(unsigned(j.destination.x+OwnR),1);w.u(unsigned(j.destination.y+OwnR),1);
            for(unsigned ref:{j.object_ref,j.destination_ref,j.start_ref,j.end_ref,j.pick_ref,j.effect_ref,j.search_start,j.search_end,j.freeze_ref,j.fixed_ref,j.wait_ref})w.u(ref,4);
            w.u(unsigned(j.fixed_position.x+OwnR),1);w.u(unsigned(j.fixed_position.y+OwnR),1);w.u(j.revise,1);w.u(j.wait_code,1);
        }
        ck(w.b.size()==196,"private demand header size");
        for(unsigned i=0;i<count_;++i)w.b.insert(w.b.end(),rows_[i].begin(),rows_[i].end());
        write_communication(w,comm_);
        w.u(checksum(w.b),8);ck(w.b.size()<=32768,"private observation wire cap");return w.b;
    }
    static Mind restore(const Bytes& bytes,U owner,U world){
        using namespace mind_detail;ck(bytes.size()>=204+CommunicationBytes&&bytes.size()<=32768,"private observation envelope");
        Reader r{bytes};ck(r.u(4)==Magic&&r.u(1)==1&&r.u(8)==owner&&r.u(8)==world,"foreign private observation identity");
        unsigned n=unsigned(r.u(1));std::array<U,2> labels{{r.u(8),r.u(8)}};
        ck(n<=2&&(n>=1?labels[0]!=0:labels[0]==0)&&(n==2?labels[1]!=0&&labels[1]!=labels[0]:labels[1]==0),"invalid local token dictionary");
        unsigned active=unsigned(r.u(1)),count=unsigned(r.u(4));ck(active<=ActiveLimit&&count>0&&count<=Limit&&r.i==FirstReferenceOffset,"private observation count");
        std::array<std::array<unsigned,4>,2> refs{};for(auto& b:refs)for(auto& x:b)x=unsigned(r.u(4));
        unsigned nj=unsigned(r.u(1));ck(nj<=2,"too many private demand grants");
        std::array<JobRecord,2> jobs{};
        for(auto& j:jobs){
            auto k=r.u(1),w=r.u(1);ck(k<=unsigned(Kind::FIND)&&w<=unsigned(JobResult::REFUSED),"invalid private demand enum");
            j.kind=Kind(k);j.result=JobResult(w);j.object=r.u(8);j.destination={int(r.u(1))-OwnR,int(r.u(1))-OwnR};
            for(unsigned* ref:{&j.object_ref,&j.destination_ref,&j.start_ref,&j.end_ref,&j.pick_ref,&j.effect_ref,&j.search_start,&j.search_end,&j.freeze_ref,&j.fixed_ref,&j.wait_ref}){
                *ref=unsigned(r.u(4));ck(*ref<=count,"private demand reference out of historical range");
            }
            j.fixed_position={int(r.u(1))-OwnR,int(r.u(1))-OwnR};j.revise=r.flag();j.wait_code=std::uint8_t(r.u(1));
            ck(inside(j.destination)&&inside(j.fixed_position)&&j.wait_code<=2,"invalid private demand coordinates or wait");
        }
        ck(r.i==196,"private demand header exact");
        ck(bytes.size()==204+RecordSize*count+CommunicationBytes,"private communication envelope size");
        Reader cr{bytes};cr.i=196+RecordSize*count;const auto co=read_communication(cr);
        ck(cr.i+8==bytes.size(),"private communication tail offset");
        std::optional<Mind> m;std::array<bool,2> search_ok{},freeze_ok{},grant_ok{};bool ask_ok=false;
        for(unsigned i=0;i<count;++i){
            Row row{};for(auto& x:row)x=std::uint8_t(r.u(1));auto d=decode(row,owner,world,labels,n);
            if(!i){ck(d.kind==Birth&&!d.id&&!d.fee&&!d.moved&&!d.pick&&!d.drop,"invalid private birth row");m=Mind::birth(d.obs);}
            else if(d.kind==Read){
                ck(!d.id&&!d.fee&&!d.moved&&!d.pick&&!d.drop&&m->observe(d.obs),"invalid active observation row");
            }else{
                ck((d.kind==Paid||d.kind==Reject)&&d.id&&d.code!=Code::Stale,"stale or invalid actual own history");
                Receipt receipt{};receipt.request.owner=owner;receipt.request.world=world;receipt.request.id=d.id;receipt.request.step=m->current_.step;
                receipt.request.observation=obs_digest(m->current_);receipt.request.action=d.action;receipt.code=d.code;receipt.accepted=d.kind==Paid;
                receipt.fee=d.fee;receipt.moved=d.moved;receipt.picked=bool(d.pick);receipt.dropped=bool(d.drop);receipt.picked_id=d.pick;receipt.dropped_id=d.drop;receipt.next=d.obs;
                // Pure private historical decoding, no authority or physical replay.
                ck(m->receipt(receipt),"duplicated or invalid own receipt row");
            }
            ck(m->rows_[i]==row&&m->count_==i+1,"noncanonical private historical observation");
            if(i+1==co.ask_ref){
                const auto b=m->belief(co.ask_token);
                ask_ok=bool(b.last_ref&&(b.status==Status::INVALIDATED||b.status==Status::UNKNOWN)&&
                    !d.obs.hand&&m->sender_live(d.obs)&&m->peer_anchor(d.obs)&&!m->seeing(d.obs,co.ask_token));
            }
            for(unsigned k=0;k<nj;++k){
                const auto& j=jobs[k];int lab=m->known(j.object);if(lab<=0)continue;const auto& b=m->belief_[unsigned(lab-1)];
                if(i+1==j.start_ref)grant_ok[k]=m->grant_ready(j.object)&&b.last_ref==j.object_ref&&
                    (j.kind==Kind::FIND||m->empty_site_reference(j.destination)==j.destination_ref);
                if(i+1==j.search_start)search_ok[k]=b.status==Status::INVALIDATED||b.status==Status::UNKNOWN;
                if(i+1==j.freeze_ref){auto v=m->visible(d.obs,b.last);freeze_ok[k]=b.last_ref==j.fixed_ref&&j.fixed_ref&&b.invalid_ref>=b.last_ref&&
                    same(b.last,j.fixed_position)&&v&&v->wall==0&&!v->object&&!m->seeing(d.obs,j.object);}
            }
        }
        r.i=cr.i;auto sum=r.u(8);ck(r.i==bytes.size()&&sum==checksum(Bytes(bytes.begin(),bytes.end()-8)),"private observation checksum");
        ck(m&&m->labels_n_==n&&m->labels_==labels&&m->active_==active,"private actual observation lineage mismatch");
        for(unsigned i=0;i<2;++i){const auto& b=m->belief_[i];ck(refs[i]==std::array<unsigned,4>{{b.first_ref,b.last_ref,b.invalid_ref,b.empty_ref}},"private evidence reference not derived from actual own observations");}
        for(unsigned k=0;k<2;++k){
            const auto& j=jobs[k];
            if(k>=nj){
                ck(j.kind==Kind::NONE&&j.result==JobResult::NONE&&!j.object&&same(j.destination,{})&&same(j.fixed_position,{})&&
                   !j.object_ref&&!j.destination_ref&&!j.start_ref&&!j.end_ref&&!j.pick_ref&&!j.effect_ref&&!j.search_start&&!j.search_end&&!j.freeze_ref&&!j.fixed_ref&&!j.wait_ref&&!j.wait_code&&j.revise,"ungiven private demand contains data");
                continue;
            }
            ck(j.kind==(k?Kind::FIND:Kind::RELOCATE)&&j.result!=JobResult::NONE&&j.object&&grant_ok[k]&&j.object_ref&&j.object_ref<=j.start_ref&&
               (k?(!j.destination_ref&&same(j.destination,{})&&success(jobs[0].result)&&jobs[0].end_ref<=j.start_ref&&j.object!=jobs[0].object):
                 (j.destination_ref&&j.destination_ref<=j.start_ref)),"private demand not derived from own actual grant");
            ck((j.result==JobResult::ACTIVE)==!j.end_ref&&(!j.end_ref||j.end_ref>=j.start_ref)&&
               (!j.wait_code||(!j.end_ref&&j.wait_ref>=j.start_ref))&&bool(j.wait_code)==bool(j.wait_ref),"private demand settlement/wait mismatch");
            const unsigned end=j.end_ref?j.end_ref:count;
            ck(!j.search_start||(search_ok[k]&&j.search_start>=j.start_ref&&j.search_start<=end),"unknown search without own historical evidence");
            ck(!j.search_end||(j.search_start&&j.search_end>j.search_start&&j.search_end<=end&&j.search_end==j.pick_ref),"unbound search end");
            ck(m->job_search_paid(j)+unsigned(k==1&&co.ask_accepted)<=12,"private paid plus ASK search cap");
            ck(j.revise?(!j.freeze_ref&&!j.fixed_ref&&same(j.fixed_position,{})):
               (j.kind==Kind::FIND&&freeze_ok[k]&&j.freeze_ref>=j.start_ref&&j.freeze_ref<=end),"fixed stale decision without actual local negative evidence");
            unsigned pick=0,drop=0,fixed_attempts=0;
            for(unsigned i=j.start_ref;i<end;++i){
                auto d=decode(m->rows_[i],owner,world,labels,n);if(d.kind!=Paid)continue;
                if(!j.revise&&i+1>j.freeze_ref&&d.action==Action::Pick)++fixed_attempts;
                if(d.pick){ck(d.pick==j.object&&!pick,"ungranted private pick");pick=i+1;}
                if(d.drop){ck(j.kind==Kind::RELOCATE&&d.drop==j.object&&pick&&!drop&&same(at(d.obs,17),j.destination),"ungranted private drop");drop=i+1;}
            }
            ck(pick==j.pick_ref&&fixed_attempts<=1,"private actual hand evidence differs from obligation");
            if(j.result==JobResult::COMPLETE)ck(j.kind==Kind::FIND?(pick&&j.effect_ref==pick&&j.end_ref==pick):(pick&&drop&&j.effect_ref==drop&&j.end_ref==drop),"false paid demand completion");
            else if(j.result==JobResult::ALREADY_SATISFIED){
                auto o=m->observation_at(j.end_ref);auto c=m->visible(o,j.destination);
                ck(j.kind==Kind::RELOCATE&&!o.hand&&c&&c->wall==0&&c->object==j.object&&j.effect_ref==j.end_ref,"false already-satisfied observation");
            }else ck(!j.effect_ref,"unfulfilled demand has fabricated completion evidence");
        }
        m->jobs_=jobs;m->jobs_n_=nj;m->validate_communication(co,ask_ok);m->comm_=co;
        ck(m->save()==bytes,"noncanonical private observation snapshot");return std::move(*m);
    }

};
static_assert(sizeof(Mind)<=64*1024,"bounded private memory");
} // namespace gnle29
