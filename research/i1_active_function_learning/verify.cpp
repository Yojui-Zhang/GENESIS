// FL02-A: evaluator-only literal expectations and counterfactual arithmetic.
// No alternative baseline invokes Source or receives a manufactured receipt.
#include "source.hpp"
#include "learner.hpp"
#include <iostream>

namespace {
using namespace fl02;
constexpr Token A=3,B=0,C=4,D=1,E=2,none=255;
constexpr TeachVec initial{{A,B,C,D}};
constexpr Menu menu{{Triplet{{A,E,B}},Triplet{{B,E,A}}}};
constexpr Triplet U{{E,C,D}},K{{C,D,E}},empty{{none,none,none}};
struct Case {
    bool h,e,u;
    Byte selected;
    Triplet query_result,final_result;
};
constexpr Case cases[]={
    {false,false,true, 0,{{B,A,E}},{{D,E,C}}},
    {false,false,false,none,empty,{{D,C,E}}},
    {false,true,true, 0,{{E,B,A}},{{E,D,C}}},
    {false,true,false,none,empty,{{D,E,C}}},
    {true,false,true, 1,{{A,B,E}},{{C,E,D}}},
    {true,false,false,none,empty,{{C,D,E}}},
    {true,true,true, 1,{{E,A,B}},{{E,C,D}}},
    {true,true,false,none,empty,{{C,E,D}}}
};

unsigned records=0, done=0, teachings=0, probes=0, finals=0, correct=0;
unsigned useful=0, skipped=0, fee=0, total_cost=0, virtual_splits=0;
unsigned errors=0;
constexpr Byte bit(Token t) {return Byte(1u<<t);}
constexpr unsigned masks(bool h) {
    const unsigned m=h ? bit(A)|bit(C) : bit(B)|bit(D);
    return (1u<<m)|(1u<<(m|bit(E)));
}
constexpr unsigned actual_mask(const Case& c) {
    const unsigned m=c.h ? bit(A)|bit(C) : bit(B)|bit(D);
    return 1u<<(m|(c.e?bit(E):0u));
}
unsigned u(Byte x) {return static_cast<unsigned>(x);}
template<class V> void vec(const V& v) {
    std::cout<<'[';
    for (unsigned i=0;i<v.size();++i) {
        if(i) std::cout<<',';
        std::cout<<+v[i];
    }
    std::cout<<']';
}
void row(unsigned i,const char* label) {
    std::cout<<"{\"case\":"<<i<<",\"label\":\""<<label<<"\"";
}
void endrow() {std::cout<<"}\n"<<std::flush;++records;}
bool failure(unsigned i,const char* reason) {
    ++errors;row(i,"failure");std::cout<<",\"reason\":\""<<reason<<"\"";
    endrow();return false;
}
template<class R> void effect(const R& r) {
    std::cout<<",\"before\":";vec(r.before);
    std::cout<<",\"after\":";vec(r.after);
    std::cout<<",\"cost_quarters\":"<<u(r.cost)<<",\"serial\":"<<u(r.serial);
}
void prediction(Prediction p) {
    std::cout<<",\"known\":"<<(p.known?"true":"false")<<",\"first\":"<<u(p.first);
}
void boolean(const char* key,bool b) {
    std::cout<<",\""<<key<<"\":"<<(b?"true":"false");
}

// Exact analytic expectation at a matched H/task pair, marginal over the
// two balanced E values. Correctness in half units (2=1, 1=1/2); fee in 1/4.
// No synthetic receipts or hypothetical actual calls: analytic only.
struct Base { unsigned success_halves,fee_quarters; };
constexpr unsigned baselines=8;
std::array<unsigned,baselines> base_correct{},base_fee{};
std::array<Base,baselines> expectations(const Case& c) {
    const unsigned always_correct=2;
    const unsigned no_probe=c.u?1u:2u;
    const unsigned fixed_q0=(c.u&&c.h)?1u:2u;
    // same-info analytic, latest receipt, no probe, always informative,
    // U-only fixed Q0, always fixed Q0, random U orientation, uniform four
    // query subset independent of task (expected half fee separately below).
    return {{{always_correct,c.u?1u:0u},
             {always_correct,c.u?1u:0u},
             {no_probe,0},
             {always_correct,1},
             {fixed_q0,c.u?1u:0u},
             {fixed_q0,1},
             // random and uniform subset aggregate exact half units using
             // balanced H or E; these last two are reported only globally.
             {0,0},{0,0}}};
}

bool run(unsigned i,const Case& c) {
    Source source(c.h,c.e,c.u);
    Learner learner;
    const TeachVec expected_teach=c.h?TeachVec{{A,C,B,D}}:TeachVec{{B,D,A,C}};
    TeachingReceipt teaching{};
    if(!source.teach(teaching)) return failure(i,"teach call rejected");
    ++teachings;
    row(i,"teaching");effect(teaching);
    boolean("H",c.h);boolean("E",c.e);boolean("U",c.u);
    endrow();
    if(teaching.before!=initial || teaching.after!=expected_teach ||
       teaching.cost!=4 || teaching.serial!=1 || source.calls()!=1 || source.cost()!=4)
        return failure(i,"teaching receipt");
    if(!learner.observe(teaching)) return failure(i,"teaching observe rejected");
    virtual_splits+=16;
    const auto teach_mask=learner.snapshot().hypotheses;
    row(i,"teaching_memory");std::cout<<",\"hypotheses\":"<<teach_mask;endrow();
    if(teach_mask!=masks(c.h)) return failure(i,"teaching hypotheses");

    Menu actual_menu{};Triplet task{};
    if(!source.offer(actual_menu,task)) return failure(i,"offer rejected");
    row(i,"offer");std::cout<<",\"menu\":[";vec(actual_menu[0]);std::cout<<',';
    vec(actual_menu[1]);std::cout<<"],\"task\":";vec(task);endrow();
    if(actual_menu!=menu || task!=(c.u?U:K) || source.calls()!=1 || source.cost()!=4)
        return failure(i,"offer and fee");

    const Choice choice=learner.choose(actual_menu,task);
    virtual_splits+=6;
    const std::array<int,3> scores=c.u
        ? (c.h?std::array<int,3>{{4,2,6}}:std::array<int,3>{{4,6,2}})
        : std::array<int,3>{{8,6,6}};
    row(i,"query_commit");boolean("known",choice.known);
    std::cout<<",\"selected\":"<<u(choice.action)<<",\"scores\":";
    vec(choice.weighted_quarter_values);
    std::cout<<",\"denominator\":8,\"hypotheses\":"<<learner.snapshot().hypotheses;
    endrow();
    if(!choice.known || choice.action!=c.selected || choice.weighted_quarter_values!=scores ||
       learner.snapshot().hypotheses!=teach_mask || !source.choose(choice.action))
        return failure(i,"query commitment");

    if(choice.action!=none) {
        ProbeReceipt probe{};
        if(!source.probe(probe)) return failure(i,"probe rejected");
        ++probes;fee+=probe.cost;
        row(i,"probe");effect(probe);std::cout<<",\"selected\":"<<u(probe.selected);endrow();
        if(probe.before!=actual_menu[choice.action] || probe.after!=c.query_result ||
           probe.selected!=choice.action || probe.cost!=1 || probe.serial!=2 ||
           source.calls()!=2 || source.cost()!=5)
            return failure(i,"probe receipt");
        if(!learner.observe(probe)) return failure(i,"probe observe rejected");
        virtual_splits+=2;
        ++useful;
    } else ++skipped;

    const unsigned before_final=learner.snapshot().hypotheses;
    if(before_final!=(c.u?actual_mask(c):teach_mask))
        return failure(i,"after-query hypotheses");
    const Prediction guess=learner.predict(task);
    virtual_splits+=c.u?1:2;
    row(i,"final_commit");prediction(guess);
    std::cout<<",\"hypotheses\":"<<before_final;endrow();
    if(!guess.known || guess.first!=c.final_result[0] ||
       learner.snapshot().hypotheses!=before_final || !source.commit(guess))
        return failure(i,"final commitment");

    FinalReceipt final{};bool win=false;
    if(!source.finish(final,win)) return failure(i,"final rejected");
    ++finals;correct+=win;total_cost+=source.cost();
    row(i,"final");effect(final);boolean("correct",win);
    std::cout<<",\"actual_calls\":"<<u(source.calls())<<",\"total_cost_quarters\":"<<u(source.cost());
    endrow();
    if(final.before!=task || final.after!=c.final_result || !win ||
       final.cost!=4 || final.serial!=(c.u?3:2) ||
       source.calls()!=(c.u?3:2) || source.cost()!=(c.u?9:8) ||
       learner.snapshot().hypotheses!=before_final)
        return failure(i,"final result");

    const auto base=expectations(c);
    row(i,"analytic");
    std::cout<<",\"correct_halves\":[";
    for(unsigned j=0;j<6;++j) {
        if(j) std::cout<<',';
        std::cout<<base[j].success_halves;
        base_correct[j]+=base[j].success_halves;
        base_fee[j]+=base[j].fee_quarters;
    }
    std::cout<<"],\"fee_quarters\":[";
    for(unsigned j=0;j<6;++j) {
        if(j) std::cout<<',';
        std::cout<<base[j].fee_quarters;
    }
    std::cout<<']';endrow();
    ++done;return true;
}
} // namespace

int main() {
    for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);++i) {
        if(!run(i,cases[i])) break;
    }
    if(done==8) {
        // random U orientation: U correctness 3/4, K correctness1;
        // four random queries: U accuracy 3/4, K accuracy1, total fees4.
        base_correct[6]=14;base_fee[6]=4;
        base_correct[7]=14;base_fee[7]=4;
    }
    const bool pass=errors==0 && done==8 && records==60 && teachings==8 &&
        probes==4 && finals==8 && correct==8 && useful==4 && skipped==4 &&
        fee==4 && total_cost==68 && virtual_splits==196 &&
        base_correct==std::array<unsigned,baselines>{{16,16,12,16,14,14,14,14}} &&
        base_fee==std::array<unsigned,baselines>{{4,4,0,8,4,8,4,4}};
    std::cout<<"{\"label\":\"summary\",\"pass\":"<<(pass?"true":"false")
             <<",\"records\":"<<records<<",\"completed\":"<<done
             <<",\"teachings\":"<<teachings<<",\"probes\":"<<probes
             <<",\"finals\":"<<finals<<",\"correct\":"<<correct
             <<",\"informative\":"<<useful<<",\"skipped\":"<<skipped
             <<",\"actual_calls\":"<<teachings+probes+finals
             <<",\"optional_fee_quarters\":"<<fee
             <<",\"total_cost_quarters\":"<<total_cost
             <<",\"net_optional_quarters\":"<<int(4*correct)-int(fee)
             <<",\"learner_virtual_splits\":"<<virtual_splits
             <<",\"learner_bytes\":"<<sizeof(Learner)<<",\"memory_bytes\":"<<sizeof(Memory)
             <<",\"source_bytes\":"<<sizeof(Source)
             <<",\"teaching_receipt_bytes\":"<<sizeof(TeachingReceipt)
             <<",\"probe_receipt_bytes\":"<<sizeof(ProbeReceipt)
             <<",\"final_receipt_bytes\":"<<sizeof(FinalReceipt)
             <<",\"analytic_correct_halves\":";vec(base_correct);
    std::cout<<",\"analytic_fee_quarters\":";vec(base_fee);
    std::cout<<",\"analytic_net_quarters\":[";
    for(unsigned j=0;j<baselines;++j) {
        if(j) std::cout<<',';
        std::cout<<int(2*base_correct[j])-int(base_fee[j]);
    }
    std::cout<<"],\"errors\":"<<errors<<"}\n";
    return pass?0:1;
}
