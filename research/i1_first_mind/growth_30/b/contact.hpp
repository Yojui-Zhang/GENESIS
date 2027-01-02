#pragma once
// GNLE28B: a local, bounded contact-event authority. No physical motor,
// resource debit, hidden object lookup, private mind access, or remote relay.
#include "schedule.hpp"
#include <array>
#include <cstdint>

namespace gnle28 {
using gnle26::Point;
using gnle26::Cell;
using gnle26::Obs;
enum class MessageKind:std::uint8_t {ASK_LOCATION,REPORT_PLACEMENT,UNKNOWN};
struct Message {
    MessageKind kind=MessageKind::UNKNOWN;
    U contact=0,token=0;
    int dx=0,dy=0;
    bool historical=false;
};
inline bool operator==(const Message&a,const Message&b){
    return a.kind==b.kind&&a.contact==b.contact&&a.token==b.token&&a.dx==b.dx&&a.dy==b.dy&&a.historical==b.historical;
}
enum class MessageCode:std::uint8_t {Accepted,NoContact,Expired,Duplicate,Conflict,Wrong,Limit,NoPending,Invalid};
struct MessageReceipt {
    MessageCode code=MessageCode::Invalid;
    bool accepted=false;
    Message packet{};
};
// Evaluator-only admission context, bound to ONE actual live world instance.
// The packets are the respective actors' actually received current views.
// Neither packet is disclosed to the other actor by the contact authority.
struct ContactCut {
    unsigned opportunity;
    std::array<Obs,2> packets;
    SharedWorld& world;
    const Schedule& schedule; // evaluator-only actual alternating authority
    bool settled=true;
};
enum class ContactPhase:std::uint8_t {None,Asked,Taken,Replied,Complete,Expired,ExpiredNotified};
struct ContactRecord {
    ContactPhase phase=ContactPhase::None;
    U ask_id=0,token=0,contact=0,reply_id=0;
    unsigned ask_opportunity=0;
    std::array<Point,2> pose{};
    std::array<int,2> heading{};
    Point peer_offset{}; // slot0 -> slot1, common axes; evaluator-only
    bool ask_taken=false,response_taken=false;
    Message reply{};
};
struct ContactAudit {
    U world=0;
    std::array<U,2> owners{};
    unsigned issued=0;
    int active=-1;
    std::array<ContactRecord,2> records{}; // requester slot
};
inline Bytes message_bytes(const Message&m){
    gnle7::Writer w;w.u8(unsigned(m.kind));w.u64(m.contact);w.u64(m.token);w.i32(m.dx);w.i32(m.dy);w.boolean(m.historical);return w.bytes;
}
inline Bytes message_receipt_bytes(const MessageReceipt&r){
    gnle7::Writer w;w.u8(unsigned(r.code));w.boolean(r.accepted);w.blob(message_bytes(r.packet));return w.bytes;
}
class ContactAuthority {
    static constexpr std::uint32_t Magic=0x31433847; // G8C1
    ContactAudit a_{};
    static void ck(bool ok,const char*s){if(!ok)throw std::invalid_argument(s);}
    static bool slot(int a){return a==0||a==1;}
    static bool range(Point p,int n){return p.x>=-n&&p.x<=n&&p.y>=-n&&p.y<=n;}
    static Point sub(Point a,Point b){return {a.x-b.x,a.y-b.y};}
    static bool active(ContactPhase p){return p==ContactPhase::Asked||p==ContactPhase::Taken||p==ContactPhase::Replied;}
    static Message ask_packet(const ContactRecord&r){return {MessageKind::ASK_LOCATION,r.contact,r.token,0,0,false};}
    static MessageReceipt result(MessageCode c,Message m={}){return {c,c==MessageCode::Accepted,m};}
    static bool reply_shape(const Message&m){
        if(!m.contact||!m.token)return false;
        if(m.kind==MessageKind::UNKNOWN)return m.dx==0&&m.dy==0&&!m.historical;
        return m.kind==MessageKind::REPORT_PLACEMENT&&m.historical&&range({m.dx,m.dy},10);
    }
    static bool blank(const ContactRecord&r){
        return r.phase==ContactPhase::None&&!r.ask_id&&!r.token&&!r.contact&&!r.reply_id&&!r.ask_opportunity&&
            r.pose==std::array<Point,2>{}&&r.heading==std::array<int,2>{}&&r.peer_offset==Point{}&&
            !r.ask_taken&&!r.response_taken&&r.reply==Message{};
    }
    void validate()const{
        ck(a_.world&&a_.owners[0]&&a_.owners[1]&&a_.owners[0]!=a_.owners[1]&&a_.world!=a_.owners[0]&&a_.world!=a_.owners[1]&&a_.issued<=2,
           "invalid contact authority identity");
        unsigned issued=0;int pending=-1;std::array<bool,2> ids{};
        for(unsigned i=0;i<2;++i){
            const auto&r=a_.records[i];
            if(r.phase==ContactPhase::None){ck(blank(r),"unused contact contains records");continue;}
            ck(unsigned(r.phase)<=unsigned(ContactPhase::ExpiredNotified)&&r.ask_id&&r.token&&r.contact>=1&&r.contact<=a_.issued&&
               !ids[r.contact-1]&&r.ask_opportunity<Schedule::OpportunityCap-2&&
               range(r.pose[0],10)&&range(r.pose[1],10)&&r.heading[0]>=0&&r.heading[0]<4&&r.heading[1]>=0&&r.heading[1]<4&&
               range(r.peer_offset,2)&&r.peer_offset!=Point{},"invalid contact record/binding");
            ids[r.contact-1]=true;++issued;
            if(active(r.phase)){ck(pending<0,"two simultaneous contact leases");pending=int(i);}
            if(r.phase==ContactPhase::Asked)ck(!r.ask_taken&&!r.reply_id&&!r.response_taken,"ASK already consumed");
            if(r.phase==ContactPhase::Taken)ck(r.ask_taken&&!r.reply_id&&!r.response_taken,"ASK uptake mismatch");
            if(r.phase==ContactPhase::Replied||r.phase==ContactPhase::Complete)ck(r.ask_taken&&r.reply_id,"missing actual reply lineage");
            ck(r.response_taken==(r.phase==ContactPhase::Complete)&&
               (r.reply_id?(r.ask_taken&&reply_shape(r.reply)&&r.reply.contact==r.contact&&r.reply.token==r.token):r.reply==Message{}),"invalid reply transport evidence");
        }
        ck(issued==a_.issued&&pending==a_.active,"inconsistent contact count/active lease");
    }
    struct Proof {std::array<Point,2> pose{};std::array<int,2> heading{};Point offset{};};
    static std::optional<Point> peer_point(const Obs&o){
        constexpr int dx[4]={0,1,0,-1},dy[4]={-1,0,1,0};
        if(o.dir<0||o.dir>3)return {};
        std::optional<Point> out;int h=o.dir,g=(h+1)%4;
        for(int i=0;i<25;++i)if(o.cells[i].peer){
            if(out||o.cells[i].peer!=1||o.cells[i].wall!=0)return {};
            int f=i/5-2,r=i%5-2;
            out=Point{o.local.x+f*dx[h]+r*dx[g],o.local.y+f*dy[h]+r*dy[g]};
        }
        return out;
    }
    bool bound_cut(const ContactCut&c,int actor=-1)const{
        if(!c.settled||c.opportunity>=Schedule::OpportunityCap)return false;
        const auto z=c.schedule.audit();
        return z.world==a_.world&&z.owners==a_.owners&&z.opportunities==c.opportunity&&
            !z.cap_reached&&!z.quiescent&&(actor<0||(slot(actor)&&z.next==actor));
    }
    bool proof(const ContactCut&c,Proof&z)const{
        if(!bound_cut(c))return false;
        std::array<Obs,2> own;
        try{
            for(int i=0;i<2;++i){
                own[i]=c.world.port(a_.owners[i]).observe();
                if(own[i].owner!=a_.owners[i]||own[i].world!=a_.world||own[i].stopped||own[i].refused||own[i].reserve<=0||own[i].step>=128||
                   gnle26::observation_bytes(own[i])!=gnle26::observation_bytes(c.packets[i]))return false;
                z.pose[i]=own[i].local;z.heading[i]=own[i].dir;
            }
        }catch(const std::invalid_argument&){return false;}
        const auto p=peer_point(own[0]),q=peer_point(own[1]);if(!p||!q)return false;
        const auto x=sub(*p,own[0].local),y=sub(*q,own[1].local);
        if(x==Point{}||!range(x,2)||y!=Point{-x.x,-x.y})return false;
        z.offset=x;return true;
    }
    bool same_contact(const ContactRecord&r,const ContactCut&c)const{
        Proof z;return proof(c,z)&&z.pose==r.pose&&z.heading==r.heading&&z.offset==r.peer_offset;
    }
    void mark_expired(int requester){
        ck(slot(requester)&&active(a_.records[requester].phase)&&a_.active==requester,"no active contact to expire");
        a_.records[requester].phase=ContactPhase::Expired;a_.active=-1;validate();
    }
    MessageReceipt notify_expired(int requester){
        auto&r=a_.records[requester];ck(r.phase==ContactPhase::Expired,"no actual expiration to notify");
        r.phase=ContactPhase::ExpiredNotified;validate();return result(MessageCode::Expired,ask_packet(r));
    }
    static void wire_message(gnle7::Writer&w,const Message&m){
        w.u8(unsigned(m.kind));w.u64(m.contact);w.u64(m.token);w.i32(m.dx);w.i32(m.dy);w.boolean(m.historical);
    }
    static Message read_message(gnle7::Reader&r){
        Message m;m.kind=MessageKind(r.u8());m.contact=r.u64();m.token=r.u64();m.dx=r.i32();m.dy=r.i32();m.historical=r.boolean();return m;
    }
    static void point(gnle7::Writer&w,Point p){w.i32(p.x);w.i32(p.y);}
    static Point point(gnle7::Reader&r){return {r.i32(),r.i32()};}
    static void wire_record(gnle7::Writer&w,const ContactRecord&r){
        w.u8(unsigned(r.phase));for(U x:{r.ask_id,r.token,r.contact,r.reply_id})w.u64(x);
        w.u32(r.ask_opportunity);for(auto p:r.pose)point(w,p);for(int h:r.heading)w.u8(h);
        point(w,r.peer_offset);w.boolean(r.ask_taken);w.boolean(r.response_taken);wire_message(w,r.reply);
    }
    static ContactRecord read_record(gnle7::Reader&r){
        ContactRecord a;a.phase=ContactPhase(r.u8());a.ask_id=r.u64();a.token=r.u64();a.contact=r.u64();a.reply_id=r.u64();
        a.ask_opportunity=r.u32();for(auto&p:a.pose)p=point(r);for(int&h:a.heading)h=r.u8();
        a.peer_offset=point(r);a.ask_taken=r.boolean();a.response_taken=r.boolean();a.reply=read_message(r);return a;
    }
    ContactAuthority(U world,std::array<U,2>owners){a_.world=world;a_.owners=owners;validate();}
    struct RestoreTag{};
    ContactAuthority(RestoreTag,const Bytes&raw,U world,std::array<U,2>owners){
        ck(raw.size()==WireSize,"contact checkpoint byte cap");gnle7::Reader r(raw);
        ck(r.u32()==Magic&&r.u8()==1,"unknown contact version");
        a_.world=r.u64();for(auto&x:a_.owners)x=r.u64();ck(a_.world==world&&a_.owners==owners,"foreign contact owner/world");
        a_.issued=r.u8();a_.active=int(r.u8())-1;for(auto&x:a_.records)x=read_record(r);
        ck(r.u64()==gnle7::checksum(Bytes(raw.begin(),raw.end()-8)),"contact checksum");r.end();
        validate();ck(save()==raw,"noncanonical contact checkpoint");
    }
public:
    static constexpr std::size_t WireSize=221; // 31 header + two 91-byte records + checksum8
    ContactAuthority(const ContactAuthority&)=delete;ContactAuthority&operator=(const ContactAuthority&)=delete;
    ContactAuthority(ContactAuthority&&other)noexcept:a_(other.a_){other.a_.world=0;}
    ContactAuthority&operator=(ContactAuthority&&other)noexcept{if(this!=&other){a_=other.a_;other.a_.world=0;}return *this;}
    static ContactAuthority birth(U world,std::array<U,2>owners){return ContactAuthority(world,owners);}
    static ContactAuthority restore(const Bytes&raw,U world,std::array<U,2>owners){return ContactAuthority(RestoreTag{},raw,world,owners);}
    std::size_t bytes()const{return sizeof(ContactAuthority);}
    ContactAudit audit()const{validate();return a_;}
    bool request_pending_for(int actor)const{
        validate();return slot(actor)&&a_.active>=0&&actor==1-a_.active&&a_.records[a_.active].phase==ContactPhase::Asked;
    }
    bool response_due_for(int actor)const{
        validate();return slot(actor)&&a_.active>=0&&actor==1-a_.active&&a_.records[a_.active].phase==ContactPhase::Taken;
    }
    bool report_pending_for(int actor)const{
        validate();return slot(actor)&&(a_.records[actor].phase==ContactPhase::Replied||a_.records[actor].phase==ContactPhase::Expired);
    }
    // Read-only current geometric/contact eligibility. A rejected attempt
    // does not mint a contact or consume the actor's one actual ASK.
    bool contact_available(const ContactCut&c)const{validate();Proof p;return proof(c,p);}
    MessageReceipt ask(int actor,U request_id,U token,const ContactCut&c){
        validate();if(!slot(actor)||!request_id||!token||c.opportunity>=Schedule::OpportunityCap-2)return result(MessageCode::Invalid);
        if(!bound_cut(c,actor))return result(MessageCode::Wrong);
        auto&r=a_.records[actor];
        if(r.phase!=ContactPhase::None){
            if(r.ask_id==request_id)return result(r.token==token?MessageCode::Duplicate:MessageCode::Conflict);
            return result(MessageCode::Limit);
        }
        if(a_.active>=0)return result(MessageCode::Limit);
        Proof p;if(!proof(c,p))return result(MessageCode::NoContact);
        r.phase=ContactPhase::Asked;r.ask_id=request_id;r.token=token;r.contact=++a_.issued;r.ask_opportunity=c.opportunity;
        r.pose=p.pose;r.heading=p.heading;r.peer_offset=p.offset;a_.active=actor;validate();
        return result(MessageCode::Accepted,ask_packet(r));
    }
    MessageReceipt take_ask(int actor,const ContactCut&c){
        validate();if(!slot(actor)||!bound_cut(c,actor))return result(MessageCode::Wrong);
        int i=a_.active;if(i<0||actor!=1-i)return result(MessageCode::NoPending);
        auto&r=a_.records[i];if(r.phase==ContactPhase::Taken)return result(MessageCode::Duplicate);
        if(r.phase!=ContactPhase::Asked)return result(MessageCode::NoPending);
        if(c.opportunity<r.ask_opportunity+1)return result(MessageCode::Wrong);
        if(c.opportunity!=r.ask_opportunity+1||!same_contact(r,c)){auto m=ask_packet(r);mark_expired(i);return result(MessageCode::Expired,m);}
        r.ask_taken=true;r.phase=ContactPhase::Taken;validate();return result(MessageCode::Accepted,ask_packet(r));
    }
    MessageReceipt respond(int actor,U request_id,const Message&m,const ContactCut&c){
        validate();if(!slot(actor)||!request_id||!reply_shape(m))return result(MessageCode::Invalid);
        if(!bound_cut(c,actor))return result(MessageCode::Wrong);
        int i=1-actor;auto&r=a_.records[i];
        if(r.phase==ContactPhase::None||m.contact!=r.contact||m.token!=r.token)return result(MessageCode::Wrong);
        if(r.reply_id){if(request_id==r.reply_id)return result(m==r.reply?MessageCode::Duplicate:MessageCode::Conflict);return result(MessageCode::Limit);}
        if(r.phase==ContactPhase::Expired||r.phase==ContactPhase::ExpiredNotified)return result(MessageCode::Expired,ask_packet(r));
        if(r.phase!=ContactPhase::Taken||a_.active!=i)return result(MessageCode::NoPending);
        if(c.opportunity<r.ask_opportunity+1)return result(MessageCode::Wrong);
        if(c.opportunity!=r.ask_opportunity+1||!same_contact(r,c)){auto p=ask_packet(r);mark_expired(i);return result(MessageCode::Expired,p);}
        r.reply_id=request_id;r.reply=m;r.phase=ContactPhase::Replied;validate();return result(MessageCode::Accepted,m);
    }
    // Explicit decision not to reply, before normal motor/WAIT of responder.
    // Requester later receives its own one expiration notice, not a peer state.
    MessageReceipt decline(int actor,const ContactCut&c){
        validate();if(!slot(actor)||!bound_cut(c,actor))return result(MessageCode::Wrong);
        int i=a_.active;if(i<0||actor!=1-i)return result(MessageCode::NoPending);
        auto&r=a_.records[i];
        if(r.phase!=ContactPhase::Asked&&r.phase!=ContactPhase::Taken)return result(MessageCode::NoPending);
        if(c.opportunity<r.ask_opportunity+1)return result(MessageCode::Wrong);
        auto m=ask_packet(r);mark_expired(i);return result(MessageCode::Expired,m);
    }
    // After an actual contact break or a missed next opportunity, expiration
    // is irreversible. No remote movement reason/pose is disclosed.
    MessageReceipt expire(int actor,const ContactCut&c){
        validate();if(!slot(actor)||!bound_cut(c,actor))return result(MessageCode::Wrong);
        int i=a_.active;if(i<0)return result(MessageCode::NoPending);
        const auto&r=a_.records[i];
        const unsigned due=r.ask_opportunity+(r.phase==ContactPhase::Replied?2u:1u);
        if(c.opportunity<=due&&same_contact(r,c))return result(MessageCode::NoPending);
        auto m=ask_packet(r);mark_expired(i);
        if(actor==i&&c.opportunity>=r.ask_opportunity+2)return notify_expired(i);
        return result(MessageCode::Expired,m);
    }
    // Actual reception is on the requester's next own opportunity. The
    // physical reply never updates the recipient's Mind on the peer's turn.
    MessageReceipt take_response(int actor,const ContactCut&c){
        validate();if(!slot(actor)||!bound_cut(c,actor))return result(MessageCode::Wrong);
        auto&r=a_.records[actor];
        if(r.phase==ContactPhase::None)return result(MessageCode::NoPending);
        if(r.phase==ContactPhase::Complete||r.phase==ContactPhase::ExpiredNotified)return result(MessageCode::Duplicate);
        if(c.opportunity<r.ask_opportunity+2)return result(MessageCode::Wrong);
        if(r.phase==ContactPhase::Expired)return notify_expired(actor);
        if(r.phase!=ContactPhase::Replied||c.opportunity!=r.ask_opportunity+2||!same_contact(r,c)){
            mark_expired(actor);return notify_expired(actor);
        }
        ck(a_.active==actor,"response no matching active lease");
        r.response_taken=true;r.phase=ContactPhase::Complete;a_.active=-1;validate();return result(MessageCode::Accepted,r.reply);
    }
    Bytes save()const{
        validate();gnle7::Writer w;w.u32(Magic);w.u8(1);w.u64(a_.world);for(auto id:a_.owners)w.u64(id);
        w.u8(a_.issued);w.u8(unsigned(a_.active+1));for(const auto&r:a_.records)wire_record(w,r);
        w.u64(gnle7::checksum(w.bytes));ck(w.bytes.size()==WireSize,"contact wire layout");return w.bytes;
    }
};
static_assert(sizeof(ContactAuthority)<1024,"bounded contact administrator, no copied world/peer memory");
} // namespace gnle28
