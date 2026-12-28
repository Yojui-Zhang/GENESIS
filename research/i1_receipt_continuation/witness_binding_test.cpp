// Isolated T1 fixture. This does not implement a real ingress, clock, payment,
// authenticated receipt, world, IPC, or checkpoint. Reuse T0 Book and D4 logic.
#define main d4_original_entry
#include "../i1_private_return/d4_reader.cpp"
#undef main
#include "ticket_gate.hpp"
#include <algorithm>
#include <cstring>
#include <limits>

namespace {
namespace wire = receipt;
using Stamp = std::uint16_t;
constexpr Stamp last_stamp = 65534;
using Frame = std::array<wire::Byte,16>;
static_assert(sizeof(double)==8 && std::numeric_limits<double>::is_iec559);

void check(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
bool valid_time(std::int64_t n) { return n>=0 && n<=last_stamp; }
bool valid_window(const wire::Timing& t) {
    return t.well_formed() && valid_time(t.opened) && valid_time(t.deadline) && valid_time(t.due);
}
Frame canonical(wire::Ticket t,int source,wire::Reply kind,int hard,double p) {
    Frame f{};
    f[0]=Byte(t.session&255); f[1]=Byte(t.session>>8);
    f[2]=Byte(t.sequence&255); f[3]=Byte(t.sequence>>8); f[4]=t.slot;
    f[5]=Byte(source); f[6]=Byte(kind); f[7]=hard<0?Byte(2):Byte(hard);
    std::uint64_t bits=0;
    std::memcpy(&bits,&p,sizeof(bits));
    for(unsigned i=0;i<8;++i) f[8+i]=Byte((bits>>(8*i))&255);
    return f;
}
struct TrustedOffer {
    wire::Timing timing;
    bool consumed=false; // upstream uniqueness and actual freshness are trusted, not authenticated
};
struct Submission { wire::Ticket ticket; int source; };

// Separate transport witness, immutable timing fields after admission.
// Finite trusted fixture clock 0..65534, 2 entries; never visible to D4 choose/learn.
struct Binding {
    Stamp sequence{}, opened{}, deadline{}, due{}, admitted{}, debited{}, issued{};
    Byte flags{}, phase{};
    Frame expected{};
    wire::Timing window() const {
        return {opened,deadline,due,bool(flags&1),bool(flags&2)};
    }
};
static_assert(sizeof(Binding)==32);

class Gateway {
    wire::Book book_;
    State model_{Short};
    std::array<Binding,2> binding_{};
    Stamp clock_{}, session_{};
    Byte held_{};

    unsigned locate(wire::Ticket t) const {
        wire::need(t.session==session_ && t.slot<binding_.size() && t.sequence!=0);
        const auto& x=binding_[t.slot];
        wire::need(x.sequence==t.sequence && x.phase!=wire::Empty);
        return t.slot;
    }
    bool unfinished() const {
        for(const auto& x:binding_)
            if(x.phase==wire::Offered || x.phase==wire::Paid || x.phase==wire::Issued) return true;
        return false;
    }
    void ready() const {
        wire::need(!held_);
        // At an actual due cut, settle only the old legitimate receipt(s).
        for(const auto& x:binding_)
            wire::need(x.phase==wire::Empty || x.due!=clock_);
    }
public:
    explicit Gateway(wire::Seq s):book_(s),session_(s) {}
    std::string accepted_view() const {
        std::ostringstream o;
        for(auto b:book_.view()) o<<int(b)<<',';
        o<<snapshot(model_)<<':'<<clock_<<':'<<session_<<':'<<int(held_);
        for(const auto& x:binding_) {
            o<<':'<<x.sequence<<','<<x.opened<<','<<x.deadline<<','<<x.due
             <<','<<x.admitted<<','<<x.debited<<','<<x.issued
             <<','<<int(x.flags)<<','<<int(x.phase);
            for(auto b:x.expected) o<<','<<int(b);
        }
        return o.str();
    }
    std::string model_view() const { return snapshot(model_); }
    unsigned paid() const { return book_.paid(); }
    unsigned next_sequence() const { return book_.next_sequence(); }
    unsigned now() const { return clock_; }
    bool held() const { return held_!=0; }

    // Independent TRUSTED clock observation. A rejected packet cannot change
    // this time; equally, a genuine clock advance is not rolled back on rejection.
    void advance(std::int64_t observed) {
        wire::need(valid_time(observed) && observed>=clock_);
        clock_=Stamp(observed);
        for(const auto& x:binding_) if(x.phase!=wire::Empty) {
            if(clock_>x.due || (clock_==x.due && (x.phase!=wire::Acked || unfinished()))) held_=1;
        }
    }
    Submission admit(TrustedOffer& o,bool witnessed_awake,int coin) {
        ready();
        wire::need(valid_window(o.timing) && !o.consumed && witnessed_awake && bit(coin));
        auto lease=o.timing.lease(clock_,true);
        wire::need(bool(lease));
        auto next=*this;
        const int source=choose(model_,coin); // no timing, ticket, other source or target
        auto t=next.book_.open(*lease,source);
        auto& x=next.binding_[t.slot];
        wire::need(x.phase==wire::Empty);
        x.sequence=t.sequence; x.opened=Stamp(o.timing.opened); x.deadline=Stamp(o.timing.deadline);
        x.due=Stamp(o.timing.due); x.admitted=clock_;
        x.flags=Byte((o.timing.inclusive?1:0)|(o.timing.zero_cut_sync?2:0)); x.phase=wire::Offered;
        *this=next; o.consumed=true;
        return {t,source};
    }
    void debit(wire::Ticket t) {
        ready(); auto next=*this; auto& x=next.binding_[locate(t)];
        wire::need(x.phase==wire::Offered && clock_>=x.admitted && bool(x.window().lease(clock_,true)));
        next.book_.debit(t); x.debited=clock_; x.phase=wire::Paid; *this=next;
    }
    void cancel_unpaid(wire::Ticket t) {
        ready(); auto next=*this; auto& x=next.binding_[locate(t)];
        wire::need(x.phase==wire::Offered);
        next.book_.cancel_unpaid(t); x=Binding{}; *this=next;
    }
    Frame issue(wire::Ticket t,int source,wire::Reply kind,int value,bool confirmed_no_value=false) {
        ready(); auto next=*this; auto& x=next.binding_[locate(t)];
        wire::need(x.phase==wire::Paid);
        const auto timing=x.window();
        if(kind==wire::Timeout) wire::need(timing.cutoff_unknown(x.debited,clock_,confirmed_no_value));
        else wire::need(!confirmed_no_value && timing.value_at(x.debited,clock_));
        next.book_.issue(t,source,kind,value);
        const double h=posterior(model_), useful=.5+(source==0?h:1.-h)/8.;
        const double p=value<0?.5:value?useful:1.-useful;
        x.expected=canonical(t,source,kind,value,p);
        x.issued=clock_; x.phase=wire::Issued;
        *this=next; return x.expected; // formed, NOT a proof of receipt
    }
    void acknowledge(wire::Ticket t,const Byte* actual,std::size_t n,bool witnessed_complete) {
        ready(); auto next=*this; auto& x=next.binding_[locate(t)];
        wire::need(x.phase==wire::Issued && clock_>=x.issued && clock_<x.due);
        // Only confirmed unknown timeout settlement may close after cutoff,
        // still strictly before own result; it is not an on-time answer.
        if(x.expected[6]==wire::Timeout) wire::need(clock_>=x.deadline);
        else wire::need(x.window().within(clock_));
        wire::need(witnessed_complete && actual && n==x.expected.size() &&
                   std::equal(x.expected.begin(),x.expected.end(),actual));
        next.book_.ack(t); x.phase=wire::Acked; *this=next;
    }
    bool finish(wire::Ticket t,std::optional<int> own) {
        wire::need(!held_); auto next=*this; auto& x=next.binding_[locate(t)];
        wire::need(x.phase==wire::Acked && clock_==x.due && x.window().due_now(clock_));
        auto grade=next.book_.finish(t,own);
        if(grade.match>=0) {
            const Byte mark=grade.match?2:1;
            learn(next.model_,Evidence{1,grade.source==0?mark:Byte(0),grade.source==1?mark:Byte(0)});
        }
        x=Binding{}; *this=next; return grade.match>=0;
    }
};
static_assert(sizeof(Gateway)*2<=256); // includes bounded transport pins + learner + atomic candidate

unsigned refusals=0, grades=0, old_penetrations=0, holds=0;
template<typename F> void reject(Gateway& g,F f) {
    const auto before=g.accepted_view(); bool denied=false;
    try { f(); } catch(const std::invalid_argument&) { denied=true; }
    check(denied && g.accepted_view()==before,"missing/nonatomic rejection");
    ++refusals;
}
void ack(Gateway& g,Submission s,const Frame& f) { g.acknowledge(s.ticket,f.data(),f.size(),true); }
void grade(Gateway& g,Submission s,std::optional<int> y,bool expected) {
    check(g.finish(s.ticket,y)==expected,"unexpected grade");
    grades+=unsigned(expected);
}
void mark_hold(Gateway& g) { check(g.held(),"missing latched HOLD"); ++holds; }

void legacy_penetrations() {
    wire::Book a(1);
    const wire::Timing narrow{0,1,5,true,true}, other{0,2,5,true,true};
    auto t=a.open(*narrow.lease(0,true),0); a.debit(t);
    check(!narrow.value_at(0,2) && other.value_at(0,2),"old wrong-window counterexample");
    // The old ingress API can substitute another Timing: Book has no matching pin.
    a.issue(t,0,wire::Value,1); a.ack(t);
    check(a.finish(t,1).match==1,"old wrong-window unexpectedly resisted");
    ++old_penetrations;

    wire::Book b(2);
    const wire::Timing zero{4,5,8,true,true};
    auto z=b.open(*zero.lease(5,true),0); b.debit(z); b.issue(z,0,wire::Value,1);
    const auto exact=canonical(z,0,wire::Value,1,9./16.);
    auto wrong=exact; wrong[7]=0;
    const unsigned received_length=15;
    check(exact!=wrong && received_length!=exact.size() && !zero.within(6),"old wrong/partial/late ACK counterexample");
    // ACK has no input for received payload, length or time.
    b.ack(z);
    check(b.finish(z,1).match==1,"old wrong ACK unexpectedly resisted");
    ++old_penetrations;
}

void pinned_window_and_settlement() {
    Gateway g(3);
    TrustedOffer a{{0,1,5,true,true}};
    auto s=g.admit(a,true,0); g.debit(s.ticket);
    reject(g,[&]{g.debit(s.ticket);});
    reject(g,[&]{g.admit(a,true,0);});
    g.advance(2);
    // Mutate the external fixture, not the already pinned window.
    a.timing={0,2,9,true,true};
    check(a.timing.value_at(0,2),"counterexample replacement window");
    reject(g,[&]{g.issue(s.ticket,s.source,wire::Value,1);});
    reject(g,[&]{g.advance(1);}); // no backdated packet or clock
    reject(g,[&]{g.issue(s.ticket,s.source,wire::Timeout,-1);});
    const auto model=g.model_view();
    auto settlement=g.issue(s.ticket,s.source,wire::Timeout,-1,true);
    check(settlement==canonical(s.ticket,s.source,wire::Timeout,-1,.5),"settlement bytes");
    reject(g,[&]{g.issue(s.ticket,s.source,wire::Value,1);});
    reject(g,[&]{g.finish(s.ticket,0);});
    // Unknown administration, not a successful response at original deadline=1.
    ack(g,s,settlement);
    g.advance(3); reject(g,[&]{g.finish(s.ticket,0);});
    g.advance(5); grade(g,s,1,false);
    reject(g,[&]{g.finish(s.ticket,1);});
    check(g.paid()==1 && g.model_view()==model,"settlement fee/evidence");

    // Actual debit cut is separately guarded, not the original Q time.
    TrustedOffer b{{6,7,10,true,true}};
    g.advance(6); auto unpaid=g.admit(b,true,1);
    g.advance(8); reject(g,[&]{g.debit(unpaid.ticket);});
    g.cancel_unpaid(unpaid.ticket);
    check(g.paid()==1 && g.next_sequence()==3,"unpaid late debit refunded or reused");
    reject(g,[&]{g.debit(unpaid.ticket);});
}

void zero_and_ack_failures() {
    Gateway g(10);
    g.advance(5);
    TrustedOffer bad_sync{{4,5,8,true,false}}, exclusive{{4,5,8,false,true}};
    reject(g,[&]{g.admit(bad_sync,true,0);}); reject(g,[&]{g.admit(exclusive,true,0);});
    TrustedOffer good{{4,5,8,true,true}};
    reject(g,[&]{g.admit(good,false,0);});
    auto s=g.admit(good,true,0);g.debit(s.ticket);
    auto frame=g.issue(s.ticket,s.source,wire::Value,1);
    const Frame expected{{10,0,1,0,0,0,0,1,0,0,0,0,0,0,0xe2,0x3f}};
    check(frame==expected,"canonical positive 9/16 bytes");
    reject(g,[&]{g.acknowledge(s.ticket,frame.data(),frame.size()-1,true);});
    reject(g,[&]{g.acknowledge(s.ticket,frame.data(),frame.size()+1,true);});
    reject(g,[&]{g.acknowledge(s.ticket,frame.data(),frame.size(),false);});
    auto wrong=frame;
    for(unsigned index:{5u,6u,7u,8u}) {
        wrong=frame; wrong[index]^=1;
        reject(g,[&]{g.acknowledge(s.ticket,wrong.data(),wrong.size(),true);});
    }
    auto alien=s.ticket; ++alien.session;
    reject(g,[&]{g.acknowledge(alien,frame.data(),frame.size(),true);});
    reject(g,[&]{g.finish(s.ticket,1);});
    ack(g,s,frame); reject(g,[&]{ack(g,s,frame);});
    g.advance(8); grade(g,s,1,true);
    State once{Short};learn(once,Evidence{1,2,0});
    check(g.model_view()==snapshot(once) && g.paid()==1,"zero cutoff grade");

    // Separate lost P/lost/late ACK case. A well-formed late ACK must not
    // become legal by replaying an earlier timestamp or overwriting P.
    Gateway late(11); late.advance(5);
    TrustedOffer lost{{4,5,8,true,true}};
    auto q=late.admit(lost,true,0);late.debit(q.ticket);
    const auto p=late.issue(q.ticket,q.source,wire::Value,1);
    late.advance(6);
    reject(late,[&]{ack(late,q,p);});
    reject(late,[&]{late.advance(5);});
    reject(late,[&]{late.issue(q.ticket,q.source,wire::Timeout,-1,true);});
    reject(late,[&]{late.debit(q.ticket);});
    TrustedOffer reask{{6,7,9,true,true}};
    reject(late,[&]{late.admit(reask,true,1);});
    late.advance(8);mark_hold(late);
    reject(late,[&]{ack(late,q,p);});
    reject(late,[&]{late.finish(q.ticket,1);});
    check(late.paid()==1 && late.model_view()==snapshot(State{Short}),"late ACK taught or refunded");
}

void two_bound_windows() {
    Gateway g(20);g.advance(1);
    TrustedOffer a{{1,3,7,true,true}}; auto x=g.admit(a,true,0);
    g.advance(2);g.debit(x.ticket); // actual debit after Q, same pinned legal window
    auto px=g.issue(x.ticket,x.source,wire::Value,1);ack(g,x,px);
    TrustedOffer b{{2,4,5,true,true}};auto y=g.admit(b,true,1);g.debit(y.ticket);
    auto py=g.issue(y.ticket,y.source,wire::Value,0);
    reject(g,[&]{g.acknowledge(y.ticket,px.data(),px.size(),true);});
    reject(g,[&]{g.finish(y.ticket,0);});
    ack(g,y,py);
    g.advance(5);
    reject(g,[&]{g.finish(x.ticket,1);}); // a callback cannot swap another ticket's due
    grade(g,y,0,true);
    g.advance(7);grade(g,x,1,true);
    State expected{Short};learn(expected,Evidence{1,0,2});learn(expected,Evidence{1,2,0});
    check(g.model_view()==snapshot(expected) && g.paid()==2,"lawful own close order");

    // If an older result is due while another query is unacknowledged, T0
    // cannot close that older one. No fake success or later replay.
    Gateway h(21);
    TrustedOffer first{{0,1,4,true,true}}, second{{2,3,6,true,true}};
    auto u=h.admit(first,true,0);h.debit(u.ticket);
    ack(h,u,h.issue(u.ticket,u.source,wire::Value,1));
    h.advance(2);auto v=h.admit(second,true,1);h.debit(v.ticket);
    h.advance(4);mark_hold(h);
    reject(h,[&]{h.finish(u.ticket,1);});
    reject(h,[&]{h.issue(v.ticket,v.source,wire::Timeout,-1,true);});
    check(h.paid()==2 && h.model_view()==snapshot(State{Short}),"blocked older receipt taught");
}

void result_first_and_time_bounds() {
    Gateway g(30);
    TrustedOffer y_first{{0,2,1,true,true}};
    auto s=g.admit(y_first,true,0);g.debit(s.ticket);
    g.advance(1);mark_hold(g);
    reject(g,[&]{g.issue(s.ticket,s.source,wire::Value,1);});
    reject(g,[&]{g.issue(s.ticket,s.source,wire::Timeout,-1,true);});
    reject(g,[&]{g.finish(s.ticket,1);});
    check(g.paid()==1 && g.model_view()==snapshot(State{Short}),"result-first grade");

    Gateway h(31);
    reject(h,[&]{h.advance(-1);});reject(h,[&]{h.advance(65535);});
    TrustedOffer outside{{0,1,65535,true,true}};
    reject(h,[&]{h.admit(outside,true,0);});
    check(h.paid()==0 && h.next_sequence()==1,"invalid clock or horizon used ticket");
}
} // namespace

int main() {
    try {
        legacy_penetrations();
        pinned_window_and_settlement();
        zero_and_ack_failures();
        two_bound_windows();
        result_first_and_time_bounds();
        check(old_penetrations==2 && grades==3 && holds==3,"unexpected control totals");
        std::cout<<"T1 pinned timing and complete P receipt; local engineering only\n"
                 <<"old separated-API penetrations "<<old_penetrations
                 <<"; new atomic refusals "<<refusals<<"; latched HOLD paths "<<holds
                 <<"; legitimate own grades "<<grades<<"\n"
                 <<"Book "<<sizeof(wire::Book)<<" B; model "<<sizeof(State)
                 <<" B; transport binding "<<sizeof(Binding)<<" B x2; frame "<<sizeof(Frame)
                 <<" B; combined gateway "<<sizeof(Gateway)<<" B; atomic twin "
                 <<2*sizeof(Gateway)<<" B\n"
                 <<"wrong-window / wrong-P / partial / late / backdate / lost ACK / due-first PASS\n"
                 <<"unknown settlement nonservice and no grade; positive inclusive zero lease / two pinned windows PASS\n"
                 <<"no trusted external source, real clock, external payment, IPC, durable restart, world, new policy or I1 acceptance\n";
    } catch(const std::exception& e) {
        std::cerr<<"HOLD: "<<e.what()<<'\n';return 1;
    }
}
