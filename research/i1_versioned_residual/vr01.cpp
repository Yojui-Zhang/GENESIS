#include "delayed_residual.hpp" // unmodified native research control
#include <iomanip>
#include <iostream>
#include <string_view>

using Model = genesis::research::DelayedResidual;
using F = Model::Feedback;
using O = Model::TimedOrigin;
using M = Model::Measurement;
using B = Model::Bounds;
using R = Model::Result;

static void require(bool valid) {
    if (!valid) throw std::logic_error("VR01 invariant");
}
static const char* name(F f) {
    switch(f) {
        case F::NoOrigin: return "NoOrigin";
        case F::Missing: return "Missing";
        case F::Uncertain: return "Uncertain";
        case F::Late: return "Late";
        case F::OutsideTarget: return "OutsideTarget";
        case F::Applied: return "Applied";
    }
    throw std::logic_error("unexpected feedback");
}
static void value(const std::optional<double>& v) {
    if (v) std::cout << *v;
    else std::cout << '-';
}
static void emit(const char* kind, const char* arm, int t, int issued, int due,
                 const std::optional<double>& p, const std::optional<double>& scored,
                 F f, const char* raw0, const char* raw1,
                 std::uint64_t n0, std::uint64_t n1) {
    std::cout << kind << '\t' << arm << '\t' << t << '\t' << issued << '\t' << due << '\t';
    value(p); std::cout << '\t'; value(scored);
    std::cout << '\t' << name(f) << '\t' << raw0 << '\t' << raw1
              << '\t' << n0 << '\t' << n1 << '\n';
}
static bool issued_main(int t) { return t==0 || t==1 || t==2 || t==4; }
static std::optional<O> origin(bool active, Model::Time cut, double offset, bool overlap) {
    if (!active) return {};
    return O{Model::Origin{{1.},.25,offset},cut,
             overlap ? Model::Window{11,30} : Model::Window{cut+19,cut+20}};
}

static void fixture(const char* kind, int switch_at, double next_offset, bool overlap) {
    Model mixed, old, fresh;
    const int last = overlap ? 3 : 6;
    for (int t=0;t<=last;++t) {
        const bool has_origin = overlap ? (t==0 || t==1) : issued_main(t);
        const bool has_due = t>=2 && (overlap ? (t-2<=1) : issued_main(t-2));
        const int issued_version = !has_origin ? -1 : t>=switch_at ? 1 : 0;
        const int due_version = !has_due ? -1 : t-2>=switch_at ? 1 : 0;
        const auto cut = Model::Time{10*t};
        const auto o = origin(has_origin,cut,issued_version==1 ? next_offset : 0.,overlap);
        std::optional<M> m;
        if (overlap && (t==2 || t==3)) m=M{std::uint64_t(t),.5,B{15,15,16}};
        else if (!overlap && (t==2 || t==4))
            m=M{std::uint64_t(t),t==2?.5:.625,B{cut-1,cut-1,cut}};
        require(!m || has_due);
        const R r=mixed.advance_timed(t,cut,m,o);
        const R a=old.advance_timed(t,cut,due_version==0?m:std::nullopt,
                                         issued_version==0?o:std::nullopt);
        const R b=fresh.advance_timed(t,cut,due_version==1?m:std::nullopt,
                                           issued_version==1?o:std::nullopt);
        require(!a.prediction || issued_version==0);
        require(!b.prediction || issued_version==1);
        require(!a.scored_prediction || due_version==0);
        require(!b.scored_prediction || due_version==1);
        require(a.feedback==F::NoOrigin || due_version==0);
        require(b.feedback==F::NoOrigin || due_version==1);
        const auto p=issued_version==1?b.prediction:a.prediction;
        const auto scored=due_version==1?b.scored_prediction:a.scored_prediction;
        const F f=due_version==1?b.feedback:a.feedback;
        emit(kind,"mixed",t,issued_version,due_version,r.prediction,r.scored_prediction,
             r.feedback,name(r.feedback),"-",mixed.learned(),0);
        emit(kind,"isolated",t,issued_version,due_version,p,scored,f,
             name(a.feedback),name(b.feedback),old.learned(),fresh.learned());
        if (switch_at>last) // Same parent version should NOT cause a reset.
            require(r.prediction==p && r.scored_prediction==scored && r.feedback==f &&
                    mixed.learned()==old.learned() && fresh.learned()==0);
    }
}

int main() {
    std::cout << std::setprecision(17);
    std::cout << "sizeof_model\t" << sizeof(Model) << "\t" << 2*sizeof(Model)
              << "\t" << 3*sizeof(Model) << '\n';
    fixture("changed",2,.25,false);
    fixture("same",7,0.,false);
    fixture("equivalent",2,0.,false);
    fixture("overlap",1,0.,true);
}
