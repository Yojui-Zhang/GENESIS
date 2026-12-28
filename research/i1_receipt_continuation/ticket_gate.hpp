// Isolated engineering candidate. The caller is a trusted, one-shot ingress.
// NOT a world/IPC authority or durable checkpoint. No external clock in Book.
#pragma once
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace receipt {
using Byte=std::uint8_t;
using Seq=std::uint16_t;
struct Ticket {
    Seq session, sequence;
    Byte slot;
};
enum Phase : Byte { Empty, Offered, Paid, Issued, Acked };
enum Reply : Byte { Value, Refused, Timeout, Cancelled };
constexpr Byte absent=2;
constexpr unsigned capacity=2;
constexpr Seq max_admissions=18;
inline void need(bool x) { if(!x) throw std::invalid_argument("receipt contract"); }
inline bool bit(int v) { return v==0 || v==1; }

// State layout: local session, next nonreused ticket (0 = exhausted), fees;
// 2 entries each [seq lo/hi, phase, source, claim-or-absent, kind, relative lease].
// Only the matched evidence leaves this transport book for the participant.
struct Grade { int source, match; }; // match == -1 means no legitimate evidence
class Book {
    std::array<Byte,20> state_{};
    Seq get(unsigned at) const {
        return Seq(unsigned(state_[at])|(unsigned(state_[at+1])<<8));
    }
    void set(unsigned at, Seq v) {
        state_[at]=Byte(v&255); state_[at+1]=Byte(v>>8);
    }
    static unsigned base(unsigned slot) { return 6+7*slot; }
    unsigned locate(Ticket t) const {
        need(t.session==get(0) && t.sequence!=0 && t.slot<capacity);
        auto k=base(t.slot);
        need(get(k)==t.sequence && state_[k+2]!=Empty);
        return k;
    }
    bool unfinished() const {
        for(unsigned j=0;j<capacity;++j) {
            auto p=state_[base(j)+2];
            if(p==Offered || p==Paid || p==Issued) return true;
        }
        return false;
    }
    void clear(unsigned at) { for(unsigned j=0;j<7;++j) state_[at+j]=0; }
public:
    explicit Book(Seq local_session) {
        need(local_session!=0);
        set(0,local_session); set(2,1);
    }
    const std::array<Byte,20>& view() const { return state_; }
    Seq paid() const { return get(4); }
    Seq next_sequence() const { return get(2); }
    Ticket open(int lease,int source) {
        // Admission freshness/eligibility is attested by the real trusted ingress.
        need(0<=lease && lease<=2 && bit(source) && !unfinished() && get(2)!=0);
        unsigned slot=0;
        while(slot<capacity && state_[base(slot)+2]!=Empty) ++slot;
        need(slot<capacity);
        auto k=base(slot);
        Seq seq=get(2);
        need(seq<=max_admissions);
        set(k,seq); state_[k+2]=Offered; state_[k+3]=Byte(source);
        state_[k+4]=absent; state_[k+5]=0; state_[k+6]=Byte(lease);
        set(2,seq==max_admissions?0:Seq(seq+1));
        return {get(0),seq,Byte(slot)};
    }
    void debit(Ticket t) {
        auto k=locate(t); need(state_[k+2]==Offered && paid()<max_admissions);
        set(4,Seq(paid()+1)); state_[k+2]=Paid;
    }
    void cancel_unpaid(Ticket t) {
        auto k=locate(t); need(state_[k+2]==Offered); clear(k);
        // No charge, but the ticket remains retired: never roll back next_sequence.
    }
    void issue(Ticket t,int source,Reply kind,int value) {
        auto k=locate(t);
        need(state_[k+2]==Paid && bit(source) && state_[k+3]==source);
        need((kind==Value && bit(value)) ||
             ((kind==Refused || kind==Timeout || kind==Cancelled) && value==-1));
        state_[k+4]=value<0?absent:Byte(value);
        state_[k+5]=Byte(kind);
        state_[k+2]=Issued; // P formed, not a claim of complete external delivery
    }
    void ack(Ticket t) {
        auto k=locate(t); need(state_[k+2]==Issued);
        state_[k+2]=Acked; // valid only after a trusted recipient actually got P
    }
    Grade finish(Ticket t,std::optional<int> own) {
        auto k=locate(t);
        need(!unfinished() && state_[k+2]==Acked && (!own || bit(*own)));
        int source=state_[k+3], grade=-1;
        if(own && state_[k+4]!=absent) grade=int(state_[k+4]==*own);
        clear(k);
        return {source,grade};
    }
};
static_assert(sizeof(Book)==20);

// Stand-in timing of a TRUSTED supervisor, not the participant's input.
// Only the authorised lease/value disposition is forwarded at actual wake.
struct Timing {
    std::int64_t opened, deadline, due;
    bool inclusive, zero_cut_sync;
    bool well_formed() const {
        return opened>=0 && deadline>=opened && due>opened;
    }
    bool within(std::int64_t at) const {
        return well_formed() && at>=opened && at<due &&
            (inclusive?at<=deadline:at<deadline);
    }
    std::optional<int> lease(std::int64_t now,bool witnessed_new_awake) const {
        if(!witnessed_new_awake || !within(now)) return std::nullopt;
        auto remaining=deadline-now;
        if(remaining>2 || (remaining==0 && (!inclusive || !zero_cut_sync))) return std::nullopt;
        return int(remaining);
    }
    bool value_at(std::int64_t query_at,std::int64_t delivery_at) const {
        return bool(lease(query_at,true)) && delivery_at>=query_at && within(delivery_at);
    }
    bool cutoff_unknown(std::int64_t query_at,std::int64_t confirmed_at,bool confirmed_no_value) const {
        // A confirmed absence at cutoff closes as unknown, not a late answer.
        return confirmed_no_value && bool(lease(query_at,true)) &&
            confirmed_at>=deadline && confirmed_at>=query_at && confirmed_at<due;
    }
    bool due_now(std::int64_t at) const { return well_formed() && at==due; }
};
} // namespace receipt
