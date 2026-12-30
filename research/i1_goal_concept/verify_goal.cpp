#define main old_teaching_cli_main
#include "../i1_native_concept/teaching_cli.cpp"
#undef main
#include "goal_inquiry.hpp"
#include "../i1_continuous_concept/continuous.hpp"
#include <bitset>
using namespace genesis_nc;
namespace {
constexpr std::string_view word=u8"澄取";
int checks=0,failed=0;
void ck(const char* name,bool p){++checks;failed+=!p;std::cout<<"{\"check\":\""<<name<<"\",\"pass\":"<<(p?"true":"false")<<"}\n";}
bool truth(const OwnEvent& e){return e.actual==Action::collect_one&&e.grant==Grant::granted;}
using Poss=std::bitset<17>;
template<class M> Poss exact_for(Predicate p,const M& m,const GoalScope& s){
 // Independent oldest->newest dynamic enumeration of possible latest handles.
 Poss q;q.set(16);
 for(size_t i=0;i<s.task_count;++i){
  const auto* e=concept_detail::retained(m,s.tasks[i]);
  auto z=e?evaluate(p,*e):Truth::unknown;
  if(z==Truth::yes){q.reset();q.set(i);}
  else if(z==Truth::unknown)q.set(i);
 }
 return q;
}
template<class M> GoalInquiry g4(const ConceptBook& book,const M& m,const GoalScope& s){
 GoalInquiry chosen{};
 auto initial=goal_latest(book,m,word,s);auto v=book.view(m,word);
 if(!initial.valid||!initial.scope_complete||!s.task_count||!v.effective_marks||v.count<2||m.closed()||initial.status==GoalStatus::found||initial.status==GoalStatus::no_match||initial.status==GoalStatus::contradiction)return chosen;
 const auto* entry=book.find(word);if(!entry||entry->mark_count>=mark_limit)return chosen;
 Poss total;
 for(size_t h=0;h<v.count;++h)total|=exact_for(v.candidates[h],m,s);
 chosen.current_answers=total.count();
 size_t best=total.count();
 for(size_t j=0;j<s.teaching_count;++j){
  Tick t=s.teaching[j];if(goal_detail::marked(book,word,t))continue;
  const auto* teach=concept_detail::retained(m,t);if(!teach)continue;
  Poss yes,no;
  for(size_t h=0;h<v.count;++h){const auto p=v.candidates[h];const auto z=evaluate(p,*teach);const auto answers=exact_for(p,m,s);if(z!=Truth::no)yes|=answers;if(z!=Truth::yes)no|=answers;}
  size_t worst=std::max(yes.count(),no.count());
  if(worst<best){best=worst;chosen.useful=true;chosen.source_tick=t;chosen.current_answers=total.count();chosen.yes_answers=yes.count();chosen.no_answers=no.count();chosen.worst_answers=worst;}
 }
 return chosen;
}
const char* names[]{"G0_none","G1_earliest","G2_concept","G3_goal","G4_exact"};
struct Totals {unsigned found{},partial{},no_match{},unknown{},contradiction{},wrong{},queries{},unnecessary{};};
template<class M>void score(Totals& t,const GoalResult& r,const M& m,const GoalScope& s){
 std::optional<Tick> latest;
 for(size_t i=0;i<s.task_count;++i){const auto* e=concept_detail::retained(m,s.tasks[i]);if(e&&truth(*e))latest=s.tasks[i];}
 if(r.status==GoalStatus::found){++t.found;t.wrong+=r.selected!=latest;}
 else if(r.status==GoalStatus::partial){++t.partial;const auto* e=r.selected?concept_detail::retained(m,*r.selected):nullptr;t.wrong+=!e||!truth(*e);}
 else if(r.status==GoalStatus::no_match){++t.no_match;t.wrong+=latest.has_value();}
 else if(r.status==GoalStatus::unknown)++t.unknown;else ++t.contradiction;
}
void tickout(const std::optional<Tick>& t){if(t)std::cout<<*t;else std::cout<<"null";}
template<class M>void compare(const ConceptBook& book,const M& m,Totals (&totals)[5],Tick horizon){
 const std::array<Tick,goal_limit> teachers{{0,1,8,14}};
 const size_t tn=horizon==8?3:4;
 const auto fixed=make_scope(book,m,word,teachers,tn);
 if(!fixed){ck("scope_admitted",false);return;}
 const auto& s=*fixed;
 ck("fixed_denominator",s.task_count==(horizon==8?6u:12u)&&s.teaching_count==tn);
 const auto initial=goal_latest(book,m,word,s);
 const GoalInquiry choices[]{GoalInquiry{},earliest_clarify(book,m,word,s),concept_clarify(book,m,word,s),goal_clarify(book,m,word,s),g4(book,m,s)};
 ck("exact_answer_minimax_agrees",choices[3].useful==choices[4].useful&&choices[3].source_tick==choices[4].source_tick&&(!choices[3].useful||(choices[3].current_answers==choices[4].current_answers&&choices[3].worst_answers==choices[4].worst_answers&&choices[3].yes_answers==choices[4].yes_answers&&choices[3].no_answers==choices[4].no_answers)));
 for(unsigned i=0;i<5;++i){
  ConceptBook trial(book);const auto& q=choices[i];bool accepted=false,unnecessary=false;
  if(q.useful&&q.source_tick){
   auto tick=*q.source_tick;const auto* e=concept_detail::retained(m,tick);
   const bool lawful=e&&goal_detail::contains(s.teaching,s.teaching_count,tick)&&!goal_detail::contains(s.tasks,s.task_count,tick)&&!goal_detail::marked(trial,word,tick);
   ck("no_task_answer_leak",lawful);
   if(lawful)accepted=!!trial.teach(m,word,tick,truth(*e));
   ck("one_actual_lawful_answer",accepted);
   ++totals[i].queries;unnecessary=initial.status==GoalStatus::found||initial.status==GoalStatus::no_match;
   totals[i].unnecessary+=unnecessary;
  }
  const auto after=goal_latest(trial,m,word,s);
  ck("same_goal_scope",after.valid&&after.support+after.deny+after.unknown==s.task_count);
  score(totals[i],after,m,s);
  std::cout<<"{\"horizon\":"<<horizon<<",\"strategy\":\""<<names[i]<<"\",\"task_count\":"<<s.task_count<<",\"initial_status\":"<<unsigned(initial.status)<<",\"query\":";
  tickout(q.source_tick);
  std::cout<<",\"answered\":"<<(accepted?"true":"false")<<",\"unnecessary\":"<<(unnecessary?"true":"false")
           <<",\"initial_candidates\":"<<initial.candidate_count<<",\"after_candidates\":"<<after.candidate_count
           <<",\"answer_options\":"<<q.current_answers<<",\"worst_options\":"<<q.worst_answers
           <<",\"status\":"<<unsigned(after.status)<<",\"selected\":";tickout(after.selected);
  std::cout<<",\"support\":"<<after.support<<",\"deny\":"<<after.deny<<",\"unknown\":"<<after.unknown<<"}\n";
 }
 ck("independent_copied_trials_no_original_change",book.find(word)&&book.find(word)->mark_count==2);
 // Direct task teaching is rejected by the actual CLI before the book receives a label.

}
}
int main(int argc,char** argv){
 if(argc!=2)return 2;
 std::ifstream in(argv[1]);if(!in)return 2;
 Continuous<16> a(1),b(2),c(3);Totals totals[5]{};
 unsigned n=0,na=0,nb=0,nc=0;Tick last=0;char line[256];
 while(in.getline(line,sizeof line)){
  OwnerId owner{};OwnEvent e{};if(!parse_event(line,owner,e)||(n&&e.receipt_tick<last)||n>=41)return 3;
  ++n;last=e.receipt_tick;
  if(owner==2){auto r=b.next(owner,e);ck("B_arrival",r.accepted);if(!e.alive){std::array<Tick,goal_limit>x{};ck("terminal_goal_denied",!make_scope(b.book(),b.memory(),word,x,0));}++nb;continue;}
  if(owner==3){auto r=c.next(owner,e);ck("C_arrival",r.accepted);++nc;continue;}
  ++na;auto r=a.next(owner,e);ck("A_arrival",r.accepted);
  if(e.source_tick==0||e.source_tick==1)ck("initial_teacher_after_arrival",!!a.teach(word,e.source_tick,truth(e)));
  if(e.source_tick==8||e.source_tick==15)compare(a.book(),a.memory(),totals,e.source_tick);
 }
 if(!in.eof()||in.bad()||n!=41||na!=16||nb!=12||nc!=13)return 4;
 std::array<Tick,goal_limit> allowed{{0,1,8,14}};
 const auto s=make_scope(a.book(),a.memory(),word,allowed,4);
 if(!s)return 5;
 ck("cross_owner_goal_denied",!goal_latest(a.book(),c.memory(),word,*s).valid);
 ck("source_terminal_and_independence",b.memory().closed()&&b.book().size()==0&&c.book().size()==0);
 for(unsigned i=0;i<5;++i){
  const auto& x=totals[i];
  std::cout<<"{\"summary_strategy\":\""<<names[i]<<"\",\"found\":"<<x.found<<",\"partial\":"<<x.partial<<",\"no_match\":"<<x.no_match<<",\"unknown\":"<<x.unknown<<",\"contradiction\":"<<x.contradiction<<",\"wrong\":"<<x.wrong<<",\"queries\":"<<x.queries<<",\"unnecessary\":"<<x.unnecessary<<"}\n";
 }
 ck("goal_scope_capacity",sizeof(GoalScope)<=2048);
 std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failed\":"<<failed<<",\"scope_bytes\":"<<sizeof(GoalScope)<<",\"goal_result_bytes\":"<<sizeof(GoalResult)<<",\"inquiry_bytes\":"<<sizeof(GoalInquiry)<<"}\n";
 return failed?1:0;
}
