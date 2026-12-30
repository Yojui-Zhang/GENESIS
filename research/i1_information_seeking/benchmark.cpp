// External weak citation-target evaluator. The index never receives
// targets; held queries are searched only after the frozen dev gate.
#include "retrieval.hpp"
#include "policy.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using namespace genesis_nc14;
namespace {
struct Task{std::string id,split,query;std::vector<DocId> origins,targets;};
bool ids(const std::string& s,std::vector<DocId>& out){
 std::istringstream in(s);std::string v;std::set<DocId> seen;
 while(std::getline(in,v,',')){
  if(v.size()!=3||!std::all_of(v.begin(),v.end(),[](char c){return c>='0'&&c<='9';}))return false;
  const auto n=static_cast<DocId>(std::stoul(v));if(n<1||n>150||!seen.insert(n).second)return false;
  out.push_back(n);
 }
 return !out.empty();
}
bool load_tasks(const std::filesystem::path& p,std::vector<Task>& tasks){
 std::ifstream in(p);if(!in)return false;
 std::string line;std::set<std::string> seen;int prev=-1;
 while(std::getline(in,line)){
  if(line.rfind("id\t",0)==0&&tasks.empty())continue;
  std::istringstream s(line);std::array<std::string,6> p{};
  for(auto& x:p)if(!std::getline(s,x,'\t'))return false;
  if(s.peek()!=std::char_traits<char>::eof())return false;
  Task t{p[0],p[1],p[2],{},{}};
  int phase=t.split=="dev"?0:t.split=="same"?1:t.split=="cross"?2:-1;
  if(phase<prev||phase<0||!seen.insert(t.id).second||t.query.empty()||t.query.size()>1024||!ids(p[3],t.origins)||!ids(p[4],t.targets))return false;
  for(auto d:t.targets)if(std::find(t.origins.begin(),t.origins.end(),d)!=t.origins.end())return false;
  prev=phase;tasks.push_back(std::move(t));
 }
 return in.eof()&&!in.bad()&&tasks.size()<=120;
}
const char* opname(Op op){return op==Op::title?"title":op==Op::body?"body":"combined";}
bool target(const Task& t,DocId id){return std::find(t.targets.begin(),t.targets.end(),id)!=t.targets.end();}
struct Readout{bool top1{},top3{},unknown{};double rr{};uint64_t cpu{};size_t lookups{},scored{};};
Readout assess(const Task& t,const SearchResult& r){
 Readout x{};x.unknown=r.hits.empty();x.cpu=r.cpu_ns;x.lookups=r.term_lookups;x.scored=r.scored_docs;
 for(size_t i=0;i<r.hits.size()&&i<3;++i){
  if(target(t,r.hits[i].id)){x.top3=true;x.top1=i==0;x.rr=1.0/double(i+1);break;}
 }
 return x;
}
bool safe_result(const Task& t,const SearchResult& r){
 if(!r.valid||r.hits.size()>3)return false;
 std::set<DocId> seen;
 for(const auto& h:r.hits)if(!seen.insert(h.id).second||std::find(t.origins.begin(),t.origins.end(),h.id)!=t.origins.end()||h.score<=0||h.line<1)return false;
 return true;
}
struct Sum{unsigned n{},one{},three{},unknown{},queries{};double rr{};uint64_t cpu{},lookups{},scored{};};
void add(Sum& m,Readout r){++m.n;m.one+=r.top1;m.three+=r.top3;m.unknown+=r.unknown;m.rr+=r.rr;m.cpu+=r.cpu;m.lookups+=r.lookups;m.scored+=r.scored;}
void emit(const char* split,const char* policy,const Sum& x){
 std::cout<<"{\"split\":\""<<split<<"\",\"policy\":\""<<policy<<"\",\"n\":"<<x.n<<",\"top1\":"<<x.one<<",\"top3\":"<<x.three<<",\"unknown\":"<<x.unknown<<",\"mrr\":"<<(x.n?x.rr/x.n:0)<<",\"cpu_ns\":"<<x.cpu<<",\"term_lookups\":"<<x.lookups<<",\"scored_docs\":"<<x.scored<<"}\n";
}
void hits(const SearchResult& r){
 std::cout<<'[';
 for(size_t i=0;i<r.hits.size();++i){
  if(i)std::cout<<',';
  const auto& h=r.hits[i];std::cout<<"{\"id\":"<<h.id<<",\"score\":"<<h.score<<",\"line\":"<<h.line<<"}";
 }
 std::cout<<']';
}
void result_row(const Task& t,Op op,const SearchResult& r,const Readout& x,const char* stage){
 std::cout<<"{\"stage\":\""<<stage<<"\",\"task\":\""<<t.id<<"\",\"split\":\""<<t.split<<"\",\"op\":\""<<opname(op)<<"\",\"hits\":";
 hits(r);std::cout<<",\"top1\":"<<(x.top1?"true":"false")<<",\"top3\":"<<(x.top3?"true":"false")<<",\"rr\":"<<x.rr<<",\"unknown\":"<<(x.unknown?"true":"false")<<",\"cpu_ns\":"<<x.cpu<<",\"term_lookups\":"<<x.lookups<<",\"scored_docs\":"<<x.scored<<"}\n";
}
}
int main(int argc,char**argv){
 if(argc!=4)return 2;
 const std::filesystem::path dir(argv[1]);Index index;
 if(!index.load(dir))return 3;
 std::vector<Task> tasks;
 if(!load_tasks(argv[2],tasks))return 4;
 std::set<DocId> targets;unsigned counts[3]{};
 for(const auto& t:tasks){for(auto x:t.targets)targets.insert(x);++counts[t.split=="dev"?0:t.split=="same"?1:2];}
 std::cout<<std::setprecision(17);
 const auto cost=index.cost();
 std::cout<<"{\"index\":true,\"documents\":"<<cost.documents<<",\"source_bytes\":"<<cost.source_bytes<<",\"lines\":"<<cost.lines<<",\"title_terms\":"<<cost.title_terms<<",\"body_terms\":"<<cost.body_terms<<",\"unique_terms\":"<<cost.unique_terms<<",\"term_entries\":"<<cost.term_entries<<",\"estimated_index_bytes\":"<<cost.estimate_bytes<<"}\n";
 std::ofstream best_mode(argv[3]);if(!best_mode)return 5;
 if(tasks.size()<30||targets.size()<10||counts[0]==0||counts[1]==0||counts[2]==0){
  best_mode<<"combined\n";
  std::cout<<"{\"summary\":true,\"source_qualified\":false,\"tasks\":"<<tasks.size()<<",\"targets\":"<<targets.size()<<",\"gate\":\"SOURCE_INSUFFICIENT\",\"learning\":false,\"held_searches\":0}\n";
  return 0;
 }
 Sum dev[3]{};unsigned any=0,unique[3]{},n=0;
 for(const auto& t:tasks){
  if(t.split!="dev")break; // absolutely no held retrieval before gate
  std::array<bool,3> ok{};
  for(unsigned i=0;i<3;++i){
   const auto op=static_cast<Op>(i);const auto r=index.search(t.query,op,t.origins);
   if(!safe_result(t,r))return 6;
   const auto x=assess(t,r);ok[i]=x.top1;add(dev[i],x);result_row(t,op,r,x,"dev_gate");
  }
  unsigned wins=unsigned(ok[0])+unsigned(ok[1])+unsigned(ok[2]);any+=wins>0;
  if(wins==1)for(unsigned i=0;i<3;++i)if(ok[i])++unique[i];
  ++n;
 }
 unsigned best=0;
 for(unsigned i=1;i<3;++i)if(dev[i].one>dev[best].one)best=i;
 const double h=double(any-dev[best].one)/double(n);
 unsigned distinct=0;for(auto u:unique)distinct+=u>=3;
 const bool gate=h>=0.10&&distinct>=2&&n>=9;
 best_mode<<opname(static_cast<Op>(best))<<'\n';
 for(unsigned i=0;i<3;++i)emit("dev_gate",opname(static_cast<Op>(i)),dev[i]);
 std::cout<<"{\"gate\":\""<<(gate?"QUALIFIED":"INSUFFICIENT_RETRIEVAL_HEADROOM")<<"\",\"dev_n\":"<<n<<",\"any_hit\":"<<any<<",\"best_fixed\":\""<<opname(static_cast<Op>(best))<<"\",\"best_hits\":"<<dev[best].one<<",\"headroom\":"<<h<<",\"unique_wins\":["<<unique[0]<<','<<unique[1]<<','<<unique[2]<<"]}\n";
 if(!gate){
  std::cout<<"{\"summary\":true,\"source_qualified\":true,\"tasks\":"<<tasks.size()<<",\"targets\":"<<targets.size()<<",\"learning\":false,\"held_searches\":0,\"result\":\"INSUFFICIENT_RETRIEVAL_HEADROOM\"}\n";
  return 0;
 }
 // Only the qualified path reaches further evaluation. No held queries
 // have been searched before this point. Dev weak feedback only.
 MeanPolicy mean;LinearPolicy linear;
 static_assert(sizeof(MeanPolicy)<=16384&&sizeof(LinearPolicy)<=16384,"private strategy limit");
 Sum sums[3][7]{};
 unsigned held_searches=0;
 const char* names[]{"B0_TITLE","B1_BODY","B2_COMBINED","B3_mean","B4_rule","B5_online","Oracle"};
 const char* splits[]{"dev","same","cross"};
 for(const auto& t:tasks){
  const bool training=t.split=="dev";unsigned k=training?0:t.split=="same"?1:2;
  const auto feat=index.features(t.query);
  const auto mean_before=mean.model();const auto linear_before=linear.model();
  const auto um=mean.training_updates(),ul=linear.training_updates();
  const auto cm=mean.choose(feat,training),cl=linear.choose(feat,training);
  if(!cm.accepted||!cl.accepted)return 7;
  // Separate actual chosen searches before oracle. Only own chosen
  // target-match reward provided as explicit offline weak supervision.
  const auto rm=index.search(t.query,cm.op,t.origins),rl=index.search(t.query,cl.op,t.origins);
  if(!safe_result(t,rm)||!safe_result(t,rl))return 8;
  const auto am=assess(t,rm),al=assess(t,rl);
  if(!mean.learn(feat,cm.op,am.top1,training)||!linear.learn(feat,cl.op,al.top1,training))return 9;
  if(!training&&(!(mean.model()==mean_before)||!(linear.model()==linear_before)||mean.training_updates()!=um||linear.training_updates()!=ul))return 10;
  add(sums[k][3],am);add(sums[k][5],al);
  result_row(t,cm.op,rm,am,"B3_actual_chosen");result_row(t,cl.op,rl,al,"B5_actual_chosen");
  const auto rule=fixed_rule(feat);
  const auto fr=index.search(t.query,rule,t.origins);
  if(!safe_result(t,fr))return 11;
  const auto ar=assess(t,fr);add(sums[k][4],ar);result_row(t,rule,fr,ar,"B4_actual_rule");
  // Oracle and fixed baselines are evaluator-side, no actor input.
  Readout opt{};bool first=true;
  for(unsigned i=0;i<3;++i){
   const auto op=static_cast<Op>(i);const auto rr=index.search(t.query,op,t.origins);
   if(!safe_result(t,rr))return 12;
   const auto x=assess(t,rr);add(sums[k][i],x);result_row(t,op,rr,x,"external_fixed");
   if(first||x.top1>opt.top1||(x.top1==opt.top1&&x.top3>opt.top3)||(x.top1==opt.top1&&x.top3==opt.top3&&x.rr>opt.rr)){opt=x;first=false;}
  }
  add(sums[k][6],opt);
  std::cout<<"{\"policy_state\":true,\"task\":\""<<t.id<<"\",\"training\":"<<(training?"true":"false")
           <<",\"B3_explore\":"<<(cm.exploration?"true":"false")<<",\"B5_explore\":"<<(cl.exploration?"true":"false")
           <<",\"B3_predictions\":["<<cm.predictions[0]<<','<<cm.predictions[1]<<','<<cm.predictions[2]<<"]"
           <<",\"B5_predictions\":["<<cl.predictions[0]<<','<<cl.predictions[1]<<','<<cl.predictions[2]<<"]"
           <<",\"B3_updates\":"<<mean.training_updates()<<",\"B5_updates\":"<<linear.training_updates()<<"}\n";
  if(!training)held_searches+=6;
 }
 for(unsigned k=0;k<3;++k)for(unsigned j=0;j<7;++j)emit(splits[k],names[j],sums[k][j]);
 std::cout<<"{\"summary\":true,\"source_qualified\":true,\"tasks\":"<<tasks.size()<<",\"targets\":"<<targets.size()<<",\"learning\":true,\"held_searches\":"<<held_searches<<",\"B3_bytes\":"<<sizeof(mean)<<",\"B5_bytes\":"<<sizeof(linear)<<",\"B3_updates\":"<<mean.training_updates()<<",\"B5_updates\":"<<linear.training_updates()<<"}\n";
 return 0;
}
