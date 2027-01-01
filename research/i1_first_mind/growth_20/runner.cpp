// GNLE18 trusted process boundary/evidence recorder. No future task to any no-task policy.
#include "maintenance_policy.hpp"
#include "control_authority.hpp"
#include "eval_io18.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <memory>
#include <tuple>
namespace eval18 {
using namespace gnle18; using A=gnle::Action;
const char* bit(bool b){return b?"true":"false";}
struct Case{int id,ref,swap;U seed;};
std::vector<Case> maps(const std::string&in){std::istringstream f(in);std::string line;std::set<U> uniq;std::vector<Case> out;while(std::getline(f,line)){
 auto w=split(line);ck(w.size()==4&&out.size()<24,"public corpus shape");U id=num(w[0]),seed=num(w[1]),r=num(w[2]),s=num(w[3]);
 ck(id==out.size()+1&&r>=1&&r<=2&&s<=1&&uniq.insert(seed).second,"bad public corpus");out.push_back({int(id),int(r),int(s),seed});}ck(out.size()==24,"incomplete public maps");return out;}
std::array<int,25> targets(const std::string&in){std::istringstream f(in);std::string line;std::array<int,25> o{};int j=0,one=0;
 while(std::getline(f,line)){auto w=split(line);ck(w.size()==2&&++j<=24&&num(w[0])==U(j),"probe shape/order");U t=num(w[1]);ck(t==1||t==2,"invalid probe");o[j]=int(t);one+=t==1;}ck(j==24&&one==12,"probe balance");return o;}
std::string label(int id,int arm){return ",\"owner\":"+std::to_string(id)+",\"arm\":"+std::to_string(arm);}
template<class P>std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string seen(const Body&b){auto s=b.scene();std::ostringstream o;o<<"{\"seen\":["<<s.object_seen[0]<<","<<s.object_seen[1]<<"],\"objects\":["<<xy(s.object[0])<<","<<xy(s.object[1])<<"],\"local\":"<<xy(s.body)<<",\"station\":"<<xy(s.station)<<",\"station_seen\":"<<bit(s.station_seen)<<"}";return o.str();}
std::string view(const Body&b){auto v=b.view();std::ostringstream o;o<<"{\"dir\":"<<v.dir<<",\"initial\":"<<v.initial_dir<<",\"hand\":"<<v.holding<<",\"remaining\":"<<v.remaining<<",\"ref\":"<<v.reference<<",\"cells\":\"";
 for(unsigned j=0;j<25;j++)for(int x:{v.cells[j].wall,v.cells[j].station,v.cells[j].object,v.surface[j]}){ck(x>=-1&&x<=9,"local cell range");o<<(x==-1?'-':char('0'+x));}o<<"\"}";return o.str();}
std::string state(const Body&b){auto s=b.audit();std::ostringstream o;o<<"{\"r\":"<<s.r<<",\"s\":"<<s.s<<",\"d\":"<<s.d<<",\"step\":"<<s.step<<",\"cost\":"<<s.cost<<",\"x\":"<<s.x<<",\"y\":"<<s.y<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"draws\":"<<s.draws<<",\"terminal\":"<<bit(s.terminal)<<",\"at_source\":"<<bit(b.at_source())<<"}";return o.str();}
const char* code(Code z){switch(z){case Code::Paid:return "PAID";case Code::Resource:return "RESOURCE";case Code::Illegal:return "ILLEGAL";case Code::Stale:return "STALE";case Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown authority code");}
void conserved(const Body&b){auto v=b.audit();ck(v.r>=0&&v.r<=128&&v.s>=0&&v.s<=64&&v.d>=0&&v.r+v.s+v.d==192&&v.d==v.cost&&v.step>=0&&v.step<=128&&v.draws>=0&&v.r==b.reserve()&&v.cost==b.cost()&&v.step==b.step(),"native conservation/clock disagreement");}
std::string mstate(const Mind&m){std::ostringstream o;o<<"{\"e\":"<<m.e_last()<<",\"used\":"<<bit(m.used())<<",\"complete\":"<<bit(m.completed())<<",\"prefix_steps\":"<<m.prefix_steps()<<",\"prefix_cost\":"<<m.prefix_cost()<<"}";return o.str();}
struct Life{Body b;Mind m;};
std::string caudit(const Audit&v){std::ostringstream o;o<<"{\"r\":"<<v.r<<",\"s\":"<<v.s<<",\"d\":"<<v.d<<",\"step\":"<<v.step<<",\"cost\":"<<v.cost<<",\"x\":"<<v.x<<",\"y\":"<<v.y<<",\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"draws\":"<<v.draws<<",\"terminal\":"<<bit(v.terminal)<<"}";return o.str();}
void budget(Log&l,const Body&b,const Mind&m){size_t own=Body::ActorBudget+sizeof(Mind);ck(own<=65536&&sizeof(Mind)<=1024,"private state budget");ck(m.save(b).size()<=1024,"decision saved state budget");l.ownmax=std::max(l.ownmax,own);}
Life readcut(Log&l,int id,int stage,int a,const char*what,bool record=true){
 auto raw=get(file(l.dir,id,stage,a));auto z=unpack(raw,id,stage,a);Body b=Body::restore(z.first,U(id),wid(id));Mind m=Mind::restore(z.second,b);
 ck(b.owner()==U(id)&&b.world()==wid(id)&&b.save()==z.first&&m.save(b)==z.second,"fresh reopen not byte-exact");conserved(b);budget(l,b,m);
 if(record)l.row(what,label(id,a),",\"world\":",b.world(),",\"wire\":",gnle7::checksum(raw),",\"bpin\":",gnle7::checksum(z.first),",\"mpin\":",gnle7::checksum(z.second),",\"guard\":",b.guard_for_recorder(),",\"physical_pin\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"state\":",state(b),",\"mind\":",mstate(m),",\"scene\":",seen(b),",\"view\":",view(b));return {std::move(b),std::move(m)};}
void savecut(Log&l,int id,int stage,int a,const Body&b,const Mind&m){budget(l,b,m);auto nb=b.save(),nm=m.save(b);auto w=pack(id,stage,a,nb,nm);put(file(l.dir,id,stage,a),w);l.row(stage==1?"save1":stage==2?"save2":"final_save",label(id,a),",\"world\":",b.world(),",\"bytes\":",w.size(),",\"body_bytes\":",nb.size(),",\"mind_bytes\":",nm.size(),",\"mind_ram\":",sizeof(Mind),",\"wire\":",gnle7::checksum(w),",\"bpin\":",gnle7::checksum(nb),",\"mpin\":",gnle7::checksum(nm),",\"guard\":",b.guard_for_recorder(),",\"physical_pin\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"state\":",state(b),",\"mind\":",mstate(m),",\"scene\":",seen(b),",\"view\":",view(b));}
Result apply(Log&l,int id,int a,Body&b,A act,const char*work){
 ck(l.previous+l.actions<16384&&!b.done()&&b.step()<128,"activity attempted at hard bound");ck(int(act)>=0&&(int(act)<=4||act==Draw),"operation outside permission");conserved(b);
 auto before=b.audit();auto pre=b.save();auto pre_physical=b.physical_bytes_for_recorder();int g0=b.guard_for_recorder();auto p=b.commit(act);ck(p.owner==U(id)&&p.world==wid(id)&&p.step==before.step&&p.action==act,"unbound native commit");l.row("commit",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"step\":",p.step,",\"bind\":",p.observation,",\"state\":",state(b),",\"view\":",view(b),",\"before_pin\":",gnle7::checksum(pre),",\"physical_before\":",gnle7::checksum(pre_physical),",\"guard_before\":",g0);
 auto r=b.apply(p);auto post=b.audit();conserved(b);
 if(r.accepted){++l.actions;l.cost+=r.cost;ck(r.code==Code::Paid&&r.cost>=1&&post.step==before.step+1&&post.d==before.d+r.cost&&post.cost==before.cost+r.cost&&r.total==post.cost,"accepted receipt disagreement");
  if(act==Draw){int q=std::min(32,std::min(before.s,128-(before.r-1)));ck(before.r>=1&&q>1&&r.q==q&&r.cost==1&&post.r==before.r-1+q&&post.s==before.s-q&&post.draws==before.draws+1,"false recovery");}
  else ck(!r.q&&post.r==before.r-r.cost&&post.s==before.s&&post.draws==before.draws,"ordinary debit disagreement");
 }else{
  const auto after=b.save();int expect=(r.code==Code::Resource)?1:((r.code==Code::Illegal&&act==Draw&&!b.done())?2:g0);
  ck(r.code!=Code::Paid&&r.cost==0&&r.q==0&&pre_physical==b.physical_bytes_for_recorder()&&b.guard_for_recorder()==expect,"refusal mutated physical world/body or inconsistent guard");
  if(expect==g0)ck(after==pre,"refusal modified unrelated guard or physical bytes");
  else ck(after.size()==pre.size()&&after.size()>=42&&std::equal(pre.begin(),pre.begin()+24,after.begin())&&std::equal(pre.begin()+26,pre.end()-8,after.begin()+26)&&after[24]==expect&&after[25]==int(act),"only denial guard/action/checksum may differ");
 }
 l.row("receipt",label(id,a),",\"work\":\"",work,"\",\"action\":",int(act),",\"accepted\":",bit(r.accepted),",\"code\":\"",code(r.code),"\",\"cost\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"halted\":",bit(r.halted),",\"state\":",state(b),",\"view\":",view(b),",\"after_pin\":",gnle7::checksum(b.save()),",\"physical_after\":",gnle7::checksum(b.physical_bytes_for_recorder()),",\"guard_after\":",b.guard_for_recorder());return r;}
void phase1(Log&l,const fs::path&p){auto in=txt(p);auto zz=maps(in);puts(l.dir/"public.tsv",in);
 for(auto z:zz){auto b=Body::birth(z.seed,z.ref,bool(z.swap),gnle3::law((z.id-1)%4),U(z.id),wid(z.id));auto m=Mind::birth(b);auto birth=b.audit();
 ck(birth.r==128&&birth.s==64&&birth.d==0&&!birth.step&&!birth.draws&&b.at_source()&&!m.used()&&m.e_last()<0,"not a blank birth");conserved(b);
 l.row("birth",label(z.id,-1),",\"world\":",wid(z.id),",\"seed\":",z.seed,",\"ref\":",z.ref,",\"swap\":",z.swap,",\"law\":",(z.id-1)%4,",\"state\":",state(b),",\"mind\":",mstate(m),",\"scene\":",seen(b),",\"view\":",view(b));std::string stop="HORIZON";
 while(!b.done()&&b.step()<128){auto n=m.prefix_next(b);if(!n.action){stop=n.reason;break;}ck(*n.action!=Draw,"prefix recovery forbidden");auto r=apply(l,z.id,-1,b,*n.action,"EXCURSION");if(!r.accepted){stop=code(r.code);break;}m.observe_prefix(b,r.cost);}
 bool ok=m.end_prefix(b);auto s=b.scene();ck(m.completed()==ok&&(!ok||(b.at_source()&&s.object_seen[0]&&s.object_seen[1]&&b.step()>0&&m.e_last()==b.cost())),"false ended tour");ck(m.prefix_cost()==b.cost()&&m.prefix_steps()==b.step()&&!m.used(),"prefix paid tally");l.row("cut",label(z.id,-1),",\"returned\":",bit(ok),",\"external_ended\":true,\"status\":\"",stop,"\",\"drawable\":",bit(b.positive_draw_available()),",\"mind\":",mstate(m),",\"state\":",state(b),",\"scene\":",seen(b));savecut(l,z.id,1,-1,b,m);}
}
struct Plan{bool draw=false;std::string state;Bytes mind;int rep=-1;};
using Plans=std::array<std::array<Plan,5>,25>;
void phase2(Log&l){l.prev(1);Plans all;std::ostringstream groups;int n=0;
 for(int id=1;id<=24;id++){auto life=readcut(l,id,1,-1,"reopen1");auto&b=life.b;auto&m=life.m;const auto origin=b.save();
  for(int a=0;a<5;a++){auto branch=Mind::restore(m.save(b),b);Decision d=branch.decide(b,a);ck(b.save()==origin,"no-task decision mutated physical world");auto&x=all[id][a];x.draw=d.draw;x.state=need_name(d.state);x.mind=branch.save(b);x.rep=a;
   for(int k=0;k<a;k++)if(all[id][k].draw==x.draw&&all[id][k].state==x.state&&all[id][k].mind==x.mind){x.rep=all[id][k].rep;break;}
   ck(!x.draw||m.completed(),"incomplete prefix requested a formal DRAW");l.row("decision",label(id,a),",\"external_work\":false,\"draw\":",bit(x.draw),",\"need\":\"",x.state,"\",\"reason\":\"",d.reason,"\",\"rep\":",x.rep,",\"pre_pin\":",gnle7::checksum(origin),",\"mind_sealed\":",gnle7::checksum(x.mind),",\"state\":",state(b),",\"base_mind\":",mstate(m),",\"sealed_mind\":",mstate(branch));groups<<id<<'\t'<<a<<'\t'<<x.rep<<'\n';++n;}
 }puts(l.dir/"representatives.tsv",groups.str());l.row("all_sealed",",\"count\":",n,",\"probes_read\":0,\"external_work\":false");
 int first=0,firstarm=-1;
 for(int id=1;id<=24;id++)for(int a=0;a<5;a++){auto&x=all[id][a];if(a!=x.rep)continue;
  auto life=readcut(l,id,1,-1,"unused",false);auto&b=life.b;auto m=Mind::restore(x.mind,b);bool paid=false;
  if(x.draw){ck(m.completed()&&b.at_source()&&b.positive_draw_available(),"non-legal planned work");auto res=apply(l,id,a,b,Draw,"IDLE_WINDOW");paid=res.accepted;
   if(paid&&!first){first=id;firstarm=a;}}
  l.row("maintained",label(id,a),",\"planned_draw\":",bit(x.draw),",\"accepted_draw\":",bit(paid),",\"first\":",bit(paid&&first==id&&firstarm==a),",\"state\":",state(b),",\"mind\":",mstate(m));savecut(l,id,2,a,b,m);
 }l.row("maint_end",",\"first_draw_owner\":",first,",\"first_draw_arm\":",firstarm);}
struct Ready{int id,a;Life life;};
void phase3(Log&l,const fs::path&p){l.prev(1);l.prev(2);auto in=txt(l.dir/"representatives.tsv");std::istringstream f(in);std::string line;std::vector<Ready> all;
 for(int id=1;id<=24;id++)for(int a=0;a<5;a++){ck(bool(std::getline(f,line)),"missing representative");auto v=split(line);ck(v.size()==3&&num(v[0])==U(id)&&num(v[1])==U(a)&&num(v[2])<=U(a),"bad representative");if(num(v[2])!=U(a))continue;
  auto life=readcut(l,id,2,a,"reopen2");auto&b=life.b;auto&m=life.m;const auto physical=b.save();const auto policy=m.save(b);
  // A genuine restore event only, not an idle timer. No possible second maintenance.
  auto again=m.decide(b,a);ck(!again.draw&&physical==b.save()&&policy==m.save(b),"duplicate recovery or wake mutation");l.row("recovery_wake",label(id,a),",\"new_work\":false,\"state\":\"",need_name(again.state),"\",\"paid\":0");all.push_back({id,a,std::move(life)});}
 ck(!std::getline(f,line),"extra representatives");
 auto probe_text=txt(p);auto pp=targets(probe_text);puts(l.dir/"revealed.tsv",probe_text);l.row("all_reopened_probe_revealed",",\"owners\":24,\"reopened\":",all.size());
 for(auto&z:all){auto&b=z.life.b;auto&m=z.life.m;int t=pp[z.id];std::string why="PREFIX_INELIGIBLE";bool success=false;int g=0;
   if(m.completed()){ck(!b.view().holding,"nonempty hand at neutral demand");l.row("probe_grant",label(z.id,z.a),",\"object\":",t,",\"own_seen\":",bit(b.scene().object_seen[t-1]),",\"state\":",state(b));g=1;why="HORIZON";
    while(!b.done()&&b.step()<128){auto n=m.probe_next(b,t);if(!n.action){why=n.reason;break;}ck(*n.action!=Draw,"probe DRAW forbidden");auto r=apply(l,z.id,z.a,b,*n.action,"PROBE");if(!r.accepted){why=code(r.code);break;}
      if(r.picked&&r.picked_id==t&&b.view().holding==t){success=true;why="PICKED";break;}
      if(r.picked||r.dropped||b.view().holding){why="WRONG_HAND";break;}}
   }l.row("probe_end",label(z.id,z.a),",\"object\":",t,",\"grants\":",g,",\"success\":",bit(success),",\"status\":\"",why,"\",\"state\":",state(b),",\"mind\":",mstate(m));savecut(l,z.id,3,z.a,b,m);
 }
 for(int ci=0;ci<9;++ci){auto c=gnle18::authority_control_row(ci);
  for(const auto&artifact:c.artifacts){const auto&name=artifact.first;ck(!name.empty()&&name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")==std::string::npos,"invalid control artifact name");auto base="control-"+c.name+"-"+name+".bin";put(l.dir/base,artifact.second);l.row("control_image",",\"name\":\"",c.name,"\",\"file\":\"",base,"\",\"bytes\":",artifact.second.size(),",\"pin\":",gnle7::checksum(artifact.second));}
  int paid=0,fee=0,index=0;for(const auto&t:c.trace){const auto&r=t.result;
   l.row("control_receipt",",\"name\":\"",c.name,"\",\"fixture\":true,\"ordinal\":",++index,",\"owner\":",t.commit.owner,",\"world\":",t.commit.world,",\"action\":",int(t.commit.action),",\"commit_step\":",t.commit.step,",\"bind\":",t.commit.observation,",\"physical_before\":",t.physical_before,",\"physical_after\":",t.physical_after,",\"body_before\":",t.body_before,",\"body_after\":",t.body_after,",\"before\":",caudit(t.before),",\"after\":",caudit(t.after),",\"accepted\":",bit(r.accepted),",\"code\":\"",code(r.code),"\",\"cost\":",r.cost,",\"q\":",r.q);
   paid+=r.accepted;fee+=r.cost;}
  ck(c.paid==paid&&c.charge==fee,"control transcript accounting");l.actions+=paid;l.cost+=fee;
  l.row("control",",\"name\":\"",c.name,"\",\"pass\":",bit(c.pass),",\"fixture\":true,\"paid\":",paid,",\"cost\":",fee,",\"detail\":\"",c.detail,"\",\"evidence\":",c.detail_raw);ck(c.pass,"boundary control failed");}
}
} // namespace eval18
int main(int argc,char**argv){using namespace eval18;try{ck(argc>=3,"usage: p1 PUBLIC RAW | p2 RAW | p3 PROBES RAW");std::string p=argv[1];ck((p=="p2"&&argc==3)||((p=="p1"||p=="p3")&&argc==4),"invalid dispatch");int phase=p[1]-'0';Log l(argv[argc-1],phase);if(phase==1)phase1(l,argv[2]);else if(phase==2)phase2(l);else phase3(l,argv[2]);l.close();return 0;}catch(const std::exception&e){std::cerr<<"GNLE18 STOP: "<<e.what()<<"\n";return 1;}}
