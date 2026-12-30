// NC11-02 single chronological engineering evaluator. The synthetic
// teacher/oracle is external: every scored actor choice is already copied
// before a same-event label can be admitted. Native NOTIFY is diagnostic
// only; this program sends no message and executes no world action.
#define main old_teaching_cli_main
#include "../i1_native_concept/teaching_cli.cpp"
#undef main
#include "standing.hpp"
#include <array>
#include <optional>
#include <string_view>

using namespace genesis_nc;
namespace {
constexpr std::string_view word=u8"澄取";
unsigned checks=0,failures=0;
void ck(const char* tag,bool pass) {
    ++checks; failures+=!pass;
    std::cout<<"{\"check\":\""<<tag<<"\",\"pass\":"<<(pass?"true":"false")<<"}\n";
}
bool oracle(const OwnEvent& e) { return e.actual==Action::collect_one && e.grant==Grant::granted; }
bool new_lesson(Tick t) { return t==8 || t==14; }
const char* action_name(FunctionalAction a) {
    switch(a) {
    case FunctionalAction::notify:return "NOTIFY";
    case FunctionalAction::silent:return "SILENT";
    case FunctionalAction::abstain:return "ABSTAIN";
    }
    return "INVALID";
}
FunctionalAction action_for(ConceptStatus s) {
    return s==ConceptStatus::supported?FunctionalAction::notify:
           s==ConceptStatus::denied?FunctionalAction::silent:FunctionalAction::abstain;
}
struct Counts {
    unsigned tp{},fp{},fn{},tn{},abstain_positive{},abstain_negative{};
    void add(FunctionalAction action,bool positive) {
        if (action==FunctionalAction::abstain) {
            if (positive)++abstain_positive;else ++abstain_negative;
        } else if (action==FunctionalAction::notify) {
            if (positive)++tp;else ++fp;
        } else {
            if (positive)++fn;else ++tn;
        }
    }
    unsigned total() const { return tp+fp+fn+tn+abstain_positive+abstain_negative; }
};
struct RecentLabel {
    bool known{},value{};
    FunctionalAction action() const {
        return known?(value?FunctionalAction::notify:FunctionalAction::silent):FunctionalAction::abstain;
    }
};
struct Exact {
    ConceptStatus status{ConceptStatus::unknown};
    std::size_t candidates{},effective{};
};

// Independent finite same-information enumeration: no call to book.view
// or ask. The same frozen NC07 predicate domains/evaluate function are
// used, with only this owner's retained marks and current actual arrival.
template<class M> Exact exact_same_info(const ConceptBook& book,const M& memory,Tick tick) {
    Exact r{};
    if (!book.owner() || book.owner()!=memory.owner()) return r;
    const auto* entry=book.find(word);
    const auto* event=concept_detail::retained(memory,tick);
    if (!entry || !event) return r;
    std::array<const OwnEvent*,mark_limit> taught{};
    for (std::size_t j=0;j<entry->mark_count;++j) {
        taught[j]=concept_detail::retained(memory,entry->marks[j].source_tick);
        r.effective+=taught[j]!=nullptr;
    }
    bool unanimous_yes=true,unanimous_no=true;
    for (std::size_t f=0;f<concept_detail::field_max.size();++f) {
        const auto feature=static_cast<Feature>(f);
        const unsigned first=feature==Feature::direction_known ||
                             feature==Feature::reason_known ? 1u:0u;
        for (unsigned v=first;v<=concept_detail::field_max[f];++v) {
            for(unsigned n=0;n<2;++n) {
                const Predicate p{feature,static_cast<std::uint8_t>(v),n!=0};
                bool compatible=true;
                for(std::size_t j=0;j<entry->mark_count;++j) {
                    if (!taught[j]) continue;
                    const auto z=evaluate(p,*taught[j]);
                    if (z!=Truth::unknown && (z==Truth::yes)!=entry->marks[j].label) {
                        compatible=false;
                        break;
                    }
                }
                if (!compatible) continue;
                ++r.candidates;
                const auto z=evaluate(p,*event);
                unanimous_yes=unanimous_yes && z==Truth::yes;
                unanimous_no=unanimous_no && z==Truth::no;
            }
        }
    }
    if (!r.effective) return r;
    if (!r.candidates) r.status=ConceptStatus::contradiction;
    else if (unanimous_yes) r.status=ConceptStatus::supported;
    else if (unanimous_no) r.status=ConceptStatus::denied;
    return r;
}

bool same(const FunctionalChoice& a,const FunctionalChoice& b) {
    return a.accepted==b.accepted && a.eligible==b.eligible && a.emitted==b.emitted &&
           a.owner==b.owner && a.source_tick==b.source_tick && a.action==b.action &&
           a.concept_status==b.concept_status && a.candidate_count==b.candidate_count &&
           a.effective_marks==b.effective_marks && a.word_size==b.word_size &&
           a.token()==b.token();
}
bool same_last(const std::optional<FunctionalChoice>& a,const std::optional<FunctionalChoice>& b) {
    return a.has_value()==b.has_value() && (!a || same(*a,*b));
}
void detail(const FunctionalChoice& c) {
    std::cout<<"{\"owner\":"<<c.owner<<",\"source_tick\":"<<c.source_tick
             <<",\"action\":\""<<action_name(c.action)<<"\",\"accepted\":"<<(c.accepted?"true":"false")
             <<",\"eligible\":"<<(c.eligible?"true":"false")<<",\"emitted\":"<<(c.emitted?"true":"false")
             <<",\"concept_status\":"<<unsigned(c.concept_status)<<",\"candidates\":"<<c.candidate_count
             <<",\"effective_marks\":"<<c.effective_marks<<"}";
}
void emit_counts(const char* name,const Counts& c,unsigned teacher_count,std::size_t bytes,
                 const char* cost_scope) {
    std::cout<<"{\"baseline\":\""<<name<<"\",\"total\":"<<c.total()
             <<",\"TP\":"<<c.tp<<",\"FP\":"<<c.fp<<",\"FN_silent\":"<<c.fn<<",\"TN_silent\":"<<c.tn
             <<",\"abstain_positive\":"<<c.abstain_positive<<",\"abstain_negative\":"<<c.abstain_negative
             <<",\"missed_positive_including_abstain\":"<<c.fn+c.abstain_positive
             <<",\"nonnotify_negative_including_abstain\":"<<c.tn+c.abstain_negative
             <<",\"notifications\":"<<c.tp+c.fp<<",\"teacher_count\":"<<teacher_count
             <<",\"persistent_bytes\":"<<bytes<<",\"cost_scope\":\""<<cost_scope<<"\"}\n";
}
} // namespace

int main(int argc,char** argv) {
    if(argc!=2)return 2;
    std::ifstream input(argv[1]);if(!input)return 2;
    StandingActor frozen(1),ongoing(1),b(2),c(3);
    RecentLabel latest{};
    Counts counts[6]{};
    unsigned initial_teachers=0,ongoing_teachers=0;
    std::optional<std::uint32_t> last_mark;
    std::array<Tick,14> differences{};
    std::size_t changed=0;
    unsigned arrivals=0,na=0,nb=0,nc=0,scored=0;
    Tick previous_receipt=0;char line[256];
    ck("unknown_watch_rejected",!ongoing.watch(u8"未教概念")&&!ongoing.active()&&!ongoing.last_choice());
    while(input.getline(line,sizeof line)) {
        OwnerId owner{};OwnEvent e{};
        if(arrivals>=41||!parse_event(line,owner,e)||(arrivals&&e.receipt_tick<previous_receipt))return 3;
        ++arrivals;previous_receipt=e.receipt_tick;
        if(owner==2) {
            if(!nb) {
                const auto last=ongoing.last_choice();const auto size=ongoing.memory().size();
                const bool active=ongoing.active();const auto bad=ongoing.next(owner,e);
                ck("cross_owner_arrival_rejected",!bad.accepted&&!bad.eligible&&!bad.emitted&&
                   ongoing.memory().size()==size&&ongoing.active()==active&&same_last(last,ongoing.last_choice()));
            }
            const auto r=b.next(owner,e);
            ck("B_actual_arrival_without_choice",r.accepted&&!r.eligible&&!r.emitted);
            if(!e.alive)
                ck("B_terminal_no_intention_or_teaching",b.memory().closed()&&!b.active()&&
                   !b.watch(word)&&!b.teach(word,e.source_tick,false)&&!b.last_choice());
            ++nb;continue;
        }
        if(owner==3) {
            const auto r=c.next(owner,e);
            ck("C_actual_arrival_without_choice",r.accepted&&!r.eligible&&!r.emitted);
            if(!nc)ck("C_birth_independent",c.memory().size()==1&&c.book().size()==0&&!c.watch(word)&&!c.active());
            ++nc;continue;
        }
        ++na;
        // Both actors receive the exact same current own event; the frozen
        // control never receives new labels beyond the initial pair.
        const auto f=frozen.next(owner,e);
        const auto g=ongoing.next(owner,e);
        ck("A_both_actual_arrivals",f.accepted&&g.accepted);
        if(e.source_tick<2) {
            ck("no_choice_before_standing_intention",!f.eligible&&!g.eligible&&!f.emitted&&!g.emitted);
            const bool y=oracle(e);
            const auto f_id=frozen.teach(word,e.source_tick,y);
            const auto g_id=ongoing.teach(word,e.source_tick,y);
            ck("initial_teacher_after_arrival",!!f_id&&!!g_id);
            initial_teachers+=f_id.has_value();ongoing_teachers+=g_id.has_value();
            latest={true,y};
            if(e.source_tick==0) {
                const auto* entry=ongoing.book().find(word);
                const auto old_marks=entry?entry->mark_count:0;
                ck("future_teacher_rejected",!ongoing.teach(word,1,false)&&entry&&entry->mark_count==old_marks);
            }
            if(e.source_tick==1)
                ck("explicit_standing_watch_after_two_marks",frozen.watch(word)&&ongoing.watch(word)&&
                   frozen.active()&&ongoing.active());
            continue;
        }

        // Decision copies f/g exist before the external oracle is consulted
        // for this scored row, and before any additional teaching is allowed.
        if(scored>=14)return 4;
        const auto exact=exact_same_info(ongoing.book(),ongoing.memory(),e.source_tick);
        const auto exact_action=action_for(exact.status);
        ck("standing_choices_admitted",f.eligible&&g.eligible&&f.owner==owner&&g.owner==owner&&
           f.source_tick==e.source_tick&&g.source_tick==e.source_tick&&f.token()==word&&g.token()==word&&
           f.action==action_for(f.concept_status)&&g.action==action_for(g.concept_status)&&
           f.emitted==(f.action==FunctionalAction::notify)&&g.emitted==(g.action==FunctionalAction::notify));
        ck("same_info_exact_choice",g.action==exact_action&&g.concept_status==exact.status&&
           g.candidate_count==exact.candidates&&g.effective_marks==exact.effective);
        const FunctionalAction actions[]{FunctionalAction::silent,FunctionalAction::notify,
                                         latest.action(),f.action,g.action,exact_action};
        const bool y=oracle(e);
        for(unsigned i=0;i<6;++i)counts[i].add(actions[i],y);
        const bool differs=f.action!=g.action;
        if(differs)differences[changed++]=e.source_tick;
        ++scored;

        std::cout<<"{\"source_tick\":"<<e.source_tick<<",\"before_teacher\":true,\"oracle\":"<<(y?"true":"false")
                 <<",\"actions\":[";
        for(unsigned i=0;i<6;++i){
            if(i)std::cout<<',';
            std::cout<<'"'<<action_name(actions[i])<<'"';
        }
        std::cout<<"],\"B3\":";detail(f);std::cout<<",\"B4\":";detail(g);
        std::cout<<",\"B5\":{\"concept_status\":"<<unsigned(exact.status)<<",\"candidates\":"<<exact.candidates
                 <<",\"effective_marks\":"<<exact.effective<<"},\"changed_from_frozen\":"<<(differs?"true":"false")
                 <<",\"teacher_after\":"<<(new_lesson(e.source_tick)?(y?"true":"false"):"null")<<"}\n";

        if(e.source_tick==2) {
            const auto last=ongoing.last_choice();const auto size=ongoing.memory().size();
            const auto duplicate=ongoing.next(owner,e); // same actual row, rejected; no new history
            ck("duplicate_arrival_rejected_no_new_decision",!duplicate.accepted&&!duplicate.eligible&&!duplicate.emitted&&
               ongoing.memory().size()==size&&same_last(last,ongoing.last_choice()));
        }
        if(new_lesson(e.source_tick)) {
            const auto earlier=ongoing.last_choice();
            const auto id=ongoing.teach(word,e.source_tick,y);
            ck("new_teacher_after_scored_choice",!!id&&earlier&&same(*earlier,g)&&same_last(earlier,ongoing.last_choice()));
            ongoing_teachers+=id.has_value();
            if(e.source_tick==14)last_mark=id;
            latest={true,y};
        }
    }
    if(!input.eof()||input.bad()||arrivals!=41||na!=16||nb!=12||nc!=13||scored!=14)return 4;
    ck("exact_teacher_counts",initial_teachers==2&&ongoing_teachers==4&&
       frozen.book().find(word)&&frozen.book().find(word)->mark_count==2&&
       ongoing.book().find(word)&&ongoing.book().find(word)->mark_count==4);
    ck("independent_terminal_and_birth",b.memory().closed()&&!b.active()&&b.book().size()==0&&
       c.book().size()==0&&!c.active());
    for(const auto& score:counts)ck("all14_accounted",score.total()==14);

    // Once scoring is over: one explicit existing-label correction, not a
    // new lesson or retroactive edit. No future actual arrival remains in
    // this archive, so only historical immutability is verified here.
    const auto prior=ongoing.last_choice();
    const bool correction=last_mark&&ongoing.correct(*last_mark,false);
    const auto* entry=ongoing.book().find(word);
    const auto* mark=entry&&entry->mark_count==4?&entry->marks[3]:nullptr;
    ck("explicit_retained_correction",correction&&mark&&mark->id==*last_mark&&mark->source_tick==14&&
       mark->original_label&&!mark->label&&mark->corrected);
    ck("correction_does_not_rewrite_prior_choice",same_last(prior,ongoing.last_choice()));
    ck("repeat_correction_rejected",last_mark&&!ongoing.correct(*last_mark,true)&&same_last(prior,ongoing.last_choice()));
    ck("cancel_after_scored_sequence",ongoing.cancel()&&!ongoing.active()&&ongoing.token().empty()&&
       same_last(prior,ongoing.last_choice()));
    ck("cancel_again_rejected",!ongoing.cancel()&&same_last(prior,ongoing.last_choice()));

    // TP/FP are notification outcomes, FN_silent/TN_silent are explicit
    // silent decisions; abstentions remain distinct by truth class. The
    // broader missed/nonnotification totals are reported, not double-counted.
    emit_counts("B0_never",counts[0],0,0,"constant_rule_only");
    emit_counts("B1_always",counts[1],0,0,"constant_rule_only");
    emit_counts("B2_last",counts[2],ongoing_teachers,sizeof(RecentLabel),"latest_label_only");
    emit_counts("B3_frozen",counts[3],initial_teachers,sizeof(StandingActor),"full_actor");
    emit_counts("B4_ongoing",counts[4],ongoing_teachers,sizeof(StandingActor),"full_actor");
    emit_counts("B5_exact",counts[5],ongoing_teachers,sizeof(StandingActor),"shared_B4_evidence_analytic");
    ck("standing_added_state_budget",sizeof(StandingActor)>=sizeof(Continuous<16>)&&
       sizeof(StandingActor)-sizeof(Continuous<16>)<=256);
    std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failed\":"<<failures
             <<",\"arrivals\":"<<arrivals<<",\"scored\":"<<scored<<",\"A\":"<<na<<",\"B\":"<<nb<<",\"C\":"<<nc
             <<",\"actor_bytes\":"<<sizeof(StandingActor)<<",\"continuous_bytes\":"<<sizeof(Continuous<16>)
             <<",\"changed_future_decisions\":"<<changed<<",\"changed_ticks\":[";
    for(std::size_t i=0;i<changed;++i){
        if(i)std::cout<<',';
        std::cout<<differences[i];
    }
    std::cout<<"],\"incremental_behavior\":\""<<(changed?"CHANGED_FUTURE_DECISIONS":"NO_INCREMENTAL_BEHAVIORAL_GAIN")<<"\"}\n";
    return failures?1:0;
}
