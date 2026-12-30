// External finite-corpus evaluator. Policy code receives generic Features
// and its own selected real Receipt only. Oracle evaluated afterward.
#include "learner.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>
using namespace genesis_nc13;
namespace {
struct Item{std::string id,split,path,blob,sha,family;std::size_t size{};};
bool hex(const std::string& s,size_t n){
 return s.size()==n&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});
}
std::string expected_id(size_t n){std::ostringstream s;s<<std::setw(3)<<std::setfill('0')<<n;return s.str();}
bool manifest(const std::filesystem::path& dir,std::vector<Item>& rows){
 std::ifstream in(dir/"manifest.tsv");if(!in)return false;
 std::string line;std::set<std::string> sha,fam,ids;size_t total=0;unsigned c[3]{};
 while(std::getline(in,line)){
  if(line.rfind("id\t",0)==0&&rows.empty())continue;
  std::istringstream s(line);std::array<std::string,7> p{};
  for(auto& x:p)if(!std::getline(s,x,'\t'))return false;
  if(s.peek()!=std::char_traits<char>::eof())return false;
  Item a{p[0],p[1],p[2],p[3],p[4],p[6],0};
  if(!std::all_of(p[5].begin(),p[5].end(),[](char x){return x>='0'&&x<='9';})||p[5].empty()||p[5].size()>6)return false;
  a.size=std::stoul(p[5]);
  if(a.id.size()!=3||!std::all_of(a.id.begin(),a.id.end(),[](char x){return x>='0'&&x<='9';})||!ids.insert(a.id).second||a.size==0||a.size>262144||!hex(a.blob,40)||!hex(a.sha,64)||a.family.empty()||!sha.insert(a.sha).second||!fam.insert(a.family).second)return false;
  int k=a.split=="train"?0:a.split=="same"?1:a.split=="cross"?2:-1;
  if(k<0||(!rows.empty()&&((rows.back().split=="same"&&k==0)||(rows.back().split=="cross"&&k!=2))))return false;
  ++c[k];total+=a.size;
  auto f=dir/(a.id+".bin");
  if(std::filesystem::is_symlink(f)||!std::filesystem::is_regular_file(f)||std::filesystem::file_size(f)!=a.size)return false;
  rows.push_back(a);
 }
 for(size_t i=1;i<=rows.size();++i)if(!ids.count(expected_id(i)))return false;
 return in.eof()&&!in.bad()&&rows.size()<=60&&c[0]>0&&c[1]>0&&c[2]>0&&c[0]<=36&&c[1]<=12&&c[2]<=12&&total<=8*1024*1024;
}
bool load(const std::filesystem::path& dir,const Item& a,std::vector<uint8_t>& x){
 std::ifstream in(dir/(a.id+".bin"),std::ios::binary);if(!in)return false;
 x.resize(a.size);in.read(reinterpret_cast<char*>(x.data()),static_cast<std::streamsize>(x.size()));
 return in.gcount()==static_cast<std::streamsize>(x.size())&&in.peek()==std::char_traits<char>::eof()&&!in.bad();
}
unsigned opidx(Op op){return static_cast<unsigned>(op);}
bool good(const Receipt& r,size_t n){return r.ok&&r.roundtrip_verified&&r.input_bytes==n&&opidx(r.op)<3;}
struct Metrics{uint64_t input{},output{},regret{},cpu{},maxwork{},maxzlib{};unsigned n{},explore{},invalid{},prediction_n{};double abs_error{};std::array<unsigned,3> distribution{};};
void add(Metrics& a,const Receipt& r,uint32_t best,bool exploration,const double* prediction){
 ++a.n; a.input+=r.input_bytes; a.output+=r.output_bytes;
 a.regret+=r.output_bytes>=best?r.output_bytes-best:0;
 a.cpu+=r.cpu_ns;a.maxwork=std::max(a.maxwork,r.workspace_peak_bytes);a.maxzlib=std::max(a.maxzlib,r.zlib_peak_bytes);
 ++a.distribution[opidx(r.op)];a.explore+=exploration;a.invalid+=!r.ok||!r.roundtrip_verified;
 if(prediction){const double reward=1.0-double(r.output_bytes)/double(r.input_bytes);a.abs_error+=std::abs(*prediction-reward);++a.prediction_n;}
}
void print_receipt(const Receipt& r){
 std::cout<<"{\"op\":"<<opidx(r.op)<<",\"input\":"<<r.input_bytes<<",\"output\":"<<r.output_bytes<<",\"ok\":"<<(r.ok?"true":"false")<<",\"roundtrip\":"<<(r.roundtrip_verified?"true":"false")<<",\"cpu_ns\":"<<r.cpu_ns<<",\"workspace\":"<<r.workspace_peak_bytes<<",\"zlib_workspace\":"<<r.zlib_peak_bytes<<"}";
}
void print_choice(const PolicyChoice& q,const Receipt& r,bool held_unchanged){
 std::cout<<"{\"predictions\":[";
 for(size_t i=0;i<3;++i){if(i)std::cout<<',';std::cout<<q.predictions[i];}
 std::cout<<"],\"exploration\":"<<(q.exploration?"true":"false")<<",\"held_model_unchanged\":"<<(held_unchanged?"true":"false")<<",\"actual_receipt\":";
 print_receipt(r);std::cout<<"}";
}
template<class Policy>bool act(Policy& p,const Features& f,const std::vector<uint8_t>& data,bool training,PolicyChoice& q,Receipt& r,bool& unchanged){
 const auto before=p.model();const auto count=p.training_updates();
 q=p.choose(f,training);if(!q.accepted)return false;
 r=execute(q.op,data);
 const bool learned=p.learn(f,r,training);
 unchanged=training || (p.model()==before&&p.training_updates()==count);
 return good(r,data.size())&&learned&&unchanged;
}
const char* policies[]{"B0_RAW","B1_FAST","B2_DENSE","B3_mean","B4_rule","B5_linear","B6_bucket","Oracle"};
void summary(const char* split,const char* name,const Metrics& x){
 std::cout<<"{\"split\":\""<<split<<"\",\"baseline\":\""<<name<<"\",\"n\":"<<x.n<<",\"input_bytes\":"<<x.input<<",\"output_bytes\":"<<x.output<<",\"regret_bytes\":"<<x.regret
 <<",\"cpu_ns\":"<<x.cpu<<",\"max_workspace\":"<<x.maxwork<<",\"max_zlib_workspace\":"<<x.maxzlib<<",\"explore\":"<<x.explore<<",\"invalid\":"<<x.invalid<<",\"distribution\":["<<x.distribution[0]<<','<<x.distribution[1]<<','<<x.distribution[2]<<"],\"prediction_mae\":";
 if(x.prediction_n)std::cout<<x.abs_error/x.prediction_n;else std::cout<<"null";
 std::cout<<",\"prediction_n\":"<<x.prediction_n<<",\"receipt_source\":\""<<((std::string_view(name)=="B3_mean"||std::string_view(name)=="B5_linear"||std::string_view(name)=="B6_bucket")?"actual_chosen_separate":"external_oracle_cache")<<"\"}\n";
}
}
int main(int argc,char** argv){
 if(argc!=2)return 2;
 const std::filesystem::path dir(argv[1]);
 std::vector<Item> items;
 if(!manifest(dir,items))return 3;
 MeanPolicy mean;LinearPolicy linear;BucketPolicy bucket;
 static_assert(sizeof(MeanPolicy)<=16384&&sizeof(LinearPolicy)<=16384&&sizeof(BucketPolicy)<=16384,"private state cap");
 Metrics metrics[4][8]{};
 std::cout<<std::setprecision(17);
 unsigned unique=0,chosen_ops=0,oracle_ops=0;
 for(const auto& a:items){
  std::vector<uint8_t> data;if(!load(dir,a,data))return 4;
  const Features f=observe(data);const bool train=a.split=="train";
  PolicyChoice q[3]{};Receipt chosen[3]{};bool held[3]{};
  // All three policy choices and own executions occur before oracle.
  for(unsigned pi=0;pi<3;++pi){
   bool ok=false;
   if(pi==0)ok=act(mean,f,data,train,q[pi],chosen[pi],held[pi]);
   else if(pi==1)ok=act(linear,f,data,train,q[pi],chosen[pi],held[pi]);
   else ok=act(bucket,f,data,train,q[pi],chosen[pi],held[pi]);
   if(!ok){
    std::cout<<"{\"failure\":\"invalid_owned_receipt_or_update\",\"id\":\""<<a.id<<"\",\"policy_index\":"<<pi<<",\"choice_accepted\":"<<(q[pi].accepted?"true":"false")<<",\"receipt\":";
    print_receipt(chosen[pi]);std::cout<<"}\n";return 5;
   }
  }
  chosen_ops+=3;
  std::array<Receipt,3> oracle;
  for(unsigned i=0;i<3;++i){oracle[i]=execute(static_cast<Op>(i),data);++oracle_ops;if(!good(oracle[i],data.size())){std::cout<<"{\"failure\":\"oracle_invalid_roundtrip\",\"id\":\""<<a.id<<"\",\"receipt\":";print_receipt(oracle[i]);std::cout<<"}\n";return 6;}}
  unsigned best=0;for(unsigned j=1;j<3;++j)if(oracle[j].output_bytes<oracle[best].output_bytes)best=j;
  const uint32_t bestbytes=oracle[best].output_bytes;
  for(unsigned j=0;j<3;++j)if(chosen[j].output_bytes!=oracle[opidx(chosen[j].op)].output_bytes){std::cout<<"{\"failure\":\"chosen_oracle_size_mismatch\"}\n";return 7;}
  const auto fixed=fixed_rule(f);const Receipt receipts[]{oracle[0],oracle[1],oracle[2],chosen[0],oracle[opidx(fixed)],chosen[1],chosen[2],oracle[best]};
  unsigned k=a.split=="train"?0:a.split=="same"?1:2;
  for(unsigned i=0;i<8;++i){
   int pi=i==3?0:i==5?1:i==6?2:-1;
   const double* pred=pi<0?nullptr:&q[pi].predictions[opidx(receipts[i].op)];
   const bool expl=pi>=0&&q[pi].exploration;
   add(metrics[k][i],receipts[i],bestbytes,expl,pred);
   add(metrics[3][i],receipts[i],bestbytes,expl,pred);
  }
  // External result rows contain oracle for audit, never fed to actors.
  std::cout<<"{\"id\":\""<<a.id<<"\",\"split\":\""<<a.split<<"\",\"features\":[";
  for(size_t i=0;i<5;++i){if(i)std::cout<<',';std::cout<<f.x[i];}
  std::cout<<"],\"B3\":";print_choice(q[0],chosen[0],held[0]);
  std::cout<<",\"B5\":";print_choice(q[1],chosen[1],held[1]);std::cout<<",\"B6\":";print_choice(q[2],chosen[2],held[2]);
  std::cout<<",\"B4_op\":"<<opidx(fixed)<<",\"oracle\":[";
  for(unsigned j=0;j<3;++j){if(j)std::cout<<',';print_receipt(oracle[j]);}
  std::cout<<"],\"oracle_best\":"<<best<<"}\n";
  ++unique;
 }
 const char* splits[]{"train","same","cross","all"};
 bool near=true;
 for(unsigned k=0;k<4;++k){
  for(unsigned j=0;j<8;++j)summary(splits[k],policies[j],metrics[k][j]);
  uint64_t fixed_best=std::min({metrics[k][0].output,metrics[k][1].output,metrics[k][2].output});
  uint64_t bestout=metrics[k][7].output;
  const double ratio=double(fixed_best-bestout)/double(metrics[k][7].input);
  near=near&&ratio<=0.005;
  std::cout<<"{\"headroom_split\":\""<<splits[k]<<"\",\"fixed_best_bytes\":"<<fixed_best<<",\"oracle_bytes\":"<<bestout<<",\"excess_fraction_input\":"<<ratio<<"}\n";
 }
 std::cout<<"{\"summary\":true,\"sources\":"<<unique<<",\"owned_actual_ops\":"<<chosen_ops<<",\"oracle_actual_ops\":"<<oracle_ops
          <<",\"B3_bytes\":"<<sizeof(mean)<<",\"B5_bytes\":"<<sizeof(linear)<<",\"B6_bytes\":"<<sizeof(bucket)
          <<",\"B3_training_updates\":"<<mean.training_updates()<<",\"B5_training_updates\":"<<linear.training_updates()<<",\"B6_training_updates\":"<<bucket.training_updates()
          <<",\"headroom_result\":\""<<(near?"INSUFFICIENT_DECISION_HEADROOM":"MEASURABLE_HEADROOM")<<"\"}\n";
 return unique==items.size()?0:8;
}
