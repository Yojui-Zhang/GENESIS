// One focal downstream comparison only. Actual teacher provenance is
// projected from the NC11 original CLI; task truth never enters actor.
#define main old_teaching_cli_main
#include "../i1_native_concept/teaching_cli.cpp"
#undef main
#include "revision_actor.hpp"
using namespace genesis_nc;
namespace {
unsigned checks=0,failed=0;
void ck(const char* tag,bool p){++checks;failed+=!p;std::cout<<"{\"check\":\""<<tag<<"\",\"pass\":"<<(p?"true":"false")<<"}\n";}
struct Teaching {std::uint32_t id{};Tick tick{};bool label{};};
struct Exact {ConceptStatus status{ConceptStatus::unknown};size_t candidates{},evaluations{};};
FunctionalAction map(ConceptStatus s){return s==ConceptStatus::supported?FunctionalAction::notify:s==ConceptStatus::denied?FunctionalAction::silent:FunctionalAction::abstain;}
const char* aname(FunctionalAction a){return a==FunctionalAction::notify?"NOTIFY":a==FunctionalAction::silent?"SILENT":"ABSTAIN";}
bool same(const FunctionalChoice& a,const FunctionalChoice& b){
 return a.accepted==b.accepted&&a.eligible==b.eligible&&a.emitted==b.emitted&&a.owner==b.owner&&a.source_tick==b.source_tick&&a.action==b.action&&a.concept_status==b.concept_status&&a.candidate_count==b.candidate_count&&a.effective_marks==b.effective_marks&&a.token()==b.token();
}
// Independent exact candidate enumeration, one current memory, one legal
// corrected mark. Explicit original switch; no old actor/book snapshots.
template<class M>Exact independent(const ConceptBook& book,const M& m,std::string_view word,Tick tick,uint32_t id,bool original){
 Exact r{};const auto* e=concept_detail::retained(m,tick);const auto* entry=book.find(word);
 if(!e||!entry)return r;
 bool yes=true,no=true;size_t effective=0;
 for(size_t i=0;i<entry->mark_count;++i)if(concept_detail::retained(m,entry->marks[i].source_tick))++effective;
 if(!effective)return r;
 for(size_t f=0;f<concept_detail::field_max.size();++f){
  const auto feature=static_cast<Feature>(f);
  const unsigned first=(feature==Feature::direction_known||feature==Feature::reason_known)?1:0;
  for(unsigned v=first;v<=concept_detail::field_max[f];++v)for(unsigned neg=0;neg<2;++neg){
   Predicate p{feature,static_cast<uint8_t>(v),neg!=0};bool fit=true;
   for(size_t j=0;j<entry->mark_count;++j){
    const auto& mark=entry->marks[j];const auto* src=concept_detail::retained(m,mark.source_tick);
    if(!src)continue;
    bool label=(original&&mark.id==id)?mark.original_label:mark.label;
    auto q=evaluate(p,*src);++r.evaluations;
    if(q!=Truth::unknown&&(q==Truth::yes)!=label){fit=false;break;}
   }
   if(!fit)continue;
   ++r.candidates;auto q=evaluate(p,*e);++r.evaluations;yes=yes&&q==Truth::yes;no=no&&q==Truth::no;
  }
 }
 r.status=r.candidates==0?ConceptStatus::contradiction:yes?ConceptStatus::supported:no?ConceptStatus::denied:ConceptStatus::unknown;
 return r;
}
void score(const char* rule,FunctionalAction action,bool truth,bool hypothetical){
 std::cout<<"{\"strategy\":\""<<rule<<"\",\"scenario\":\""<<(hypothetical?"theoretical_same_visible_opposite_truth":"actual_archived_receipt")<<"\",\"action\":\""<<aname(action)<<"\",\"expected_positive\":"<<(truth?"true":"false")<<",\"wrong\":"<<((action!=FunctionalAction::abstain&&((action==FunctionalAction::notify)!=truth))?"true":"false")<<",\"abstain\":"<<(action==FunctionalAction::abstain?"true":"false")<<",\"missed_positive\":"<<((truth&&action!=FunctionalAction::notify)?"true":"false")<<"}\n";
}
}
int main(int argc,char** argv){
 if(argc!=3)return 2;
 std::ifstream provenance(argv[2]);if(!provenance)return 2;
 std::string word;provenance>>word;
 if(!concept_detail::valid_token(word))return 3;
 std::array<Teaching,4> teacher{};char tag{};int value;
 for(auto& t:teacher){
  if(!(provenance>>tag>>t.id>>t.tick>>value)||tag!='T'||(value!=0&&value!=1))return 3;
  t.label=value!=0;
 }
 uint32_t corrected_id{};int new_label;
 if(!(provenance>>tag>>corrected_id>>new_label)||tag!='C'||(new_label!=0&&new_label!=1))return 3;
 provenance>>std::ws;
 if(!provenance.eof()||teacher[0].tick!=0||teacher[1].tick!=1||teacher[2].tick!=8||teacher[3].tick!=14||teacher[3].id!=corrected_id||teacher[3].label==(new_label!=0))return 3;
 RevisionActor a(1);std::ifstream in(argv[1]);if(!in)return 2;
 size_t got=0;unsigned n=0,na=0;Tick last=0;std::optional<FunctionalChoice> focal;
 std::optional<OwnEvent> focal_event;
 char line[256];
 while(in.getline(line,sizeof line)){
  OwnerId owner{};OwnEvent e{};
  if(!parse_event(line,owner,e)||(n&&e.receipt_tick<last)||n>=41)return 4;
  ++n;last=e.receipt_tick;
  if(owner!=1)continue;
  ++na;const auto choice=a.next(owner,e);
  ck("current_own_arrival",choice.accepted);
  if(e.source_tick<15)ck("no_prior_functional_replay",!choice.eligible&&!choice.emitted);
  if(got<teacher.size()&&teacher[got].tick==e.source_tick){
   auto id=a.teach(word,e.source_tick,teacher[got].label);ck("actual_provenance_mark",id&&*id==teacher[got].id);++got;
  }
  if(e.source_tick==14){
   ck("watch_current_word",a.watch(word));
   const auto previous=a.last_choice();
   ck("actual_correction_admitted",a.correct(corrected_id,new_label!=0)&&a.tracked()&&a.pending());
   ck("no_previous_replay_or_rewrite",!previous&&!a.last_choice());
  }
  if(e.source_tick==15){focal=choice;focal_event=e;}
 }
 if(!in.eof()||in.bad()||n!=41||na!=16||got!=4||!focal||!focal_event)return 5;
 const auto review=a.review();
 if(!review){ck("focal_impact_present",false);return 6;}
 const auto& im=*review;
 ck("source_revision_provenance",im.mark_id==corrected_id&&im.source_tick==14&&im.original_label&&im.current_label&&*im.original_label==teacher[3].label&&*im.current_label==(new_label!=0));
 const auto old=independent(a.book(),a.memory(),word,15,corrected_id,true),now=independent(a.book(),a.memory(),word,15,corrected_id,false);
 ck("independent_exact_branches",old.status==im.old_status&&now.status==im.new_status&&old.candidates==im.old_candidates&&now.candidates==im.new_candidates&&map(old.status)==im.old_action&&map(now.status)==im.new_action);
 ck("changed_opposite_certain",im.status==ImpactStatus::changed&&im.old_action!=im.new_action&&im.old_action!=FunctionalAction::abstain&&im.new_action!=FunctionalAction::abstain);
 ck("current_branch_matches_current_book",a.book().ask(a.memory(),word,15)==im.new_status);
 ck("actual_guarded_no_notification",focal->eligible&&focal->action==FunctionalAction::abstain&&!focal->emitted&&a.last_choice()&&same(*a.last_choice(),*focal));
 const bool truth=focal_event->actual==Action::collect_one&&focal_event->grant==Grant::granted;
 std::cout<<"{\"actual_focal_tick\":15,\"old_candidates\":"<<im.old_candidates<<",\"new_candidates\":"<<im.new_candidates<<",\"old_action\":\""<<aname(im.old_action)<<"\",\"new_action\":\""<<aname(im.new_action)<<"\",\"guarded\":\""<<aname(focal->action)<<"\",\"impact\":"<<unsigned(im.status)<<",\"tracker_evaluations\":"<<im.evaluations<<",\"independent_old_evaluations\":"<<old.evaluations<<",\"independent_new_evaluations\":"<<now.evaluations<<"}\n";
 const auto oa=map(old.status),naction=map(now.status);
 const FunctionalAction r3=(oa!=naction&&oa!=FunctionalAction::abstain&&naction!=FunctionalAction::abstain)?FunctionalAction::abstain:naction;
 const char* rules[]{"R0_current","R1_original","R2_guard","R3_exact"};
 const FunctionalAction actions[]{im.new_action,im.old_action,focal->action,r3};
 for(unsigned i=0;i<4;++i)score(rules[i],actions[i],truth,false);
 // Identical observable book, different theoretical truth. No second
 // event, invocation, teacher label, or scenario assigned to actor.
 for(unsigned i=0;i<4;++i)score(rules[i],actions[i],!truth,true);
 ck("same_information_exact_guard_tie",r3==focal->action);
 const auto committed=a.last_choice();
 ck("explicit_defer_keeps_unresolved",a.resolve_defer()&&a.pending());
 ck("explicit_human_current_disposition",a.resolve_current()&&!a.pending()&&a.resolved_current());
 ck("resolution_never_rewrites_past",committed&&a.last_choice()&&same(*committed,*a.last_choice()));
 ck("no_second_teacher_correction",!a.correct(corrected_id,teacher[3].label));
 ck("new_state_budget",sizeof(RevisionActor)-sizeof(StandingActor)<=512);
 std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failed\":"<<failed<<",\"result\":\"IDENTIFICATION_LIMIT\",\"actor_bytes\":"<<sizeof(RevisionActor)<<",\"standing_bytes\":"<<sizeof(StandingActor)<<",\"tracker_bytes\":"<<sizeof(RevisionTracker)<<",\"impact_bytes\":"<<sizeof(RevisionImpact)<<"}\n";
 return failed?1:0;
}
