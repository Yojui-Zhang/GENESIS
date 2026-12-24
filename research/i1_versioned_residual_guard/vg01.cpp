#include "delayed_residual.hpp" // production/research header unchanged
#include <iomanip>
#include <iostream>
#include <type_traits>

using Model = genesis::research::DelayedResidual;
using O = Model::TimedOrigin;
using M = Model::Measurement;
using B = Model::Bounds;
using F = Model::Feedback;
using R = Model::Result;
using T = Model::Time;

static void need(bool x) { if (!x) throw std::logic_error("VG01 invariant"); }
static bool near(std::optional<double> v,double w) { return v && std::abs(*v-w)<=1e-10; }
static bool equal(const R& a,const R& b) {
    return a.prediction==b.prediction && a.feedback==b.feedback &&
        a.scored_prediction==b.scored_prediction;
}
struct Receipt {
    std::uint64_t t;
    R old,newer;
    bool shared_uncertain;
    std::optional<T> upper;
    std::uint64_t nold,nnew;
};
static bool equal(const Receipt& a,const Receipt& b) {
    return a.t==b.t && equal(a.old,b.old) && equal(a.newer,b.newer) &&
        a.shared_uncertain==b.shared_uncertain && a.upper==b.upper &&
        a.nold==b.nold && a.nnew==b.nnew;
}
enum class Due { None, Old, New };

// This is one single-threaded, synthetic, already scoped two-version fixture.
// It does not authenticate a source, discover a version, or grant an action.
struct Pair {
    Model old,newer;
    std::optional<T> upper;
    std::optional<Receipt> published;

    Receipt cut(std::uint64_t t,T now,Due owner,std::optional<M> measurement,
                const std::optional<O>& old_origin,const std::optional<O>& new_origin);
};
static_assert(std::is_nothrow_copy_assignable<Model>::value);
static_assert(std::is_nothrow_copy_assignable<Pair>::value);
static_assert(std::is_nothrow_copy_constructible<Receipt>::value);

Receipt Pair::cut(std::uint64_t t,T now,Due owner,std::optional<M> measurement,
                  const std::optional<O>& old_origin,const std::optional<O>& new_origin) {
    // Preserve original malformed-input rejection before any suppression.
    bool overlap=false;
    if (measurement) {
        if (owner==Due::None || measurement->target_tick!=t)
            throw std::invalid_argument("wrong synthetic target");
        if (measurement->bounds) {
            const auto& b=*measurement->bounds;
            if (b.earliest>b.latest || b.latest>b.available_by)
                throw std::invalid_argument("invalid synthetic interval");
            overlap=upper && b.earliest<=*upper;
        }
    }
    // The local stage includes its watermark. No caller-visible return until
    // both pristine native calls succeeded and the no-throw assignment ended.
    Pair next=*this;
    const auto admitted=overlap?std::optional<M>{}:measurement;
    const auto a=next.old.advance_timed(t,now,owner==Due::Old?admitted:std::nullopt,old_origin);
    if(a.feedback==F::Applied) {
        need(admitted && admitted->bounds && owner==Due::Old);
        next.upper=admitted->bounds->latest;
    }
    const auto b=next.newer.advance_timed(t,now,owner==Due::New?admitted:std::nullopt,new_origin);
    if(b.feedback==F::Applied) {
        need(admitted && admitted->bounds && owner==Due::New);
        next.upper=admitted->bounds->latest;
    }
    if(overlap) need((owner==Due::Old?a:b).feedback==F::Missing);
    // An overlap is deliberately distinct from the native omitted reading.
    Receipt result{t,a,b,overlap,next.upper,next.old.learned(),next.newer.learned()};
    next.published=result;
    *this=next;
    return result;
}

static const char* name(F f) {
    switch(f) {
    case F::NoOrigin:return "NoOrigin";
    case F::Missing:return "Missing";
    case F::Uncertain:return "Uncertain";
    case F::Late:return "Late";
    case F::OutsideTarget:return "OutsideTarget";
    case F::Applied:return "Applied";
    }
    throw std::logic_error("invalid feedback");
}
static void opt(std::optional<double> v) {
    if(v) std::cout<<*v; else std::cout<<"none";
}
static void result(const Receipt& r) {
    std::cout<<"commit t="<<r.t<<" count="<<r.nold<<'/'<<r.nnew<<" upper=";
    if(r.upper) std::cout<<*r.upper; else std::cout<<"none";
    std::cout<<" old="<<name(r.old.feedback)<<" p=";opt(r.old.prediction);
    std::cout<<" score=";opt(r.old.scored_prediction);
    std::cout<<" new="<<name(r.newer.feedback)<<" p=";opt(r.newer.prediction);
    std::cout<<" score=";opt(r.newer.scored_prediction);
    std::cout<<" shared_uncertain="<<r.shared_uncertain<<'\n';
}
static O origin(double anchor,T ready,T lo,T hi) {
    return O{Model::Origin{{1.},anchor,0.},ready,{lo,hi}};
}

int main() {
    Pair tested,clean;
    std::cout<<std::setprecision(17);
    std::cout<<"sizeof model="<<sizeof(Model)<<" pair_raw="<<2*sizeof(Model)
             <<" receipt="<<sizeof(Receipt)<<" pair_state="<<sizeof(Pair)
             <<" live_plus_stage="<<2*sizeof(Pair)
             <<" harness_two_live_plus_stage="<<3*sizeof(Pair)<<'\n';
    auto step=[&](std::uint64_t t,Due d,std::optional<M> m,std::optional<O> o,std::optional<O> n) {
        const T now=static_cast<T>(10*t);
        const Receipt a=tested.cut(t,now,d,m,o,n);
        const Receipt b=clean.cut(t,now,d,m,o,n);
        need(equal(a,b) && tested.published && clean.published &&
             equal(a,*tested.published) && equal(b,*clean.published));
        result(a);
        return a;
    };
    const auto a=step(0,Due::None,{},origin(.125,0,11,30),{});
    need(a.old.feedback==F::NoOrigin && near(a.old.prediction,.125) &&
         !a.newer.prediction && !a.upper && a.nold==0 && a.nnew==0);
    const auto b=step(1,Due::None,{},{},origin(.625,10,11,30));
    need(b.newer.feedback==F::NoOrigin && near(b.newer.prediction,.625) &&
         !b.old.prediction && !b.upper && b.nold==0 && b.nnew==0);
    const M x{2,.375,B{15,15,16}};
    const O bad=origin(-1.,20,31,40);
    const auto before=*tested.published;
    bool rejected=false;
    try {
        (void)tested.cut(2,20,Due::Old,x,{},bad);
    } catch (const std::domain_error&) { rejected=true; }
    need(rejected && tested.old.learned()==0 && tested.newer.learned()==0 &&
         !tested.upper && tested.published && equal(before,*tested.published) &&
         clean.published && equal(*tested.published,*clean.published));
    std::cout<<"rejected t=2 domain_error count=0/0 upper=none published=t"
             <<tested.published->t<<" full_receipt_unchanged=1 no_cut_result=1\n";

    const auto c=step(2,Due::Old,x,{},origin(.625,20,31,40));
    need(c.old.feedback==F::Applied && near(c.old.scored_prediction,.125) &&
         c.newer.feedback==F::NoOrigin && near(c.newer.prediction,.625) &&
         !c.shared_uncertain && c.upper==15 && c.nold==1 && c.nnew==0);

    const M repeated{3,.375,B{15,15,16}};
    const auto d=step(3,Due::New,repeated,{},{});
    need(d.shared_uncertain && d.newer.feedback==F::Missing && !d.newer.scored_prediction &&
         d.old.feedback==F::NoOrigin && d.upper==15 && d.nold==1 && d.nnew==0);

    const M y{4,.5,B{35,35,36}};
    const auto e=step(4,Due::New,y,{},origin(.625,40,51,60));
    need(e.newer.feedback==F::Applied && near(e.newer.scored_prediction,.625) &&
         near(e.newer.prediction,405./808.) && !e.shared_uncertain &&
         e.upper==35 && e.nold==1 && e.nnew==1);
    const auto f=step(5,Due::None,{},{},{});
    need(f.old.feedback==F::NoOrigin && f.newer.feedback==F::NoOrigin &&
         !f.shared_uncertain && f.upper==35 && f.nold==1 && f.nnew==1);
    const auto g=step(6,Due::New,{},{},{});
    need(g.newer.feedback==F::Missing && !g.shared_uncertain && !g.newer.scored_prediction &&
         g.upper==35 && g.nold==1 && g.nnew==1);
    std::cout<<"clean_reference_all_7_cuts_equal=1 committed_cuts=7 failed_attempts=1"
             <<" forecast_count=4 actual_scores=2 shared_uncertain=1 true_missing=1"
             <<" distinct_applied_acquisitions=2\n";
}
