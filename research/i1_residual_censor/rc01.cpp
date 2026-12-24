// Standalone pure value test; original native learning class, no world or IPC.
#include "delayed_residual.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

using Model=genesis::research::HorizonResidual<2>;
using Opt=std::optional<double>;
constexpr double parent_offset=.75;
constexpr double first_base=1.25, second_base=.75;
constexpr double tolerance=1e-10;

void need(bool ok,const char* why) { if(!ok) throw std::runtime_error(why); }
void near(double actual,double expected,const char* why) {
    need(std::isfinite(actual) && std::abs(actual-expected)<=tolerance,why);
}
void match(const Opt& actual,const Opt& expected,const char* why) {
    need(bool(actual)==bool(expected),why);
    if(actual) near(*actual,*expected,why);
}
void print_opt(const Opt& x) { if(x) std::cout<<*x; else std::cout<<"NA"; }
double clip(double b) { return std::max(0.,std::min(1.,b)); }

// Oracle: one nonzero feature x=1 and ridge .01 => exact rational gain 100/101.
// Origin fast/slow slots are both zero for the first training row; their fitted
// coefficients remain zero, even when the current preforecast averages change.
double raw_p2(double acquired_y1) {
    return clip(second_base+(acquired_y1-first_base)*100./101.);
}
double clipped_p2(double acquired_y1) {
    return clip(second_base+(acquired_y1-clip(first_base))*100./101.);
}
double guard_p2(double acquired_y1) {
    if(acquired_y1==1. && clip(first_base)==acquired_y1) return clip(second_base);
    need(acquired_y1>0. && acquired_y1<1.,"guard outside stated scope");
    return raw_p2(acquired_y1);
}
Model::TimedOrigin origin(Model::Time tick,double anchor) {
    Model::Features f{};f[0]=1.;
    return Model::TimedOrigin(Model::Origin{f,anchor,parent_offset},tick,{tick+2,tick+2});
}
Model::Measurement reading(std::uint64_t t,double y) {
    const auto cut=static_cast<Model::Time>(t);
    return {t,y,Model::Bounds{cut,cut,cut}};
}
const char* named(Model::Feedback f) {
    if(f==Model::Feedback::Applied) return "Applied";
    if(f==Model::Feedback::NoOrigin) return "NoOrigin";
    return "Unexpected";
}
Model::Result cut(Model& model,const char* name,std::uint64_t t,
                  const std::optional<Model::Measurement>& y,
                  const std::optional<Model::TimedOrigin>& o,
                  Model::Feedback feedback,Opt prediction,Opt scored,std::uint64_t updates) {
    const auto r=model.advance_timed(t,static_cast<Model::Time>(t),y,o);
    std::cout<<"CUT\t"<<name<<'\t'<<t<<'\t';
    print_opt(y ? Opt(y->value) : std::nullopt);std::cout<<'\t';
    if(y) std::cout<<y->bounds->earliest<<':'<<y->bounds->latest<<':'<<y->bounds->available_by;
    else std::cout<<"NA";
    std::cout<<'\t';
    if(o) std::cout<<o->target.first<<':'<<o->target.last;else std::cout<<"NA";
    std::cout<<'\t'<<named(r.feedback)<<'\t';print_opt(r.prediction);std::cout<<'\t';
    print_opt(r.scored_prediction);std::cout<<'\t'<<model.learned()<<std::endl;
    need(r.feedback==feedback,"feedback mismatch");
    match(r.prediction,prediction,"prediction mismatch");
    match(r.scored_prediction,scored,"issued score mismatch");
    need(model.learned()==updates,"learned count mismatch");
    return r;
}
struct Prefix {
    Model model;
    double first_label{},score1{},forecast2{};
};
Prefix prefix(const char* name,double first_label) {
    Prefix p;
    p.first_label=first_label;
    const auto a=cut(p.model,name,0,std::nullopt,origin(0,.5),Model::Feedback::NoOrigin,
                     clip(first_base),std::nullopt,0);
    cut(p.model,name,1,std::nullopt,std::nullopt,Model::Feedback::NoOrigin,
        std::nullopt,std::nullopt,0);
    const auto b=cut(p.model,name,2,reading(2,first_label),origin(2,0.),Model::Feedback::Applied,
                     raw_p2(first_label),a.prediction,1);
    p.score1=*b.scored_prediction;p.forecast2=*b.prediction;
    cut(p.model,name,3,std::nullopt,std::nullopt,Model::Feedback::NoOrigin,
        std::nullopt,std::nullopt,1);
    return p;
}
double terminal(Prefix& p,const char* name,double y2) {
    const auto r=cut(p.model,name,4,reading(4,y2),std::nullopt,Model::Feedback::Applied,
                     std::nullopt,p.forecast2,2);
    return *r.scored_prediction;
}
double score(const char* branch,const char* policy,double y1,double y2,double p1,double p2) {
    const auto a=std::abs(y1-p1),b=std::abs(y2-p2);
    std::cout<<"SCORE\t"<<branch<<'\t'<<policy<<'\t'<<y1<<'\t'<<y2<<'\t'
             <<p1<<'\t'<<p2<<'\t'<<a<<'\t'<<b<<'\t'<<a+b<<std::endl;
    return a+b;
}
void comparisons(const Prefix& p,const char* branch,double y2,double score2,
                 double want_native,double want_fixed,double want_guard,double want_clipped) {
    const double y1=p.first_label, s1=p.score1;
    const auto native=score(branch,"native_issued",y1,y2,s1,score2);
    const auto fixed=score(branch,"fixed",y1,y2,clip(first_base),clip(second_base));
    const auto guard=score(branch,"analytic_guard",y1,y2,clip(first_base),guard_p2(y1));
    const auto naive=score(branch,"clipped_equality",y1,y2,clip(first_base),clipped_p2(y1));
    near(native,want_native,"native total AE");near(fixed,want_fixed,"fixed total AE");
    near(guard,want_guard,"guard total AE");near(naive,want_clipped,"naive total AE");
}
int main() try {
    std::cout<<std::setprecision(17);
    std::cout<<"CUT_HEADER\tsequence\ttick\treading\tacq/available\ttarget\tfeedback\tprediction\tscored_issued\tlearned\n";
    std::cout<<"SCORE_HEADER\tbranch\tpolicy\ty1\ty2\tp1\tp2\tAE1\tAE2\tAE_sum\n";
    // Evaluator-defined known clip law. Two endpoint worlds provide exactly
    // the same first label. No hidden delta is provided to any policy.
    const double z0=0.,z1=-.25,z2=-.5;
    const double endpoint_y=clip(first_base+z0);
    need(endpoint_y==1. && endpoint_y==clip(first_base+z1),"same endpoint prefix");
    auto shared=prefix("endpoint_prefix",endpoint_y);
    auto a=shared,b=shared; // counterfactual fork of one accepted prefix only
    need(shared.model.learned()==1 && a.forecast2==b.forecast2,"branch forecast mismatch");
    const double ya=clip(second_base+z0),yb=clip(second_base+z1);
    const double pa=terminal(a,"endpoint_d0",ya),pb=terminal(b,"endpoint_dminus025",yb);
    need(pa==pb && pa==shared.forecast2 && shared.model.learned()==1,"shared fork changed");
    comparisons(a,"endpoint_d0",ya,pa,.25*100./101.,0.,0.,0.);
    comparisons(b,"endpoint_dminus025",yb,pb,.25/101.,.25,.25,.25);

    auto c=prefix("interior_prefix",clip(first_base+z2));
    const double yc=clip(second_base+z2),pc=terminal(c,"interior_dminus05",yc);
    comparisons(c,"interior_dminus05",yc,pc,.25+.5/101.,.75,.25+.5/101.,.25+.5-.25*100./101.);
    std::cout<<"SUMMARY\tinitial_sequences=2\tterminal_branches=3\tnative_cut_calls=11"
             <<"\tunique_native_due_receipts=5\tbranch_scores_per_policy=6"
             <<"\tpolicies=4\tshared_endpoint_prefix=1\tmodel_bytes="<<sizeof(Model)
             <<"\tprepared_bytes="<<sizeof(Prefix)<<"\tadditional_fork_copies=2\tpass=1\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr<<"FAIL "<<e.what()<<'\n';return 1;
}
