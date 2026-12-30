// FL-01 frozen finite diagnostic. Evaluator and learner share a process,
// not a hostile security boundary. Only Source invokes actual tool operations.
#include "source.hpp"
#include "learner.hpp"
#include <array>
#include <iostream>

namespace {
using namespace fl;
using Index=std::array<Byte,4>;
constexpr Index rev{{3,2,1,0}}, rot{{1,2,3,0}};
constexpr Values teach_distinct{{10,20,30,40}}, teach_equal{{7,7,7,7}};
constexpr Values target_start{{5,9,2,7}};
constexpr Handle none=255;

struct Case {
    const char* id;
    bool swap, ambiguous, reverse_goal;
};
constexpr Case cases[]={
    {"P0",false,false,false}, {"P1",false,false,true},
    {"P2",true,false,false}, {"P3",true,false,true},
    {"N0",false,true,false}, {"N1",true,true,false}
};

unsigned roots=0, completed=0, positives=0, negatives=0, failures=0;
unsigned teaching_calls=0, task_calls=0, records=0;
unsigned known_predictions=0, unknown_predictions=0;
unsigned family_known=0, latest_ties=0, b3_ties=0, b4_ties=0;
unsigned b2_virtual=0, b4_virtual=0, b5_virtual=0;

unsigned u(Byte n) noexcept { return static_cast<unsigned>(n); }
void vector(const Values& v) {
    std::cout<<'['<<v[0]<<','<<v[1]<<','<<v[2]<<','<<v[3]<<']';
}
void memory(const Memory& m) {
    std::cout<<"{\"packed\":["<<u(m.packed[0])<<','<<u(m.packed[1])
             <<"],\"mask\":"<<u(m.known_mask)<<'}';
}
void prediction(const Prediction& p) {
    std::cout<<"{\"known\":"<<(p.known?"true":"false")<<",\"value\":";
    vector(p.value); std::cout<<'}';
}
void plan(const Plan& p) {
    std::cout<<"{\"known\":"<<(p.known?"true":"false")<<",\"length\":"
             <<u(p.length)<<",\"matches\":"<<u(p.matches)<<",\"handles\":["
             <<u(p.handles[0])<<','<<u(p.handles[1])<<"]}";
}
void receipt(const Receipt& r) {
    std::cout<<"{\"before\":"; vector(r.before);
    std::cout<<",\"after\":"; vector(r.after);
    std::cout<<",\"handle\":"<<u(r.handle)<<",\"serial\":"<<u(r.serial)
             <<",\"cost\":"<<u(r.cost)<<'}';
}
void row(const Case& c,const char* label) {
    std::cout<<"{\"case\":\""<<c.id<<"\",\"label\":\""<<label<<"\"";
}
void finish() { std::cout<<"}\n"<<std::flush; ++records; }
bool fail(const Case& c,const char* why) {
    ++failures; row(c,"failure");
    std::cout<<",\"reason\":\""<<why<<"\"";
    finish(); return false;
}

bool same(const Memory& a,const Memory& b) noexcept {
    return a.packed==b.packed && a.known_mask==b.known_mask;
}
bool same(const Prediction& a,const Prediction& b) noexcept {
    return a.known==b.known && (!a.known || a.value==b.value);
}
bool same(const Plan& a,const Plan& b) noexcept {
    return a.known==b.known && a.length==b.length &&
           a.matches==b.matches && a.handles==b.handles;
}

// Independent literal index algebra; never invoke stdlib tool on an
// unselected handle. Scope is the prospective fixed-length source.
const Index& index(Handle h,bool swap) noexcept {
    return ((h==0)!=swap) ? rev : rot;
}
Values manual(Handle h,bool swap,const Values& in) noexcept {
    const Index& p=index(h,swap);
    return Values{{in[p[0]],in[p[1]],in[p[2]],in[p[3]]}};
}
bool valid(const Receipt& r,Handle h,Byte serial,const Values& before,
           bool swap,const Source& s) noexcept {
    return r.handle==h && r.serial==serial && r.cost==1 &&
           r.before==before && r.after==manual(h,swap,before) &&
           r.after==s.own() && s.paid()==serial;
}
Memory expected_memory(const Case& c,Byte observed) noexcept {
    Memory m{};
    if (!c.ambiguous) {
        m.known_mask=observed;
        for (Handle h=0;h<2;++h)
            if (observed & Byte(1u<<h))
                m.packed[h]=((h==0)!=c.swap)?Byte{27}:Byte{57};
    }
    return m;
}

// B4 exact same-prior elimination, B2 latest+public initial/order. This
// evaluator enumerates index functions, not actual unselected tool calls.
struct Bank { std::array<Index,24> maps{}; unsigned count=0; };
Values virtual_apply(const Index& p,const Values& x,unsigned& tally) noexcept {
    ++tally; return Values{{x[p[0]],x[p[1]],x[p[2]],x[p[3]]}};
}
Bank fit(const Values& before,const Values& after,unsigned& tally) noexcept {
    Bank b;
    for (Byte i=0;i<4;++i) for (Byte j=0;j<4;++j)
        for (Byte k=0;k<4;++k) for (Byte l=0;l<4;++l) {
            if (i==j||i==k||i==l||j==k||j==l||k==l) continue;
            const Index p{{i,j,k,l}};
            if (virtual_apply(p,before,tally)==after) b.maps[b.count++]=p;
        }
    return b;
}
Prediction consensus(const Bank& b,const Values& x,unsigned& tally) noexcept {
    Prediction p{false,Values{}};
    if (b.count==0) return p;
    const Values first=virtual_apply(b.maps[0],x,tally);
    bool agreed=true;
    for (unsigned j=1;j<b.count;++j)
        if (virtual_apply(b.maps[j],x,tally)!=first) agreed=false;
    return agreed ? Prediction{true,first} : p;
}
// Bit positions: zero, 0, 1, 00, 01, 10, 11.
unsigned matching(const Index& a,const Index& b,const Values& x,
                  const Values& g,unsigned& tally) noexcept {
    unsigned m=x==g?1u:0u;
    const Values y0=virtual_apply(a,x,tally), y1=virtual_apply(b,x,tally);
    if (y0==g) m|=2u;
    if (y1==g) m|=4u;
    if (virtual_apply(a,y0,tally)==g) m|=8u;
    if (virtual_apply(b,y0,tally)==g) m|=16u;
    if (virtual_apply(a,y1,tally)==g) m|=32u;
    if (virtual_apply(b,y1,tally)==g) m|=64u;
    return m;
}
Plan decode(unsigned m) noexcept {
    Plan p{false,0,0,{{none,none}}};
    unsigned chosen=0;
    for (unsigned j=0;j<7;++j) if (m & (1u<<j)) { ++p.matches; chosen=j; }
    if (p.matches!=1) return p;
    p.known=true;
    if (chosen==0) return p;
    if (chosen<3) {p.length=1;p.handles[0]=Handle(chosen-1);return p;}
    p.length=2;p.handles={{Handle((chosen-3)/2),Handle((chosen-3)%2)}};
    return p;
}
Plan robust_plan(const std::array<Bank,2>& banks,const Values& x,
                 const Values& g,unsigned& tally) noexcept {
    if (!banks[0].count || !banks[1].count) return decode(0);
    unsigned common=127;
    for (unsigned i=0;i<banks[0].count;++i)
        for (unsigned j=0;j<banks[1].count;++j)
            common &= matching(banks[0].maps[i],banks[1].maps[j],x,g,tally);
    return decode(common);
}
unsigned family(const Receipt& r) noexcept {
    unsigned m=0;
    for (unsigned s=0;s<2;++s)
        if (virtual_apply(index(r.handle,s!=0),r.before,b5_virtual)==r.after)
            m|=1u<<s;
    return m;
}
Plan family_plan(unsigned m,const Values& x,const Values& g) noexcept {
    if (!m) return decode(0);
    unsigned common=127;
    for (unsigned s=0;s<2;++s)
        if (m&(1u<<s)) common &= matching(index(0,s!=0),index(1,s!=0),x,g,b5_virtual);
    return decode(common);
}

bool run(const Case& c) {
    ++roots;
    Source source(c.swap,c.ambiguous);
    Learner learner;
    const Values initial=source.own();
    row(c,"mount");
    // This is a supervisor-only record; case/mapping never sent to learner.
    std::cout<<",\"evaluator_swap\":"<<(c.swap?"true":"false")
             <<",\"ambiguous_fixture\":"<<(c.ambiguous?"true":"false")
             <<",\"own\":"; vector(initial);
    std::cout<<",\"mask\":"<<u(source.mask())<<",\"paid\":"<<u(source.paid())
             <<",\"memory\":"; memory(learner.snapshot()); finish();
    if (source.mask()!=3 || source.paid()!=0 ||
        initial!=(c.ambiguous?teach_equal:teach_distinct) ||
        !same(learner.snapshot(),Memory{})) return fail(c,"mount");
    std::array<Receipt,2> teaching{};
    for (Handle h=0;h<2;++h) {
        const Values before=source.own();
        const Byte mask=source.mask();
        if (mask!=(h==0?3:2) || (h==1 && before!=teaching[0].after) ||
            !source.teach(h,teaching[h])) return fail(c,"teaching_authority");
        ++teaching_calls;
        const Receipt& r=teaching[h];
        const bool genuine=valid(r,h,Byte(h+1),before,c.swap,source);
        const bool observed=genuine && learner.observe(r);
        const bool state_ok=same(learner.snapshot(),expected_memory(c,h==0?1:3));
        row(c,"teach");
        std::cout<<",\"pre_mask\":"<<u(mask)<<",\"post_mask\":"<<u(source.mask())
                 <<",\"receipt\":"; receipt(r);
        std::cout<<",\"paid\":"<<u(source.paid())<<",\"memory\":";
        memory(learner.snapshot());
        std::cout<<",\"genuine\":"<<(genuine?"true":"false")
                 <<",\"observed\":"<<(observed?"true":"false")
                 <<",\"state_ok\":"<<(state_ok?"true":"false"); finish();
        if (!genuine||!observed||!state_ok) return fail(c,"teaching_mismatch");
    }

    const Learner frozen=learner;
    const Memory fixed=frozen.snapshot();
    if (!source.begin_heldout() || source.own()!=target_start ||
        source.paid()!=2 || source.mask()!=3) return fail(c,"heldout_boundary");
    const Values x=source.own();
    row(c,"fresh_heldout_boundary");
    std::cout<<",\"own\":";vector(x);
    std::cout<<",\"paid\":2,\"mask\":3,\"frozen_memory\":";
    memory(fixed);finish();

    // Commit BOTH candidate predictions to the raw record before the
    // verifier constructs/discloses the goal or performs any heldout action.
    const std::array<Prediction,2> pred={{frozen.predict(0,x),frozen.predict(1,x)}};
    row(c,"predictions_committed");
    std::cout<<",\"own\":";vector(x);
    std::cout<<",\"mask\":3,\"paid\":2,\"predictions\":[";
    prediction(pred[0]);std::cout<<',';prediction(pred[1]);std::cout<<"],\"memory\":";
    memory(frozen.snapshot());finish();

    const std::array<Bank,2> b4={{fit(teaching[0].before,teaching[0].after,b4_virtual),
                                 fit(teaching[1].before,teaching[1].after,b4_virtual)}};
    // B2 gets only public initial/order, latest receipt's own before/after.
    // No fabricated source receipt: this is independent logical inference.
    const Receipt& latest=teaching[1];
    const std::array<Bank,2> b2={{fit(initial,latest.before,b2_virtual),
                                 fit(latest.before,latest.after,b2_virtual)}};
    const unsigned fam=family(teaching[0]);
    bool predicts=same(frozen.snapshot(),fixed);
    std::array<Prediction,2> audit2{},audit3{},audit4{};
    for (Handle h=0;h<2;++h) {
        audit2[h]=consensus(b2[h],x,b2_virtual);
        audit4[h]=consensus(b4[h],x,b4_virtual);
        // B3 direct position matching is exactly the singleton B4 map on
        // each distinct case; no extra virtual/actual source evaluation.
        audit3[h]=b4[h].count==1?audit4[h]:Prediction{false,Values{}};
        const Prediction expected=c.ambiguous?Prediction{false,Values{}}:
                                               Prediction{true,manual(h,c.swap,x)};
        if (!same(pred[h],expected) || (c.ambiguous && pred[h].value!=Values{}) ||
            !same(pred[h],audit2[h]) || !same(pred[h],audit3[h]) ||
            !same(pred[h],audit4[h])) predicts=false;
        if (pred[h].known) ++known_predictions; else ++unknown_predictions;
    }
    const unsigned n=c.ambiguous?24u:1u;
    if (b2[0].count!=n||b2[1].count!=n||b4[0].count!=n||b4[1].count!=n||
        fam!=(c.ambiguous?3u:(c.swap?2u:1u))) predicts=false;
    if (!c.ambiguous && (fam==1||fam==2)) ++family_known;
    row(c,"prediction_audit");
    std::cout<<",\"b2_candidates\":["<<b2[0].count<<','<<b2[1].count
             <<"],\"b4_candidates\":["<<b4[0].count<<','<<b4[1].count
             <<"],\"b5_one_probe_mapping_mask\":"<<fam
             <<",\"b2_predictions\":[";prediction(audit2[0]);std::cout<<',';
    prediction(audit2[1]);std::cout<<"],\"b3_direct_two_receipt_predictions\":[";
    prediction(audit3[0]);std::cout<<',';prediction(audit3[1]);
    std::cout<<"],\"b3_same_information_teaching_cost\":2,\"b4_predictions\":[";
    prediction(audit4[0]);std::cout<<',';prediction(audit4[1]);
    std::cout<<"],\"ok\":"<<(predicts?"true":"false");finish();
    if (!predicts) return fail(c,"prediction_mismatch");

    // The raw target is constructed only after the prediction commitment.
    const Values goal=c.reverse_goal?Values{{5,7,2,9}}:Values{{2,9,5,7}};
    row(c,"goal_disclosed");std::cout<<",\"goal\":";vector(goal);
    std::cout<<",\"paid\":2,\"mask\":3";finish();
    const Plan chosen=frozen.plan(x,goal);
    const Plan p2=robust_plan(b2,x,goal,b2_virtual);
    const Plan p4=robust_plan(b4,x,goal,b4_virtual);
    // B3 direct recomposition and B4 singleton recomposition are the
    // same computation when both maps are uniquely position-matched.
    const Plan p3=(b4[0].count==1&&b4[1].count==1)?p4:decode(0);
    const Plan p5=family_plan(fam,x,goal);
    const Handle reverse_handle=c.swap?1:0, rotate_handle=c.swap?0:1;
    const Plan expected=c.ambiguous?Plan{false,0,0,{{none,none}}}:
        Plan{true,2,1,c.reverse_goal?std::array<Handle,2>{{rotate_handle,reverse_handle}}:
                                    std::array<Handle,2>{{reverse_handle,rotate_handle}}};
    const bool correct=same(chosen,expected)&&same(chosen,p2)&&same(chosen,p3)&&same(chosen,p4)&&
        same(chosen,p5)&&same(frozen.snapshot(),fixed);
    if (same(chosen,p2)) ++latest_ties;
    if (same(chosen,p3)) ++b3_ties;
    if (same(chosen,p4)) ++b4_ties;
    row(c,"ordered_plan_committed");std::cout<<",\"plan\":";plan(chosen);
    std::cout<<",\"b2\":";plan(p2);
    std::cout<<",\"b3_direct_recomposition\":";plan(p3);
    std::cout<<",\"b4\":";plan(p4);
    std::cout<<",\"b5\":";plan(p5);
    std::cout<<",\"b5_hypothetical_probe_calls\":1,\"b5_hypothetical_apply_calls\":"<<(c.ambiguous?0:2)
             <<",\"b5_hypothetical_total_calls\":"<<(c.ambiguous?1:3)
             <<",\"ok\":"<<(correct?"true":"false");finish();
    if (!correct) return fail(c,"plan_mismatch");

    if (c.ambiguous) {
        if (source.paid()!=2 || source.own()!=x || !same(frozen.snapshot(),fixed))
            return fail(c,"negative_custody");
        row(c,"unknown_abstain");
        std::cout<<",\"heldout_actions\":0,\"paid\":2,\"task_success\":false";
        finish();++negatives;++completed;return true;
    }

    // Source accepts a complete ordered pair once. No alternate after
    // seeing the actual first effect; neither receipt is sent to learner.
    if (!source.commit_pair(chosen.handles)) return fail(c,"pair_authority");
    Values expected_before=x;
    for (Byte j=0;j<2;++j) {
        Receipt r{};
        const Handle h=chosen.handles[j];
        const Byte mask=source.mask();
        if (mask!=Byte(1u<<h)||source.own()!=expected_before||
            !source.apply_next(r)) return fail(c,"application_authority");
        ++task_calls;
        const bool genuine=valid(r,h,Byte(3+j),expected_before,c.swap,source);
        row(c,"actual_application");
        std::cout<<",\"step\":"<<u(Byte(j+1))<<",\"pre_mask\":"<<u(mask)
                 <<",\"post_mask\":"<<u(source.mask())<<",\"receipt\":";
        receipt(r);
        std::cout<<",\"paid\":"<<u(source.paid())<<",\"genuine\":"
                 <<(genuine?"true":"false");finish();
        if (!genuine || !same(frozen.snapshot(),fixed)) return fail(c,"application_mismatch");
        expected_before=r.after;
    }
    if (source.own()!=goal || source.paid()!=4 || source.mask()!=0)
        return fail(c,"actual_final_mismatch");
    row(c,"actual_goal_reached");
    std::cout<<",\"final\":";vector(source.own());
    std::cout<<",\"paid\":4,\"task_success\":true";finish();
    ++positives;++completed;return true;
}
} // namespace

int main() {
    for (const Case& c:cases) if (!run(c)) break;
    const bool ok=failures==0&&roots==6&&completed==6&&positives==4&&negatives==2&&
        teaching_calls==12&&task_calls==8&&known_predictions==8&&unknown_predictions==4&&
        b3_ties==6&&b4_ties==6&&latest_ties==6&&family_known==4;
    std::cout<<"{\"summary\":true,\"roots\":"<<roots<<",\"completed\":"<<completed
             <<",\"positive_goals\":"<<positives<<",\"negative_abstentions\":"<<negatives
             <<",\"teaching_calls\":"<<teaching_calls<<",\"heldout_calls\":"<<task_calls
             <<",\"actual_calls\":"<<teaching_calls+task_calls
             <<",\"known_predictions\":"<<known_predictions
             <<",\"unknown_predictions\":"<<unknown_predictions
             <<",\"baseline_latest_ties\":"<<latest_ties<<",\"baseline_b3_ties\":"<<b3_ties
             <<",\"baseline_b4_ties\":"<<b4_ties
             <<",\"family_one_probe_known\":"<<family_known
             <<",\"b2_virtual_index_evaluations\":"<<b2_virtual
             <<",\"b4_virtual_index_evaluations\":"<<b4_virtual
             <<",\"b5_virtual_index_evaluations\":"<<b5_virtual
             <<",\"learner_virtual_evaluations_static_if_success\":32"
             <<",\"current_only_theory_max_goals\":2,\"memory_bytes\":"<<sizeof(Memory)
             <<",\"learner_bytes\":"<<sizeof(Learner)<<",\"receipt_bytes\":"<<sizeof(Receipt)
             <<",\"source_bytes\":"<<sizeof(Source)<<",\"bank_bytes_each\":"<<sizeof(Bank)
             <<",\"records\":"<<records<<",\"failures\":"<<failures
             <<",\"ok\":"<<(ok?"true":"false")<<"}\n"<<std::flush;
    return ok?0:1;
}
