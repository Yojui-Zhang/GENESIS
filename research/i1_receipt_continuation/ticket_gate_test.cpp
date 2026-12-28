// Tiny direct interoperability fixture: same D4 decision/update functions,
// new transport book, and a hand-built trusted one-shot/timing witness.
// No invocation of the historical reader main or prior evaluator/data.
#define main d4_original_entry
#include "../i1_private_return/d4_reader.cpp"
#undef main
#include "ticket_gate.hpp"
#include <utility>

namespace {
namespace wire=receipt;
struct Submission { wire::Ticket ticket; int source; };
struct Forecast { int hard; double p; };
class Reader {
    wire::Book book_;
    State model_{Short}; // historical, untouched algorithm; its old slot fields stay unused
public:
    explicit Reader(wire::Seq session):book_(session) {}
    auto view() const { return std::make_pair(book_.view(),snapshot(model_)); }
    std::string model_view() const { return snapshot(model_); }
    unsigned paid() const { return book_.paid(); }
    unsigned next_sequence() const { return book_.next_sequence(); }
    Submission offer(int lease,int coin) {
        wire::need(bit(coin));
        auto next=*this;
        // Ticket/session/lease never enter choose() or posterior()/learn().
        int q=choose(model_,coin);
        auto t=next.book_.open(lease,q);
        *this=next; return {t,q};
    }
    void debit(wire::Ticket t) { auto next=*this; next.book_.debit(t); *this=next; }
    void cancel_unpaid(wire::Ticket t) { auto next=*this; next.book_.cancel_unpaid(t); *this=next; }
    Forecast issue(wire::Ticket t,int source,wire::Reply kind,int value) {
        auto next=*this; next.book_.issue(t,source,kind,value);
        const double h=posterior(model_), useful=.5+(source==0?h:1.-h)/8.;
        *this=next;
        return {value,value<0?.5:value?useful:1.-useful};
    }
    void ack(wire::Ticket t){auto next=*this;next.book_.ack(t);*this=next;}
    bool finish(wire::Ticket t,std::optional<int> own) {
        auto next=*this; auto grade=next.book_.finish(t,own);
        if(grade.match>=0) {
            const Byte mark=grade.match?2:1;
            learn(next.model_,Evidence{1,grade.source==0?mark:Byte(0),grade.source==1?mark:Byte(0)});
        }
        *this=next; return grade.match>=0;
    }
};
static_assert(sizeof(Reader)==58 && sizeof(Reader)*2<=256);

void check(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
bool same(Forecast a,Forecast b){return a.hard==b.hard && std::abs(a.p-b.p)<1e-12;}
unsigned native_rejected=0, authority_rejected=0, expected_grade=0;
template<typename F>
void reject(Reader& r,F f) {
    const auto old=r.view();
    bool refused=false;
    try { f(); } catch(const std::invalid_argument&) { refused=true; }
    check(refused && r.view()==old,"missing/nonatomic refusal");
    ++native_rejected;
}

// This fixture's single bool represents a *trusted world admission witness*,
// not authentication by the actor. It is not a general scheduler or IPC.
struct Offer {
    wire::Timing timing;
    bool consumed=false;
    std::optional<Submission> begin(Reader& r,std::int64_t now,bool awake,int coin) {
        auto lease=timing.lease(now,awake&&!consumed);
        if(!lease) return std::nullopt;
        auto q=r.offer(*lease,coin);
        consumed=true;
        return q;
    }
};
void deny_offer(Offer& gate,Reader& r,std::int64_t t,bool wake) {
    const auto old=r.view();
    check(!gate.begin(r,t,wake,0) && r.view()==old,"unwitnessed offer accepted");
    ++authority_rejected;
}
Submission admit(Offer& gate,Reader& r,std::int64_t t,int coin=0) {
    auto offer=gate.begin(r,t,true,coin);check(bool(offer),"expected admission");
    return *offer;
}
Forecast value(Reader& r,Submission q,const wire::Timing& timing,std::int64_t query,std::int64_t delivered,int b) {
    check(timing.value_at(query,delivered),"fixture attempted late value");
    return r.issue(q.ticket,q.source,wire::Value,b);
}
bool own(Reader& r,Submission q,const wire::Timing& timing,std::int64_t arrived,std::optional<int> y) {
    check(timing.due_now(arrived),"fixture attempted early/late own receipt");
    return r.finish(q.ticket,y);
}
void alpha_and_aba() {
    Reader r(31),mirror(32);
    // Legacy old external (slot,gen) and genuinely fresh (slot,gen) after
    // one unseen intervening opposite generation have identical bytes.
    const std::array<int,2> old_tag{0,0},fresh_tag{0,0};
    check(old_tag==fresh_tag,"legacy ambiguity");
    Offer first{{0,1,3,true,true}};
    auto a=admit(first,r,0);
    deny_offer(first,r,0,true); // same trusted opportunity cannot issue again
    reject(r,[&]{r.issue(a.ticket,a.source,wire::Value,1);}); // unpaid
    r.debit(a.ticket);
    auto p=value(r,a,first.timing,0,0,1);
    check(same(p,{1,.5625}),"initial frozen D4 probability");
    r.ack(a.ticket);
    check(own(r,a,first.timing,3,1),"first grade"); ++expected_grade;

    const auto after=r.view();
    Offer missed{{4,5,7,true,true}};
    deny_offer(missed,r,4,false); // no counter/ticket/cost/reply while asleep
    check(r.view()==after && r.next_sequence()==2,"missed opportunity changed actor");

    Offer fresh{{8,9,11,true,true}};
    auto b=admit(fresh,r,8);
    check(b.ticket.sequence==2 && b.ticket.slot==a.ticket.slot,"new admitted ticket not fresh");
    reject(r,[&]{r.debit(a.ticket);});
    reject(r,[&]{r.issue(a.ticket,a.source,wire::Value,0);});
    reject(r,[&]{r.finish(a.ticket,0);});
    reject(r,[&]{r.finish(a.ticket,std::nullopt);});
    r.debit(b.ticket);
    auto p2=value(r,b,fresh.timing,8,8,1);
    check(b.source==0 && same(p2,{1,41./72.}),"same frozen posterior after one match");
    r.ack(b.ticket); check(own(r,b,fresh.timing,11,1),"second grade");++expected_grade;
    check(r.paid()==2,"fee exactly twice across missed world opportunity");

    // Same semantic history, different local session + ticket namespace:
    // transport-only uncharged cancellation leaves the same model untouched.
    const auto m0=mirror.model_view();
    auto cancelled=mirror.offer(1,1); mirror.cancel_unpaid(cancelled.ticket);
    check(mirror.model_view()==m0 && mirror.paid()==0,"cancelled ticket changed cognition");
    auto x=mirror.offer(1,0); check(x.ticket.session!=a.ticket.session && x.ticket.sequence!=a.ticket.sequence,"alpha renaming");
    reject(mirror,[&]{mirror.debit(a.ticket);});
    mirror.debit(x.ticket);
    check(x.source==a.source && same(mirror.issue(x.ticket,x.source,wire::Value,1),p),"renamed P1");
    mirror.ack(x.ticket);check(mirror.finish(x.ticket,1),"renamed grade1");++expected_grade;
    auto y=mirror.offer(2,1); // only transport receives the legitimate relative lease
    mirror.debit(y.ticket);
    check(y.source==b.source && same(mirror.issue(y.ticket,y.source,wire::Value,1),p2),"renamed P2");
    mirror.ack(y.ticket);check(mirror.finish(y.ticket,1),"renamed grade2");++expected_grade;
    check(r.model_view()==mirror.model_view(),"ticket/session/lease altered frozen model");
}

void protocol() {
    Reader r(45),other(46);
    auto a=r.offer(1,0);
    auto alien=other.offer(1,0);
    auto wrong=a.ticket;wrong.slot=1;
    reject(r,[&]{r.debit(wrong);});
    reject(r,[&]{r.debit(alien.ticket);});
    reject(r,[&]{r.ack(a.ticket);});
    reject(r,[&]{r.finish(a.ticket,0);}); // not paid, no P, no ACK
    reject(r,[&]{r.offer(1,0);}); // incomplete query
    r.debit(a.ticket);
    reject(r,[&]{r.debit(a.ticket);});
    reject(r,[&]{r.cancel_unpaid(a.ticket);});
    reject(r,[&]{r.issue(a.ticket,1-a.source,wire::Value,1);});
    reject(r,[&]{r.issue(a.ticket,a.source,wire::Timeout,1);});
    reject(r,[&]{r.issue(a.ticket,a.source,wire::Value,-1);});
    check(same(r.issue(a.ticket,a.source,wire::Value,1),{1,.5625}),"first P");
    // Issued in memory is not authenticated ACK. No result, requery or re-debit.
    reject(r,[&]{r.issue(a.ticket,a.source,wire::Value,0);});
    reject(r,[&]{r.finish(a.ticket,1);});
    reject(r,[&]{r.finish(a.ticket,std::nullopt);});
    reject(r,[&]{r.offer(1,0);});
    reject(r,[&]{r.debit(a.ticket);});
    r.ack(a.ticket);reject(r,[&]{r.ack(a.ticket);});
    auto b=r.offer(2,1);
    reject(r,[&]{r.finish(a.ticket,1);}); // prior receipt blocked while new query unfinalised
    r.debit(b.ticket);
    check(same(r.issue(b.ticket,b.source,wire::Value,0),{0,.4375}),"second P before first receipt");
    r.ack(b.ticket);
    reject(r,[&]{r.offer(0,0);}); // two finalised but unsettled
    auto old1=a.ticket; old1.slot=b.ticket.slot;
    reject(r,[&]{r.finish(old1,1);});
    reject(r,[&]{r.finish(b.ticket,9);});
    check(r.finish(b.ticket,1),"out-of-order second first; actual mismatch is evidence");++expected_grade;
    check(r.finish(a.ticket,1),"first later");++expected_grade;
    State expected{Short};
    learn(expected,Evidence{1,0,1});
    learn(expected,Evidence{1,2,0});
    check(r.model_view()==snapshot(expected),"only lawful own close order updates D4 memory");
    reject(r,[&]{r.finish(a.ticket,1);});
    reject(r,[&]{r.finish(b.ticket,std::nullopt);});
    reject(r,[&]{r.offer(-1,0);});
    reject(r,[&]{r.offer(3,0);});
    reject(r,[&]{r.offer(1,2);});
    check(r.paid()==2,"duplicates did not charge");

    // Unpaid cancel does not create a grade or refund a never-paid fee.
    auto u=r.offer(1,1); const auto base=r.model_view();r.cancel_unpaid(u.ticket);
    reject(r,[&]{r.debit(u.ticket);});
    reject(r,[&]{r.cancel_unpaid(u.ticket);});
    check(r.paid()==2 && r.model_view()==base,"unpaid cancel");
    auto c=r.offer(1,1);r.debit(c.ticket);
    check(same(r.issue(c.ticket,c.source,wire::Cancelled,-1),{-1,.5}),"paid cancel unknown");
    r.ack(c.ticket);check(!r.finish(c.ticket,1),"paid cancel grade");
    check(r.paid()==3 && r.model_view()==base,"paid cancel no refund");
    reject(r,[&]{r.issue(c.ticket,c.source,wire::Value,1);});
    auto d=r.offer(1,1);r.debit(d.ticket);
    r.issue(d.ticket,d.source,wire::Value,1);
    r.ack(d.ticket);check(!r.finish(d.ticket,std::nullopt),"missing own is not grade");
    reject(r,[&]{r.finish(d.ticket,std::nullopt);});
    auto e=r.offer(1,1);r.debit(e.ticket);
    check(same(r.issue(e.ticket,e.source,wire::Refused,-1),{-1,.5}),"refused unknown");
    r.ack(e.ticket);check(!r.finish(e.ticket,0),"refusal grade");
    check(r.paid()==5 && r.model_view()==base,"missing/refused no grade, all attempts pay");
}

void deadlines_and_lost_c() {
    Reader r(60);
    Offer zero{{4,5,8,true,true}};
    auto a=admit(zero,r,5);
    r.debit(a.ticket); // within witnessed inclusive cut
    check(same(value(r,a,zero.timing,5,5,1),{1,.5625}),"same-cut zero lease value");
    r.ack(a.ticket);check(own(r,a,zero.timing,8,1),"zero lease grade");++expected_grade;
    Offer exclusive{{4,5,8,false,true}},no_sync{{4,5,8,true,false}},already_due{{4,5,5,true,true}};
    Offer over{{4,5,8,true,true}},early{{4,5,8,true,true}};
    deny_offer(exclusive,r,5,true);deny_offer(no_sync,r,5,true);
    deny_offer(already_due,r,5,true);deny_offer(over,r,6,true);deny_offer(early,r,3,true);
    const wire::Timing y_first{0,2,1,true,true};
    check(!y_first.value_at(0,1) && !y_first.cutoff_unknown(0,2,true),"own result first must HOLD");
    ++authority_rejected;
    const auto before_model=r.model_view();
    // Already paid but transport has no confirmed C/timeout. Keep the pending
    // ticket and all original fees; do not make progress by fabricating ACK.
    Offer lose{{9,10,13,true,true}};
    auto b=admit(lose,r,9);r.debit(b.ticket);
    auto unchanged=r.view();
    check(!lose.timing.cutoff_unknown(9,9,true) && !lose.timing.cutoff_unknown(9,10,false),"unconfirmed timeout");
    check(r.view()==unchanged,"unconfirmed timeout mutated");
    authority_rejected+=2;
    reject(r,[&]{r.offer(1,0);});
    reject(r,[&]{r.finish(b.ticket,0);});
    reject(r,[&]{r.finish(b.ticket,std::nullopt);});
    reject(r,[&]{r.ack(b.ticket);});
    reject(r,[&]{r.debit(b.ticket);});
    check(r.paid()==2,"paid lost C no refund or duplicate");
    check(lose.timing.cutoff_unknown(9,10,true),"trusted cutoff not recognised");
    check(same(r.issue(b.ticket,b.source,wire::Timeout,-1),{-1,.5}),"authenticated cutoff unknown");
    reject(r,[&]{r.finish(b.ticket,1);}); // missing complete P receipt
    r.ack(b.ticket);check(!own(r,b,lose.timing,13,1),"timeout graded");
    reject(r,[&]{r.issue(b.ticket,b.source,wire::Value,1);});
    check(r.model_view()==before_model && r.paid()==2,"confirmed timeout changed evidence/fees");

    Offer late{{14,15,18,true,true}};
    auto c=admit(late,r,15);r.debit(c.ticket);
    check(!late.timing.value_at(15,16) && late.timing.cutoff_unknown(15,15,true),"late zero-lease timing");
    ++authority_rejected;
    check(same(r.issue(c.ticket,c.source,wire::Timeout,-1),{-1,.5}),"late completion unknown");
    reject(r,[&]{r.issue(c.ticket,c.source,wire::Value,1);}); // late or duplicate payload
    r.ack(c.ticket);check(!own(r,c,late.timing,18,0),"late grade");
    check(r.paid()==3 && r.model_view()==before_model,"late/unknown alters memory or cost");
}

void exhaustion() {
    Reader r(71);const auto base=r.model_view();
    wire::Ticket first{};
    for(unsigned i=1;i<=wire::max_admissions;++i) {
        auto a=r.offer(1,0);
        check(a.ticket.sequence==i,"nonmonotonic allocation");
        if(i==1) first=a.ticket;
        r.cancel_unpaid(a.ticket);
    }
    check(r.next_sequence()==0 && r.paid()==0 && r.model_view()==base,"bounded nonreuse");
    reject(r,[&]{r.offer(0,1);}); reject(r,[&]{r.debit(first);});
}
} // namespace

int main() {
    try {
        alpha_and_aba(); protocol(); deadlines_and_lost_c(); exhaustion();
        check(expected_grade==7,"wrong successful grade count");
        std::cout<<"ticket contract engineering controls only\n"
                 <<"Book bytes "<<sizeof(wire::Book)<<"; frozen D4 State "<<sizeof(State)
                 <<"; combined "<<sizeof(Reader)<<"; atomic twin "<<2*sizeof(Reader)<<"\n"
                 <<"native atomic refusals "<<native_rejected<<"; trusted fixture boundary refusals "<<authority_rejected<<"; valid own grades "<<expected_grade<<"\n"
                 <<"alpha-renaming / missed offer no ticket / bounded exhaustion / two pending / ACK / inclusive zero-cut PASS\n"
                 <<"no world, actor rerun, IPC, authentic external fee/custody, durable restart, arbitrarily delayed replay, or I1 acceptance\n";
    } catch(const std::exception& e) {
        std::cerr<<"HOLD: "<<e.what()<<"\n";return 1;
    }
}
