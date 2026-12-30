// External sequential verifier. Teacher truth never supplied to actor before next().
#define main old_teaching_cli_main
#include "../i1_native_concept/teaching_cli.cpp"
#undef main
#include "continuous.hpp"
#include "semantic.hpp"
using namespace genesis_nc;
namespace {
constexpr std::string_view token=u8"澄取";
int checks=0,failures=0;
void ck(const char* name,bool pass){
 ++checks;failures+=!pass;
 std::cout<<"{\"check\":\""<<name<<"\",\"pass\":"<<(pass?"true":"false")<<"}\n";
}
bool truth(const OwnEvent& e){return e.actual==Action::collect_one&&e.grant==Grant::granted;}
bool lesson(Tick tick){return tick==0||tick==1||tick==8||tick==14;}
struct Counts{unsigned correct{},wrong{},unknown{},contradiction{};};
void count(Counts& c,ConceptStatus s,bool y){
 if(s==ConceptStatus::unknown)++c.unknown;
 else if(s==ConceptStatus::contradiction)++c.contradiction;
 else if((s==ConceptStatus::supported)==y)++c.correct;
 else ++c.wrong;
}
void emit(const char* mode,Counts c){
 std::cout<<"{\"baseline\":\""<<mode<<"\",\"correct\":"<<c.correct<<",\"wrong\":"<<c.wrong
          <<",\"unknown\":"<<c.unknown<<",\"contradiction\":"<<c.contradiction<<"}\n";
}
template<class T>void teach_check(T& p,Tick t,bool y){
 auto id=p.teach(token,t,y);ck("predeclared_teacher_admitted",!!id);
 if(t==0)ck("watch_learned_word",p.watch(token));
}
bool equal_view(const ConceptView& a,const ConceptView& b){
 if(a.count!=b.count || a.status!=b.status)return false;
 for(size_t i=0;i<a.count;++i){const auto x=a.candidates[i],y=b.candidates[i];if(x.feature!=y.feature||x.value!=y.value||x.negate!=y.negate)return false;}
 return true;
}
template<class T> bool absent(const T& p,Tick t){
 return concept_detail::retained(p.memory(),t)==nullptr && p.book().ask(p.memory(),token,t)==ConceptStatus::unknown;
}
}
int main(int argc,char** argv){
 if(argc!=2)return 2;
 std::ifstream in(argv[1]);if(!in)return 2;
 Continuous<4> b2(1);
 Continuous<4,SemanticBook> b3(1);
 Continuous<16> b4(1);
 Continuous<4> b(2),c(3);
 Continuous<16> cap(1);
 Counts scores[5]{},after[3]{},untaught[5]{};
 bool have_last=false,last_label=false;
 std::optional<uint32_t> semantic_first{},retained_late{};
 unsigned n=0,na=0,nb=0,nc=0;
 char line[256];Tick prior=0;
 while(in.getline(line,sizeof line)){
  OwnerId owner{};OwnEvent e{};
  if(!parse_event(line,owner,e)||(n&&e.receipt_tick<prior)||n>=41)return 3;
  prior=e.receipt_tick;++n;
  if(owner==2){
   if(nb==0)ck("cross_owner_input_rejected",!b2.next(owner,e).accepted);
   auto r=b.next(owner,e);ck("B_actual_arrival",r.accepted);
   if(!e.alive)ck("terminal_teaching_denied",!b.teach(token,e.source_tick,true)&&!b.watch(token));
   ++nb;continue;
  }
  if(owner==3){auto r=c.next(owner,e);ck("C_actual_arrival",r.accepted);
   if(nc++==0)ck("C_birth_and_independent",c.memory().size()==1&&c.book().size()==0&&!c.watch(token));
   continue;}
  ++na; const bool y=truth(e);
  auto r2=b2.next(owner,e),r3=b3.next(owner,e),r4=b4.next(owner,e);
  ck("ordered_own_arrival",r2.accepted&&r3.accepted&&r4.accepted&&r2.source_tick==e.source_tick&&r3.source_tick==e.source_tick&&r4.source_tick==e.source_tick);
  const auto s2=r2.status,s3=r3.status,s4=r4.status;
  ck("same_constraints_summary_raw16_before_label",s3==s4&&r3.candidate_count==r4.candidate_count&&equal_view(b3.book().view(b3.memory(),token),b4.book().view(b4.memory(),token)));
  const auto s1=have_last?(last_label?ConceptStatus::supported:ConceptStatus::denied):ConceptStatus::unknown;
  ConceptStatus states[]{ConceptStatus::unknown,s1,s2,s3,s4};
  for(unsigned i=0;i<5;++i){count(scores[i],states[i],y);if(!lesson(e.source_tick))count(untaught[i],states[i],y);}
  std::cout<<"{\"source_tick\":"<<e.source_tick<<",\"before_teacher\":true,\"oracle\":"<<(y?"true":"false")
           <<",\"B0\":"<<unsigned(states[0])<<",\"B1\":"<<unsigned(states[1])<<",\"B2\":"<<unsigned(s2)
           <<",\"B3\":"<<unsigned(s3)<<",\"B4\":"<<unsigned(s4)<<",\"candidates\":["<<r2.candidate_count<<','<<r3.candidate_count<<','<<r4.candidate_count<<"]}\n";
  if(e.source_tick==0)ck("unlearned_before_first_teacher",s2==ConceptStatus::unknown&&s3==ConceptStatus::unknown&&s4==ConceptStatus::unknown);
  if(e.source_tick==4)ck("evicted_original_fact_unknown",absent(b2,0)&&absent(b3,0));
  if(lesson(e.source_tick)){
   teach_check(b2,e.source_tick,y);
   auto id=b3.teach(token,e.source_tick,y);ck("semantic_teacher_admitted",!!id);
   if(e.source_tick==0){semantic_first=id;ck("semantic_watch",b3.watch(token));}
   if(e.source_tick==14)retained_late=id;
   teach_check(b4,e.source_tick,y);
   have_last=true;last_label=y;
   ck("prior_return_value_unchanged",r2.status==s2&&r3.status==s3&&r4.status==s4);
  }
  count(after[0],b2.book().ask(b2.memory(),token,e.source_tick),y);
  count(after[1],b3.book().ask(b3.memory(),token,e.source_tick),y);
  count(after[2],b4.book().ask(b4.memory(),token,e.source_tick),y);
  ck("same_constraints_summary_raw16_after_label",b3.book().ask(b3.memory(),token,e.source_tick)==b4.book().ask(b4.memory(),token,e.source_tick)&&equal_view(b3.book().view(b3.memory(),token),b4.book().view(b4.memory(),token)));
  ck("capacity_actor_arrival",cap.next(owner,e).accepted);
  ck("bounded_mark_admission",!!cap.teach(token,e.source_tick,y));
 }
 if(!in.eof()||in.bad()||n!=41||na!=16||nb!=12||nc!=13)return 4;
 const auto* cap_entry=cap.book().find(token);
 if(!cap_entry||cap_entry->mark_count!=16){ck("cap_expected_mark_count",false);return 7;}
 ck("full_capacity_no_question",cap_entry->mark_count==16&&!clarify(cap.book(),cap.memory(),token).useful);
 const auto id=cap_entry->marks[0].id;
 ck("full_capacity_existing_correction",cap.correct(id,false)&&!cap.correct(id,true));
 ck("owner_isolation",b.book().size()==0&&c.book().size()==0&&b.memory().closed());
 ck("forgotten_raw_remains_unknown",absent(b2,0)&&absent(b3,0));
 // M1 correction of evicted mark may be explicitly refused by contract.
 const bool evicted_corrected=semantic_first&&b3.correct(*semantic_first,false);
 std::cout<<"{\"evicted_summary_correction\":"<<(evicted_corrected?"true":"false")<<"}\n";
 ck("evicted_summary_correction_explicitly_refused",!evicted_corrected);
 const auto prior_view=b3.book().view(b3.memory(),token);
 const bool corrected=retained_late&&b3.correct(*retained_late,false);
 const auto corrected_view=b3.book().view(b3.memory(),token);
 ck("retained_semantic_explicit_correction",corrected);
 const auto* m3=b3.book().find(token);const auto* m4=b4.book().find(token);
 ck("semantic_original_label_retained",m3&&m3->mark_count==4&&m3->marks[3].original_label&&!m3->marks[3].label&&m3->marks[3].corrected);
 ck("semantic_second_correction_rejected",retained_late&&!b3.correct(*retained_late,true));
 const bool raw_corrected=m4&&m4->mark_count==4&&b4.correct(m4->marks[3].id,false);
 ck("reversible_mask_matches_raw_after_correction",raw_corrected&&equal_view(corrected_view,b4.book().view(b4.memory(),token)));
 std::cout<<"{\"retained_correction_candidates_before\":"<<prior_view.count<<",\"after\":"<<corrected_view.count<<"}\n";
 const char* baseline[]{"B0_fixed","B1_last","B2_raw4","B3_summary4","B4_raw16"};
 for(unsigned i=0;i<5;++i){emit(baseline[i],scores[i]);std::cout<<"{\"unmarked_for\":\""<<baseline[i]<<"\",\"correct\":"<<untaught[i].correct<<",\"wrong\":"<<untaught[i].wrong<<",\"unknown\":"<<untaught[i].unknown<<",\"contradiction\":"<<untaught[i].contradiction<<"}\n";}
 emit("B2_after_label",after[0]);emit("B3_after_label",after[1]);emit("B4_after_label",after[2]);
 ck("all_scored",scores[0].unknown==16&&scores[2].correct+scores[2].wrong+scores[2].unknown+scores[2].contradiction==16&&scores[3].correct+scores[3].wrong+scores[3].unknown+scores[3].contradiction==16);
 ck("persistent_bounds",sizeof(b2)<=8192&&sizeof(b3)<=8192&&sizeof(b4)<=8192);
 std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failures\":"<<failures<<",\"A\":"<<na<<",\"B\":"<<nb<<",\"C\":"<<nc
          <<",\"B2_bytes\":"<<sizeof(b2)<<",\"B3_bytes\":"<<sizeof(b3)<<",\"B4_bytes\":"<<sizeof(b4)<<",\"bookM1_bytes\":"<<sizeof(SemanticBook)<<"}\n";
 return failures?1:0;
}
