#define main teaching_cli_entry
#include "teaching_cli.cpp"
#undef main
using namespace genesis_nc;
int checks=0,failed=0;
void check(const char* tag,bool pass) {
 ++checks; failed+=!pass;
 std::cout<<"{\"check\":\""<<tag<<"\",\"pass\":"<<(pass?"true":"false")<<"}\n";
}
bool target(const OwnEvent& e){return e.actual==Action::collect_one&&e.grant==Grant::granted;}
bool marked(const ConceptBook& b,std::string_view w,Tick t){
 const auto* p=b.find(w); if(!p)return false;
 for(size_t i=0;i<p->mark_count;++i)if(p->marks[i].source_tick==t)return true;
 return false;
}
struct Counts {unsigned good{},bad{},unknown{};};
void add(Counts& c,ConceptStatus p,bool y){
 if(p==ConceptStatus::unknown||p==ConceptStatus::contradiction)++c.unknown;
 else if((p==ConceptStatus::supported)==y)++c.good;else ++c.bad;
}
void print(const char* mode,const char* split,Counts c){
 std::cout<<"{\"baseline\":\""<<mode<<"\",\"split\":\""<<split<<"\",\"correct\":"<<c.good<<",\"incorrect\":"<<c.bad<<",\"unknown\":"<<c.unknown<<"}\n";
}
int main(int argc,char** argv){
 Person a(1),b(2),c(3);
 if(argc!=2||!read_events(argv[1],{&a,&b,&c}))return 2;
 const auto& m=a.memory;
 std::ostringstream before;
 for(size_t i=0;i<m.size();++i){const auto& e=m.at(i);before<<e.source_tick<<':'<<unsigned(e.actual)<<':'<<unsigned(e.grant)<<':'<<unsigned(e.maintenance)<<':'<<unsigned(e.intent.reason)<<';';}
 constexpr std::string_view w=u8"澄取", z=u8"試詞";
 ConceptBook active(1),passive(1),contr(1);
 check("undefined_dynamic_word",active.ask(m,w,14)==ConceptStatus::unknown);
 check("teach_both_initial",!!active.teach(m,w,0,true)&&!!passive.teach(m,w,0,true));
 const auto initial=active.view(m,w);
 check("initial_known_and_unknown",initial.count>0&&initial.count<=128&&active.ask(m,w,0)==ConceptStatus::supported&&active.ask(m,w,14)==ConceptStatus::unknown);
 for(unsigned step=0;step<3;++step){
  const auto old=active.view(m,w);const auto q=clarify(active,m,w);
  if(!q.useful)break;
  const auto* ev=concept_detail::retained(m,q.source_tick);
  size_t best=old.count;Tick best_tick=0;
  for(size_t i=0;i<m.size();++i){
   const auto& item=m.at(i);if(marked(active,w,item.source_tick))continue;
   size_t yy=0,nn=0;for(size_t j=0;j<old.count;++j){auto t=evaluate(old.candidates[j],item);yy+=t!=Truth::no;nn+=t!=Truth::yes;}
   if(std::max(yy,nn)<best){best=std::max(yy,nn);best_tick=item.source_tick;}
  }
  check("minimax_choice",ev&&q.worst_remaining==best&&q.source_tick==best_tick&&q.worst_remaining<old.count);
  if(!ev)return 3;
  check("active_teacher_mark",!!active.teach(m,w,q.source_tick,target(*ev)));
  const auto after=active.view(m,w);
  check("candidate_reduction",after.count<=q.worst_remaining&&after.count<old.count);
  const OwnEvent* earliest=nullptr;for(size_t i=0;i<m.size();++i)if(!marked(passive,w,m.at(i).source_tick)){earliest=&m.at(i);break;}
  if(!earliest)return 4;
  check("passive_teacher_mark",!!passive.teach(m,w,earliest->source_tick,target(*earliest)));
  std::cout<<"{\"step\":"<<step+1<<",\"active_tick\":"<<q.source_tick<<",\"yes_remaining\":"<<q.yes_remaining<<",\"no_remaining\":"<<q.no_remaining<<",\"active_before\":"<<old.count<<",\"active_after\":"<<after.count<<",\"passive_tick\":"<<earliest->source_tick<<",\"passive_after\":"<<passive.view(m,w).count<<"}\n";
 }
 check("equal_mark_budget",active.find(w)->mark_count==passive.find(w)->mark_count);
 for(const auto* p:{&active,&passive}){
  const auto* e=p->find(w);Counts trained,untaught,dict,lookup,last,analytic;
  const bool last_label=e->marks[e->mark_count-1].label;
  for(size_t i=0;i<m.size();++i){const auto& v=m.at(i);bool y=target(v);auto prediction=p->ask(m,w,v.source_tick);
   if(marked(*p,w,v.source_tick))add(trained,prediction,y);
   else {add(untaught,prediction,y);add(dict,ConceptStatus::unknown,y);add(lookup,ConceptStatus::unknown,y);add(last,last_label?ConceptStatus::supported:ConceptStatus::denied,y);add(analytic,prediction,y);}
  }
  const char* mode=p==&active?"active":"passive";
  print(mode,"taught",trained);print(mode,"unmarked",untaught);
  if(p==&active){print("fixed_dictionary","active_unmarked",dict);print("lookup_only","active_unmarked",lookup);print("last_label","active_unmarked",last);print("same_info_elimination","active_unmarked",analytic);}
 }
 Counts common_a,common_p;for(size_t i=0;i<m.size();++i){const auto& v=m.at(i);if(!marked(active,w,v.source_tick)&&!marked(passive,w,v.source_tick)){add(common_a,active.ask(m,w,v.source_tick),target(v));add(common_p,passive.ask(m,w,v.source_tick),target(v));}}
 print("active","common_unmarked",common_a);print("passive","common_unmarked",common_p);
 check("missing_direction_both_unknown",evaluate({Feature::confirmed_direction,1,false},m.at(13))==Truth::unknown&&evaluate({Feature::confirmed_direction,1,true},m.at(13))==Truth::unknown);
 check("explicit_positive_negative",!!contr.teach(m,z,0,true));auto id=contr.teach(m,z,4,false);
 check("contradiction_from_identical_evidence",id&&contr.ask(m,z,0)==ConceptStatus::contradiction&&contr.view(m,z).count==0&&!clarify(contr,m,z).useful);
 check("explicit_correct",id&&contr.correct(m,*id,true));
 const auto* marks=contr.find(z);
 check("original_retained",marks&&marks->mark_count==2&&marks->marks[1].original_label==false&&marks->marks[1].label&&marks->marks[1].corrected&&marks->marks[1].source_tick==4&&marks->marks[1].id==*id);
 check("restored_and_repeat_correction_denied",contr.ask(m,z,0)==ConceptStatus::supported&&!contr.correct(m,*id,false));
 check("duplicate_denied",!contr.teach(m,z,0,true));
 check("foreign_owns_denied",!contr.teach(c.memory,z,4,true)&&contr.ask(c.memory,z,4)==ConceptStatus::unknown&&!contr.correct(c.memory,*id,false)&&!clarify(contr,c.memory,z).useful);
 check("terminal_read_only",!b.book.teach(b.memory,w,0,true)&&!clarify(b.book,b.memory,w).useful);
 check("unseen_event_denied",!contr.teach(m,z,999,true)&&contr.ask(m,z,999)==ConceptStatus::unknown);
 Memory<4> shortmem(1);ConceptBook shortbook(1);
 for(unsigned i=0;i<4;++i)if(!shortmem.append(1,m.at(i)))return 5;
 auto e_id=shortbook.teach(shortmem,w,0,true);
 for(unsigned i=4;i<m.size();++i)if(!shortmem.append(1,m.at(i)))return 6;
 check("evicted_evidence_not_recovered",e_id&&shortmem.evicted()&&shortbook.view(shortmem,w).effective_marks==0&&shortbook.ask(shortmem,w,0)==ConceptStatus::unknown&&shortbook.ask(shortmem,w,14)==ConceptStatus::unknown&&!shortbook.correct(shortmem,*e_id,false));
 check("invalid_token_rejection",!contr.teach(m,"a b",1,true)&&!contr.teach(m,std::string(65,'x'),1,true)&&!contr.teach(m,std::string("\xc0\xaf",2),1,true));
 ConceptBook cap(1);bool filled=true;
 for(unsigned i=0;i<8;++i)filled=filled&&!!cap.teach(m,std::string("詞")+std::to_string(i),0,true);
 check("eight_concept_limit",filled&&cap.size()==8&&!cap.teach(m,"ninth",0,true));
 for(unsigned i=1;i<16;++i)filled=filled&&!!cap.teach(m,"詞0",i,target(m.at(i)));
 check("sixteen_mark_limit",filled&&cap.find("詞0")->mark_count==16&&!clarify(cap,m,"詞0").useful);
 check("state_size",sizeof(Person)<=8192);
 std::ostringstream after;
 for(size_t i=0;i<m.size();++i){const auto& e=m.at(i);after<<e.source_tick<<':'<<unsigned(e.actual)<<':'<<unsigned(e.grant)<<':'<<unsigned(e.maintenance)<<':'<<unsigned(e.intent.reason)<<';';}
 check("memory_logical_immutable",before.str()==after.str());
 std::cout<<"{\"summary\":true,\"checks\":"<<checks<<",\"failed\":"<<failed<<",\"person_bytes\":"<<sizeof(Person)<<",\"book_bytes\":"<<sizeof(ConceptBook)<<"}\n";
 return failed?1:0;
}
