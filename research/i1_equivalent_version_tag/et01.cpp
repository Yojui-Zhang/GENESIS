#include "delayed_residual.hpp"
#include <iomanip>
#include <iostream>
#include <type_traits>

using Model = genesis::research::DelayedResidual;
using O=Model::TimedOrigin;
using R=Model::Result;
using M=Model::Measurement;
using B=Model::Bounds;
using F=Model::Feedback;
using T=Model::Time;
enum class Label: std::uint8_t { A, B };

static void need(bool v) { if(!v) throw std::logic_error("ET01 invariant"); }
static bool near(std::optional<double> v,double y) { return v && std::abs(*v-y)<=1e-10; }
static bool equal(const R& a,const R& b) {
    return a.prediction==b.prediction && a.feedback==b.feedback &&
           a.scored_prediction==b.scored_prediction;
}
static constexpr Model::Features feat(unsigned x) { Model::Features f{}; f[0]=x;return f; }
static constexpr Model::Features other_feat(unsigned x) { return feat(1-x); }
static constexpr double parent(unsigned x) { return x/8.; }
static constexpr double other_parent(unsigned) { return .125; }
static_assert(parent(1)==other_parent(1) && parent(0)!=other_parent(0));

using Parent=double(*)(unsigned);
using Features=Model::Features(*)(unsigned);
struct Contract {
    Parent offset;
    Features features;
    const int* stream;
};
static const int source0=0,source1=1;
static const Contract canonical{parent,feat,&source0};
static const Contract changed_parent{other_parent,feat,&source0};
static const Contract changed_feature{parent,other_feat,&source0};
static const Contract changed_source{parent,feat,&source1};

struct Input { unsigned x; double anchor; Model::Window target; };
static std::optional<O> origin(T cut, const std::optional<Input>& q) {
    if (!q) return {};
    if(q->x>1) throw std::invalid_argument("synthetic bit domain");
    return O{Model::Origin{canonical.features(q->x),q->anchor,canonical.offset(q->x)},
             cut,q->target};
}
struct TaggedResult {
    R raw;
    std::optional<Label> due,issued;
};
static bool equal(const TaggedResult& a,const TaggedResult& b) {
    return equal(a.raw,b.raw) && a.due==b.due && a.issued==b.issued;
}

// One stream and one immutable execution contract. External report labels
// do not identify a real model or confer permission.
struct Tagged {
    Model core;
    std::array<std::optional<Label>,2> pending{};
    TaggedResult advance(std::uint64_t t,T cut,const Contract* proven,bool permitted,
                         Label label,std::optional<M> m,std::optional<Input> q) {
        if(proven!=&canonical) throw std::invalid_argument("synthetic contract not proven");
        if(!permitted) throw std::invalid_argument("synthetic use not permitted");
        const auto due=pending[t%2];
        const auto issued=q?std::optional<Label>{label}:std::nullopt;
        const R r=core.advance_timed(t,cut,m,origin(cut,q));
        // Native advance was successful. Only now retire old/assign new tag.
        // This fixed-size assignment and returned record cannot throw.
        pending[t%2]=issued;
        return {r,due,issued};
    }
};
static_assert(std::is_nothrow_copy_assignable<std::optional<Label>>::value);
static_assert(std::is_nothrow_copy_constructible<TaggedResult>::value);
static_assert(sizeof(Tagged)<=4096);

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
static char tag(std::optional<Label> l) { return !l?'-':*l==Label::A?'A':'B'; }
static void val(std::optional<double> v) {
    if(v) std::cout<<*v; else std::cout<<"none";
}

struct Counts { int issued=0, scored=0, missing=0, uncertain=0; };
int main() {
    Tagged candidate;
    Model direct,cold_a,cold_b;
    std::optional<TaggedResult> last;
    std::array<Counts,2> counts{};
    double ae=0,cold_ae=0;
    int direct_equal=0,cold_scored=0;
    std::cout<<std::setprecision(17)
             <<"sizeof model="<<sizeof(Model)<<" tags="<<sizeof(candidate.pending)
             <<" tagged_model="<<sizeof(Tagged)<<" result="<<sizeof(TaggedResult)
             <<" cold_raw_pair="<<2*sizeof(Model)
             <<" tagged_plus_native_stage="<<sizeof(Tagged)+sizeof(Model)<<'\n';
    const Input q01{1,.125,{11,30}}, q2{1,.125,{31,40}}, q4{0,.125,{51,60}};
    const M x{2,.5,B{15,15,16}}, repeat{3,.5,B{15,15,16}}, y{4,.625,B{35,35,36}};

    auto step=[&](unsigned t,Label l,std::optional<M> m,std::optional<Input> q,
                  std::optional<Label> expected_due) {
        const T cut=T(10*t);
        const TaggedResult a=candidate.advance(t,cut,&canonical,true,l,m,q);
        last=a;
        const auto o=origin(cut,q);
        const R r=direct.advance_timed(t,cut,m,o);
        need(equal(a.raw,r) && candidate.core.learned()==direct.learned());
        direct_equal++;
        need(a.due==expected_due);
        const bool old_due=a.due==Label::A, new_due=a.due==Label::B;
        const bool cold_duplicate=t==3;
        const R ca=cold_a.advance_timed(t,cut,old_due?m:std::nullopt,
                                             l==Label::A?o:std::nullopt);
        const R cb=cold_b.advance_timed(t,cut,new_due&&!cold_duplicate?m:std::nullopt,
                                             l==Label::B?o:std::nullopt);
        const R& cold_due=old_due?ca:cb;
        const auto cold_p=l==Label::A?ca.prediction:cb.prediction;
        if(a.issued) counts[static_cast<unsigned>(*a.issued)].issued++;
        if(a.due) {
            auto& c=counts[static_cast<unsigned>(*a.due)];
            if(a.raw.feedback==F::Applied) {
                need(m && a.raw.scored_prediction && cold_due.scored_prediction &&
                     cold_due.feedback==F::Applied);
                c.scored++;cold_scored++;
                ae+=std::abs(m->value-*a.raw.scored_prediction);
                cold_ae+=std::abs(m->value-*cold_due.scored_prediction);
            } else if(a.raw.feedback==F::Missing) {
                need(!a.raw.scored_prediction);c.missing++;
            } else if(a.raw.feedback==F::Uncertain) {
                need(!a.raw.scored_prediction);c.uncertain++;
            } else need(false);
        } else need(a.raw.feedback==F::NoOrigin && !a.raw.scored_prediction);
        if(cold_duplicate) need(!cold_due.scored_prediction && cold_due.feedback==F::Missing);
        std::cout<<"cut="<<t<<" due="<<tag(a.due)<<" issued="<<tag(a.issued)
                 <<" feedback="<<name(a.raw.feedback)<<" p=";val(a.raw.prediction);
        std::cout<<" score=";val(a.raw.scored_prediction);
        std::cout<<" cold_p=";val(cold_p);
        std::cout<<" cold_score=";val(cold_due.scored_prediction);
        std::cout<<" cold_feedback="<<name(cold_due.feedback)
                 <<" cold_shared_excluded="<<cold_duplicate
                 <<" native_learned="<<candidate.core.learned()
                 <<" cold_counts="<<cold_a.learned()<<'/'<<cold_b.learned()<<'\n';
        return a;
    };

    const auto first=step(0,Label::A,{},q01,{});
    need(near(first.raw.prediction,.25));
    const auto snapshot=candidate.pending;
    const auto published=*last;
    auto reject_contract=[&](const Contract* c,bool permission,const char* why) {
        bool refused=false;
        try { (void)candidate.advance(1,10,c,permission,Label::B,{},q01); }
        catch(const std::invalid_argument&) { refused=true; }
        need(refused && candidate.pending==snapshot && candidate.core.learned()==0 &&
             equal(*last,published));
        std::cout<<"rejected cut=1 "<<why<<" tags_unchanged=1 last_unchanged=1 learned=0\n";
    };
    reject_contract(&changed_parent,true,"parent_diff_at_other_input");
    reject_contract(&changed_feature,true,"feature_diff");
    reject_contract(&changed_source,true,"source_diff");
    reject_contract(&canonical,false,"permission_not_proven");
    reject_contract(nullptr,true,"contract_unknown");
    const auto second=step(1,Label::B,{},q01,{});
    need(near(second.raw.prediction,.25));
    const auto pending_before=candidate.pending;
    const auto visible_before=*last;
    bool native_rejected=false;
    try { (void)candidate.advance(2,20,&canonical,true,Label::B,x,Input{1,-1.,{31,40}}); }
    catch(const std::domain_error&) { native_rejected=true; }
    need(native_rejected && candidate.core.learned()==0 &&
         candidate.pending==pending_before && equal(*last,visible_before));
    std::cout<<"rejected cut=2 native_domain_error tags_unchanged=1 last_unchanged=1 learned=0\n";
    const auto third=step(2,Label::B,x,q2,Label::A);
    need(third.raw.feedback==F::Applied && near(third.raw.scored_prediction,.25) &&
         near(third.raw.prediction,.25+.25/1.01) && candidate.core.learned()==1);
    const auto fourth=step(3,Label::B,repeat,{},Label::B);
    need(fourth.raw.feedback==F::Uncertain && candidate.core.learned()==1);
    const auto fifth=step(4,Label::B,y,q4,Label::B);
    need(fifth.raw.feedback==F::Applied && fifth.raw.scored_prediction==third.raw.prediction &&
         candidate.core.learned()==2);
    step(5,Label::B,{},{},{});
    const auto final=step(6,Label::B,{},{},Label::B);
    need(final.raw.feedback==F::Missing && candidate.pending[0]==std::nullopt &&
         candidate.pending[1]==std::nullopt && candidate.core.learned()==2);
    need(counts[0].issued==1 && counts[0].scored==1 && !counts[0].missing && !counts[0].uncertain &&
         counts[1].issued==3 && counts[1].scored==1 && counts[1].missing==1 && counts[1].uncertain==1);
    need(cold_a.learned()==1 && cold_b.learned()==1 && cold_scored==2 && direct_equal==7);
    need(std::abs(ae-(.25+.625-(.25+.25/1.01)))<=1e-10 &&
         std::abs(cold_ae-.625)<=1e-10);
    for (unsigned i=0;i<2;++i) {
        const auto& c=counts[i];
        std::cout<<"label="<<(i?'B':'A')<<" issued="<<c.issued<<" scored="<<c.scored
                 <<" uncertain="<<c.uncertain<<" missing="<<c.missing<<'\n';
    }
    std::cout<<"direct_equal="<<direct_equal<<" tag_abs_error="<<ae
             <<" cold_abs_error="<<cold_ae<<" cold_scored="<<cold_scored<<'\n';
}
