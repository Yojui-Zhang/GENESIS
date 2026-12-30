#define main old_teaching_cli_main
#include "../i1_native_concept/teaching_cli.cpp"
#undef main
#include "selective_actor.hpp"
#include <chrono>
#include <algorithm>
#include <type_traits>
using namespace genesis_nc;
namespace {
constexpr std::string_view word=u8"澄取";
unsigned checks=0,failures=0;
void ck(const char* name,bool pass){++checks;failures+=!pass;std::cout<<"{\"check\":\""<<name<<"\",\"pass\":"<<(pass?"true":"false")<<"}\n";}
bool label_for(const OwnEvent& e){return e.actual==Action::collect_one&&e.grant==Grant::granted;}
bool lesson(Tick t){return t==0||t==1||t==8||t==14;}
struct Counts{unsigned correct{},wrong{},unknown{},contradiction{},marked_presence{},knowledge_steps{};};
void add(Counts& c,ConceptStatus s,bool y){
 if(s==ConceptStatus::unknown)++c.unknown;else if(s==ConceptStatus::contradiction)++c.contradiction;else if((s==ConceptStatus::supported)==y)++c.correct;else ++c.wrong;
}
// Minimal raw chronological baseline with same ledger/watch state but no
// policy scoring or retention audit metadata. K denotes extra older slots.
template<size_t K> class LeanFifo {
 FifoMemory<K> memory_; ConceptBook book_;
 std::array<char,word_limit> watch_{};size_t len_{};
public:
 explicit LeanFifo(OwnerId id):memory_(id),book_(id){}
 const auto& memory()const{return memory_;}const auto& book()const{return book_;}
 bool watch(std::string_view w){if(memory_.closed()||!book_.find(w)||!concept_detail::valid_token(w))return false;len_=w.size();std::copy(w.begin(),w.end(),watch_.begin());return true;}
 auto teach(std::string_view w,Tick t,bool y){return book_.teach(memory_,w,t,y);}
 bool correct(uint32_t id,bool y){return book_.correct(memory_,id,y);}
 ContinuousStepResult next(OwnerId id,const OwnEvent& e){
  ContinuousStepResult r{};r.source_tick=e.source_tick;
  const auto a=memory_.append(id,e);
  if constexpr(std::is_same_v<decltype(a),const bool>)r.accepted=a;else r.accepted=a.accepted;
  if(r.accepted&&len_){const std::string_view w(watch_.data(),len_);r.watched=true;r.status=book_.ask(memory_,w,e.source_tick);r.candidate_count=book_.view(memory_,w).count;}
  return r;
 }
};
template<size_t K> constexpr size_t equal_k(){
 if constexpr(K==2)return 2;
 else if constexpr(sizeof(LeanFifo<K>)<=sizeof(SelectiveActor<>))return K;
 else return equal_k<K-1>();
}
template<class Actor> void teach_at(Actor& p,Tick t,bool y){
 auto id=p.teach(word,t,y);ck("same_teacher_mark",!!id);if(t==0)ck("watch_after_first_label",p.watch(word));
}
template<class Actor> bool valid_memory(const Actor& p,Tick now,size_t cap){
 const auto& m=p.memory();if(m.size()>cap||!m.size()||m.at(m.size()-1).source_tick!=now)return false;
 for(size_t j=1;j<m.size();++j)if(m.at(j-1).source_tick>=m.at(j).source_tick)return false;
 return true;
}
template<class Actor> void presence(Counts& c,const Actor& p){
 const auto v=p.book().view(p.memory(),word);c.marked_presence+=v.effective_marks;c.knowledge_steps+=v.effective_marks>0;
}
template<class M> void ticks(const M& m){
 std::cout<<'[';for(size_t i=0;i<m.size();++i){if(i)std::cout<<',';std::cout<<m.at(i).source_tick;}std::cout<<']';
}
template<class Actor> auto timed_next(Actor& p,OwnerId owner,const OwnEvent& e,long long& ns){
 auto before=std::chrono::steady_clock::now();auto r=p.next(owner,e);
 ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-before).count();return r;
}
void emit(const char* name,const char* split,Counts c){
 std::cout<<"{\"baseline\":\""<<name<<"\",\"split\":\""<<split<<"\",\"correct\":"<<c.correct<<",\"wrong\":"<<c.wrong
          <<",\"unknown\":"<<c.unknown<<",\"contradiction\":"<<c.contradiction<<",\"marked_presence\":"<<c.marked_presence
          <<",\"knowledge_steps\":"<<c.knowledge_steps<<"}\n";
}
}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 std::ifstream source(argv[1]);if(!source)return 2;
 constexpr size_t k=equal_k<12>();
 constexpr bool match_run=k>2&&k<12;
 LeanFifo<2> r1(1);LeanFifo<k> equal(1);
 SelectiveActor<> r2(1,RetentionMode::earliest_marked),r3(1,RetentionMode::latest_marked),r4(1,RetentionMode::concept_delta);
 SelectiveActor<> b(2,RetentionMode::concept_delta),c(3,RetentionMode::concept_delta);
 Counts pre[5]{},post[5]{},unmarked[5]{};
 unsigned na=0,nb=0,nc=0,n=0;Tick last=0;
 std::array<std::array<bool,16>,3> dropped{};
 char line[256];
 while(source.getline(line,sizeof line)){
  OwnerId o{};OwnEvent e{};if(!parse_event(line,o,e)||(n&&e.receipt_tick<last)||n>=41)return 3;
  ++n;last=e.receipt_tick;
  if(o==2){
   if(!nb)ck("foreign_rejected",!r4.next(o,e).accepted);
   auto rr=b.next(o,e);ck("B_arrival",rr.accepted);
   if(!e.alive)ck("B_terminal_no_new_selection",!b.last_retention().selection_called&&!b.teach(word,e.source_tick,true)&&!b.watch(word));
   ++nb;continue;
  }
  if(o==3){auto rr=c.next(o,e);ck("C_arrival",rr.accepted);if(!nc)ck("C_independent_birth",c.memory().size()==1&&c.book().size()==0);++nc;continue;}
  ++na;bool y=label_for(e);long long ns[5]{};
  const auto a1=timed_next(r1,o,e,ns[0]),a2=timed_next(r2,o,e,ns[1]),a3=timed_next(r3,o,e,ns[2]),a4=timed_next(r4,o,e,ns[3]);
  auto a5=a1;
  if constexpr(match_run)a5=timed_next(equal,o,e,ns[4]);
  const ContinuousStepResult arr[]{a1,a2,a3,a4,a5};
  ck("chronological_admission",a1.accepted&&a2.accepted&&a3.accepted&&a4.accepted&&a5.accepted);
  ck("unique_bounded_own_events",valid_memory(r1,e.source_tick,6)&&valid_memory(r2,e.source_tick,6)&&valid_memory(r3,e.source_tick,6)&&valid_memory(r4,e.source_tick,6)&&(!match_run||valid_memory(equal,e.source_tick,4+k)));
  for(unsigned i=0;i<(k==12?4u:5u);++i){add(pre[i],arr[i].status,y);if(!lesson(e.source_tick))add(unmarked[i],arr[i].status,y);}
  presence(pre[0],r1);presence(pre[1],r2);presence(pre[2],r3);presence(pre[3],r4);if constexpr(match_run)presence(pre[4],equal);else pre[4].marked_presence=pre[0].marked_presence,pre[4].knowledge_steps=pre[0].knowledge_steps;
  std::cout<<"{\"source_tick\":"<<e.source_tick<<",\"oracle\":"<<(y?"true":"false")<<",\"pre\":[";
  for(unsigned i=0;i<(k==12?4u:5u);++i){if(i)std::cout<<',';std::cout<<unsigned(arr[i].status);}
  std::cout<<"],\"counts\":[";for(unsigned i=0;i<(k==12?4u:5u);++i){if(i)std::cout<<',';std::cout<<arr[i].candidate_count;}
  std::cout<<"],\"R1_ticks\":";ticks(r1.memory());std::cout<<",\"R2_ticks\":";ticks(r2.memory());std::cout<<",\"R3_ticks\":";ticks(r3.memory());std::cout<<",\"R4_ticks\":";ticks(r4.memory());std::cout<<",\"equal_ticks\":";if constexpr(match_run)ticks(equal.memory());else if constexpr(k==2)ticks(r1.memory());else std::cout<<"null";
  const auto& d=r4.last_decision();const auto& ret=r4.last_retention();
  bool drops_ok=true;
  const SelectiveActor<>* actors[]{&r2,&r3,&r4};
  for(unsigned j=0;j<3;++j){
   const auto& outcome=actors[j]->last_retention();
   if(outcome.selection_called) drops_ok=drops_ok&&outcome.valid_selection&&outcome.proposed_drop==outcome.dropped_tick;
   if(outcome.dropped_tick){if(*outcome.dropped_tick>=16)return 6;dropped[j][*outcome.dropped_tick]=true;}
   for(Tick t=0;t<16;++t)if(dropped[j][t])drops_ok=drops_ok&&!concept_detail::retained(actors[j]->memory(),t)&&actors[j]->book().ask(actors[j]->memory(),word,t)==ConceptStatus::unknown;
  }
  // Output check after the JSON row below to preserve JSONL structure.

  std::cout<<",\"R4_scored_candidates\":"<<d.scored_candidates<<",\"R4_view_calls\":"<<d.concept_views<<",\"R4_loss\":"<<d.loss<<",\"R4_contradictions_lost\":"<<d.contradictions_lost<<",\"R4_drop\":";
  if(ret.dropped_tick)std::cout<<*ret.dropped_tick;else std::cout<<"null";
  std::cout<<",\"update_observed_ns\":[";for(unsigned i=0;i<(k==12?4u:5u);++i){if(i)std::cout<<',';std::cout<<ns[i];}std::cout<<"]}\n";
  ck("discarded_events_never_reappear",drops_ok);
  if(lesson(e.source_tick)){teach_at(r1,e.source_tick,y);teach_at(r2,e.source_tick,y);teach_at(r3,e.source_tick,y);teach_at(r4,e.source_tick,y);if constexpr(match_run)teach_at(equal,e.source_tick,y);}
  add(post[0],r1.book().ask(r1.memory(),word,e.source_tick),y);add(post[1],r2.book().ask(r2.memory(),word,e.source_tick),y);add(post[2],r3.book().ask(r3.memory(),word,e.source_tick),y);add(post[3],r4.book().ask(r4.memory(),word,e.source_tick),y);
  if constexpr(match_run)add(post[4],equal.book().ask(equal.memory(),word,e.source_tick),y);else post[4]=post[0];
  if(e.source_tick==0)ck("no_future_label",a4.status==ConceptStatus::unknown&&r4.book().ask(r4.memory(),word,1)==ConceptStatus::unknown);
 }
 if(!source.eof()||source.bad()||n!=41||na!=16||nb!=12||nc!=13)return 4;
 ck("isolated_books",b.book().size()==0&&c.book().size()==0&&b.memory().closed());
 const char* names[]{"R1_FIFO6","R2_earliest","R3_latest","R4_delta","R_equal_FIFO"};
 for(unsigned i=0;i<(k==12?4u:5u);++i){emit(names[i],"all16_pre",pre[i]);emit(names[i],"unmarked12_pre",unmarked[i]);emit(names[i],"all16_post",post[i]);}
 const auto* entry=r4.book().find(word);if(!entry||entry->mark_count!=4){ck("four_original_marks",false);return 5;}
 ck("four_original_marks",entry->mark_count==4&&entry->marks[0].original_label&&!entry->marks[1].original_label&&!entry->marks[2].original_label&&entry->marks[3].original_label);
 // Only after all scoring: check retained correction on the same mark;
 // explicit label mutation is an authorized semantic contract check, not
 // an extra teacher example or a change to the evaluation curriculum.
 const bool corrected=r4.correct(entry->marks[3].id,false);
 ck("retained_explicit_correction",corrected&&entry->marks[3].original_label&&!entry->marks[3].label&&entry->marks[3].corrected);
 ck("repeat_correction_refused",!r4.correct(entry->marks[3].id,true));
 ck("all_scored",pre[3].correct+pre[3].wrong+pre[3].unknown+pre[3].contradiction==16);
 std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failures\":"<<failures<<",\"R1_bytes\":"<<sizeof(r1)<<",\"R2_bytes\":"<<sizeof(r2)<<",\"R3_bytes\":"<<sizeof(r3)<<",\"R4_bytes\":"<<sizeof(r4)<<",\"equal_slots\":"<<4+k<<",\"equal_bytes\":"<<sizeof(equal)<<",\"equal_distinct_run\":"<<(match_run?"true":"false")<<"}\n";
 return failures?1:0;
}
