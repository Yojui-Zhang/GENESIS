// LIFE-INTEGRITY-01 frozen engineering evaluator. No new research life.
#include "life_integrity.hpp"
#include "../growth_23/eval_io21.hpp"
#include "../growth_23/paid_body.hpp"
#include "../growth_23/guided_life.hpp"
#include <array>
#include <iostream>
#include <tuple>
#include <type_traits>

// Existing narrowly trusted engineering constructor pattern, separate fixture
// identity, unchanged Body/Carry/physical law. No balance, clock or state setter.
namespace gnle18 {
struct AuthorityControls18 {
 static Body fixture(int i){
    gnle3::TerrainLayout t;auto&g=t.base;g.n=7;g.start={3,3};g.dir=0;
    g.task=gnle::Task::Carry;g.target_object=g.target_station=1;g.cells.resize(49);t.surface.resize(49);
    for(int y=0;y<7;++y)for(int x=0;x<7;++x){const int k=7*y+x;bool wall=x==0||y==0||x==6||y==6;g.cells[k].wall=wall;t.surface[k]=wall?-1:2;}
    g.cells[2*7+3].object=1;g.cells[1*7+5].object=2;g.cells[5*7+1].station=1;g.cells[5*7+5].station=2;
    return Body(gnle11::Carry::fixture_birth18(std::move(t),gnle3::law(0),910100U+unsigned(i),920100U+unsigned(i)));
 }
};
}
namespace li_eval {
using namespace eval21;using gnle18::Body;using gnle18::Result;using gnle18::Code;using A=gnle::Action;
using gnle21::PaidBody;using gnle21::Guided;using life_integrity::Life;
using E=gnle19::Evidence;using WE=gnle20::WorkEvidence;
const char* bit(bool b){return b?"true":"false";}
const std::array<std::pair<int,int>,5> cases{{{6,1},{14,1},{15,1},{1,2},{2,2}}};
std::string tag(int id){return ",\"owner\":"+std::to_string(id);}
template<class P>std::string xy(P p){return "["+std::to_string(p.x)+","+std::to_string(p.y)+"]";}
std::string state(const Body&b){auto s=b.audit();auto ss=b.scene();std::ostringstream o;o<<"{\"r\":"<<s.r<<",\"s\":"<<s.s<<",\"d\":"<<s.d<<",\"step\":"<<s.step<<",\"cost\":"<<s.cost<<",\"x\":"<<s.x<<",\"y\":"<<s.y<<",\"dir\":"<<s.dir<<",\"hand\":"<<s.holding<<",\"draws\":"<<s.draws<<",\"terminal\":"<<bit(s.terminal)<<",\"at_source\":"<<bit(b.at_source())<<",\"own_objects\":["<<xy(ss.object[0])<<","<<xy(ss.object[1])<<"],\"seen\":["<<ss.object_seen[0]<<","<<ss.object_seen[1]<<"]}";return o.str();}
std::string view(const Body&b){auto v=b.view();std::ostringstream o;o<<"{\"dir\":"<<v.dir<<",\"hand\":"<<v.holding<<",\"remaining\":"<<v.remaining<<",\"cells\":\"";for(unsigned j=0;j<25;++j)for(int x:{v.cells[j].wall,v.cells[j].station,v.cells[j].object,v.surface[j]}){ck(x>=-1&&x<=9,"local view range");o<<(x==-1?'-':char('0'+x));}return o.str()+"\"}";}
const char* code(Code z){switch(z){case Code::Paid:return "PAID";case Code::Resource:return "RESOURCE";case Code::Illegal:return "ILLEGAL";case Code::Stale:return "STALE";case Code::Blocked:return "BLOCKED";}throw std::runtime_error("unknown authority");}
std::string js(const std::string&s){std::ostringstream o;o<<'"';for(unsigned char c:s){if(c=='"'||c=='\\')o<<'\\'<<char(c);else if(c<32)o<<' ';else o<<char(c);}o<<'"';return o.str();}
std::string original(int id,int st){return "joint"+std::to_string(st)+"-0-"+std::to_string(id)+".bin";}
U pin(const Bytes&x){return gnle7::checksum(x);}
void conserve(const Body&b){auto q=b.audit();ck(q.r>=0&&q.r<=128&&q.s>=0&&q.s<=64&&q.d>=0&&q.r+q.s+q.d==192&&q.d==q.cost&&q.step>=0&&q.step<=128,"invalid physical ledger");}
void save_image(Log&l,const std::string&n,const Bytes&x){put(l.dir/n,x);l.row("image",",\"file\":",js(n),",\"size\":",x.size(),",\"pin\":",pin(x));}
void baseline(Log&l,const fs::path&in){
 for(auto k:cases){const auto i=k.first,st=k.second;auto n=original(i,st);const auto x=get(in/n);save_image(l,"original-"+n,x);auto z=unpack(x,i,st,-1);auto b=PaidBody::restore(z.body,U(i),wid(i));conserve(b.body());bool success=false;std::string diagnostic;
  ck(b.save()==z.body,"old body no exact restore");
  try{auto m=Guided::restore(z.guide,b);success=m.save(b)==z.guide;ck(success,"old complete re-encode drift");}catch(const std::exception&e){diagnostic=e.what();}
  l.row("old_restore",tag(i),",\"stage\":",st,",\"accepted\":",bit(success),",\"diagnostic\":",js(diagnostic),",\"state\":",state(b.body()),",\"view\":",view(b.body()),",\"physical_pin\":",pin(b.body().physical_bytes_for_recorder()),",\"body_pin\":",pin(b.save()),",\"guide_pin\":",pin(z.guide),",\"joint_pin\":",pin(x));
  ck(success==(st==2),"old baseline unexpected classification");
 }
}
void inspect(Log&l,int i,int st,const Bytes&x,const char*which){
 auto z=unpack(x,i,st,-1);auto v=Life::restore(x,i,st,-1);auto&b=v.body().body();conserve(b);ck(v.private_bytes()<=65536&&v.added_state_bytes()<=512,"candidate state cap");l.ownmax=std::max(l.ownmax,v.private_bytes());
 ck(v.save()==x&&v.body().save()==z.body&&v.paused()==(st==1),"candidate drift or partial promotion");
 size_t hc=0,sc=0,nodes=0,places=0;Bytes hand,skill,name;
 if(st==1){auto*m=v.partial();ck(m&&!m->usable()&&!v.completed()&&!v.body().named_work_ready(),"partial gained authorization");hc=m->hand_count();sc=m->skill_count();nodes=m->nodes();places=m->place_count();hand=m->hand_bytes();skill=m->skill_bytes();name=m->place_bytes();ck(!nodes&&!places,"partial false skill or names");}
 else{auto*m=v.completed();ck(m&&!v.partial()&&m->guided()&&m->place_count()==2&&m->save(v.body())==z.guide,"old completed compatibility failure");hc=m->hand_count();nodes=m->nodes();places=m->place_count();hand=m->hand_bytes();skill=m->skill_bytes();name=m->place_bytes();}
 l.row(which,tag(i),",\"stage\":",st,",\"paused\":",bit(v.paused()),",\"private_bytes\":",v.private_bytes(),",\"added_bytes\":",v.added_state_bytes(),",\"status\":",js(v.status()),",\"state\":",state(b),",\"view\":",view(b),",\"guard\":",b.guard_for_recorder(),",\"physical_pin\":",pin(b.physical_bytes_for_recorder()),",\"body_pin\":",pin(v.body().save()),",\"guide_pin\":",pin(z.guide),",\"joint_pin\":",pin(v.save()),",\"hand_pin\":",pin(hand),",\"skill_pin\":",pin(skill),",\"place_pin\":",pin(name),",\"hand_count\":",hc,",\"skill_count\":",sc,",\"nodes\":",nodes,",\"place_count\":",places,",\"no_work_grant\":",bit(st==1&&!v.body().named_work_ready()&&!v.completed()));
 if(l.phase==1){save_image(l,"candidate-"+original(i,st),v.save());save_image(l,"history-"+std::to_string(i)+"-hand.bin",hand);save_image(l,"history-"+std::to_string(i)+"-skill.bin",skill);save_image(l,"history-"+std::to_string(i)+"-places.bin",name);}
 else save_image(l,"reopened-"+original(i,st),v.save());
}
unsigned u32(const Bytes&x,size_t p){ck(p+4<=x.size(),"nested wire bounds");unsigned n=0;for(int k=0;k<4;++k)n|=unsigned(x[p+k])<<(8*k);return n;}
void reseal(Bytes&x){ck(x.size()>=8,"short checked section");auto h=pin(Bytes(x.begin(),x.end()-8));for(int j=0;j<8;++j)x[x.size()-8+j]=std::uint8_t(h>>(8*j));}
void reseal_sub(Bytes&x,size_t a,size_t n){ck(n>=8&&a+n<=x.size(),"checked section bounds");Bytes p(x.begin()+a,x.begin()+a+n);reseal(p);std::copy(p.begin(),p.end(),x.begin()+a);}
void challenge(Log&l){
 // O6 actually held item2 at failed initial transport: forged completion,
 // inner locked/sealed flags, proper enclosing checksums, but no real Drop.
 {const int i=6;auto raw=get(l.dir/("original-"+original(i,1)));auto z=unpack(raw,i,1,-1);auto originalg=z.guide;auto b=PaidBody::restore(z.body,U(i),wid(i));
  ck(z.guide.size()>70&&z.guide[47]==0&&z.guide[48]==6&&z.guide[53]==0&&b.body().view().holding!=0,"wrong completion challenge");
  z.guide[45]=std::uint8_t(b.body().step());z.guide[46]=std::uint8_t(b.body().cost());z.guide[47]=1;z.guide[48]=2;
  const size_t hand=72,hn=u32(z.guide,68),sloc=hand+hn,sn=u32(z.guide,sloc);const size_t sk=sloc+4;
  ck(z.guide[hand+21]==0&&z.guide[sk+21]==0,"original unsealed to forge");z.guide[hand+21]=1;z.guide[sk+21]=1;
  reseal_sub(z.guide,hand,hn);reseal_sub(z.guide,sk,sn);reseal(z.guide);auto bad=pack(i,1,-1,z);save_image(l,"tamper-false-completion.bin",bad);
  bool denied=false;std::string err;try{(void)Life::restore(bad,i,1,-1);}catch(const std::exception&e){denied=true;err=e.what();}
  l.row("tamper",tag(i),",\"kind\":\"FALSE_COMPLETED_PARTIAL\",\"rehashed\":true,\"original_pin\":",pin(raw),",\"forged_pin\":",pin(bad),",\"body_same\":true,\"rejected\":",bit(denied),",\"diagnostic\":",js(err),",\"truth_held\":",b.body().view().holding);ck(denied,"forged completed partial admitted");
 }
 // O14 actual held token1. Corrupt stored native actor hand field alone;
 // world inventory and actor-local public hash remain from genuine state.
 {const int i=14;auto raw=get(l.dir/("original-"+original(i,1)));auto z=unpack(raw,i,1,-1);auto b=PaidBody::restore(z.body,U(i),wid(i));
  const size_t body_at=25,bn=u32(z.body,21);const size_t wlen=u32(z.body,body_at+26);
  const size_t actor=body_at+30+wlen+4;const size_t hand=actor+53;
  ck(hand<body_at+bn-8&&b.body().view().holding!=0&&z.body[hand]==b.body().view().holding,"wrong own-held challenge");
  z.body[hand]=0;reseal_sub(z.body,body_at,bn);reseal(z.body);auto bad=pack(i,1,-1,z);save_image(l,"tamper-inconsistent-held.bin",bad);
  bool denied=false;std::string err;try{(void)Life::restore(bad,i,1,-1);}catch(const std::exception&e){denied=true;err=e.what();}
  l.row("tamper",tag(i),",\"kind\":\"WORLD_HELD_CONTRADICTION\",\"rehashed\":true,\"original_pin\":",pin(raw),",\"forged_pin\":",pin(bad),",\"guide_same\":true,\"held_offset\":",hand,",\"truth_held\":",b.body().view().holding,",\"rejected\":",bit(denied),",\"diagnostic\":",js(err));ck(denied,"inconsistent world/hand accepted");
 }
}
std::string fname(int k,const std::string&suffix){return "fixture-"+std::to_string(k)+"-"+suffix+".bin";}
struct EvidencePair{E e;WE we;};
Result actual(Log&l,int k,Body&b,A a,const char*phase){
 conserve(b);auto old=b.save(),phys=b.physical_bytes_for_recorder();auto x=b.audit();auto pre=state(b),view0=view(b);const auto c=b.commit(a);
 ++l.tries;auto r=b.apply(c);auto y=b.audit();conserve(b);
 if(r.accepted){++l.actions;l.cost+=r.cost;ck(r.code==Code::Paid&&r.cost>=1&&r.cost<=6&&!r.q&&y.r==x.r-r.cost&&y.s==x.s&&y.d==x.d+r.cost&&y.step==x.step+1,"fixture native receipt invalid");}
 else{ck(!r.cost&&!r.q&&phys==b.physical_bytes_for_recorder()&&pre==state(b)&&view0==view(b)&&r.code!=Code::Paid,"denied fixture physically changed");
   int g=r.code==Code::Resource?1:old[24];auto now=b.save();ck(now[24]==g&&now.size()==old.size(),"denial guard");
   if(g==old[24])ck(now==old,"blocked retry changed durable state");
   else ck(std::equal(old.begin(),old.begin()+24,now.begin())&&std::equal(old.begin()+26,old.end()-8,now.begin()+26)&&now[25]==int(a),"non-guard bytes changed");}
 l.row("fixture_receipt",",\"fixture\":",k,",\"label\":",js(phase),",\"owner\":",b.owner(),",\"world\":",b.world(),",\"action\":",int(a),",\"bind\":",c.observation,",\"accepted\":",bit(r.accepted),",\"code\":",js(code(r.code)),",\"fee\":",r.cost,",\"q\":",r.q,",\"moved\":",bit(r.moved),",\"pick\":",r.picked_id,",\"drop\":",r.dropped_id,",\"before\":",pre,",\"after\":",state(b),",\"view_before\":",view0,",\"view_after\":",view(b),",\"guard_before\":",int(old[24]),",\"guard_after\":",b.guard_for_recorder(),",\"pin_before\":",pin(old),",\"pin_after\":",pin(b.save()),",\"physical_before\":",pin(phys),",\"physical_after\":",pin(b.physical_bytes_for_recorder()));
 return r;
}
void fixture(Log&l,int k){
 auto b=gnle18::AuthorityControls18::fixture(k);EvidencePair ev{E::birth(b),WE::birth(b)};gnle15::Learner hand(b.owner(),b.world());gnle16::Skill skill(b.owner(),b.world());
 l.ownmax=std::max(l.ownmax,Body::ActorBudget+sizeof(E)+sizeof(WE)+sizeof(hand)+sizeof(skill));
 ck(!b.step()&&!b.cost()&&b.reserve()==128&&b.view().cells[17].object==1,"fixture not initial legal front");save_image(l,fname(k,"birth"),b.save());
 auto go=[&](A a){auto pre=gnle15::capture(b.view(),b.scene().body);auto r=actual(l,k,b,a,"PREFIX");ck(r.accepted,"lawful engineering prefix denied");ev.e.observe(b,a,r);ev.we.observe(b,a,r);
  auto post=gnle15::capture(b.view(),b.scene().body);skill.observe(b.step(),pre,int(a),post,r.cost);
  if(a==A::Pick){ck(r.picked_id==1&&b.view().holding==1,"engineering held prefix missing");hand.observe(pre,int(a),post,r.cost,{gnle15::GoalKind::InHand,1});}
 };
 auto round=[&](){for(auto a:{A::Forward,A::Right,A::Right,A::Forward,A::Right,A::Right})go(a);};
 const A denied=k==1?A::Pick:A::Drop;
 if(k==1){go(A::Right);for(int j=0;j<7;++j)round();for(int j=0;j<15;++j)go(A::Right);}
 else{go(A::Pick);go(A::Right);for(int j=0;j<10;++j)round();for(int j=0;j<6;++j)go(A::Right);}
 const auto f=b.view().cells[17];auto pre=b.audit();ck(pre.r==0&&pre.s==64&&pre.d==128&&pre.step==(k==1?58:68)&&!b.done()&&f.wall==0&&!f.station&&b.guard_for_recorder()==0,"engineering precondition");
 if(k==1)ck(!pre.holding&&pre.dir==0&&f.object==1,"not legal actual Pick front");
 else ck(pre.holding==1&&pre.dir==3&&!f.object,"not legal actual Drop front");
 const auto before=b.save(),e0=ev.e.save(b),w0=ev.we.save(b),h0=hand.save(),s0=skill.save();
 save_image(l,fname(k,"pre"),before);save_image(l,fname(k,"pre-evidence"),e0);save_image(l,fname(k,"pre-stations"),w0);save_image(l,fname(k,"pre-hand"),h0);save_image(l,fname(k,"pre-skill"),s0);
 l.row("fixture_qualified",",\"fixture\":",k,",\"state\":",state(b),",\"view\":",view(b),",\"legal_front\":true,\"no_synthetic_reserve\":true,\"learning_locked\":false,\"skill_sealed\":false,\"nodes\":",skill.nodes());
 auto r=actual(l,k,b,denied,"HAND_DENIAL");ck(!r.accepted&&r.code==Code::Resource&&b.guard_for_recorder()==1,"first hand denial not RESOURCE");
 ev.e.observe(b,denied,r);ev.we.observe(b,denied,r); // refused receipts are not learner observations.
 const auto after=b.save();ck(e0==ev.e.save(b)&&w0==ev.we.save(b)&&h0==hand.save()&&s0==skill.save()&&!hand.frozen()&&!skill.frozen()&&!skill.nodes(),"refusal created learning/cognition");
 save_image(l,fname(k,"guarded"),after);save_image(l,fname(k,"guarded-evidence"),ev.e.save(b));save_image(l,fname(k,"guarded-stations"),ev.we.save(b));save_image(l,fname(k,"guarded-hand"),hand.save());save_image(l,fname(k,"guarded-skill"),skill.save());
 l.row("hand_denial",",\"fixture\":",k,",\"first_RESOURCE\":true,\"no_learning\":true,\"no_grant\":true,\"no_native_motion\":true,\"guard_pin\":",pin(after),",\"hand_pin\":",pin(h0),",\"skill_pin\":",pin(s0));
}
void fixture_reopen(Log&l,int k){
 auto image=get(l.dir/fname(k,"guarded"));auto b=Body::restore(image,910100U+unsigned(k),920100U+unsigned(k));conserve(b);auto e0=get(l.dir/fname(k,"guarded-evidence")),w0=get(l.dir/fname(k,"guarded-stations")),h0=get(l.dir/fname(k,"guarded-hand")),s0=get(l.dir/fname(k,"guarded-skill"));
 auto e=E::restore(e0,b);auto w=WE::restore(w0,b);ck(b.save()==image&&b.guard_for_recorder()==1&&e.save(b)==e0&&w.save(b)==w0,"fresh denial guard restore drift");
 l.row("fixture_reopened",",\"fixture\":",k,",\"state\":",state(b),",\"view\":",view(b),",\"guard\":",b.guard_for_recorder(),",\"pin\":",pin(b.save()),",\"hand_pin\":",pin(h0),",\"skill_pin\":",pin(s0));
 const A a=k==1?A::Pick:A::Drop;auto r=actual(l,k,b,a,"AFTER_REOPEN_BLOCKED");ck(!r.accepted&&r.code==Code::Blocked&&b.save()==image,"reopened guard admitted repeated work");
 e.observe(b,a,r);w.observe(b,a,r);ck(e.save(b)==e0&&w.save(b)==w0,"blocked learned evidence mutation");
 save_image(l,fname(k,"reopened"),b.save());save_image(l,fname(k,"reopened-evidence"),e.save(b));save_image(l,fname(k,"reopened-stations"),w.save(b));save_image(l,fname(k,"reopened-hand"),h0);save_image(l,fname(k,"reopened-skill"),s0);
 l.row("blocked_repeat",",\"fixture\":",k,",\"blocked\":true,\"unchanged\":true,\"no_learn\":true,\"no_grant\":true");
}
void phase1(Log&l){l.prev(0);for(auto k:cases){auto x=get(l.dir/("original-"+original(k.first,k.second)));inspect(l,k.first,k.second,x,"candidate");}challenge(l);fixture(l,1);fixture(l,2);}
void phase2(Log&l){l.prev(0);l.prev(1);for(auto k:cases){const auto n=original(k.first,k.second);auto x=get(l.dir/("candidate-"+n));ck(x==get(l.dir/("original-"+n)),"candidate original changed");inspect(l,k.first,k.second,x,"fresh");}fixture_reopen(l,1);fixture_reopen(l,2);}
}
int main(int argc,char**argv){using namespace li_eval;try{
 ck(argc>=3,"baseline INPUT RAW | p1 RAW | p2 RAW");std::string p=argv[1];ck((p=="baseline"&&argc==4)||((p=="p1"||p=="p2")&&argc==3),"invalid dispatch");
 int ph=p=="baseline"?0:p[1]-'0';Log l(argv[argc-1],ph);if(ph==0)baseline(l,argv[2]);else if(ph==1)phase1(l);else phase2(l);l.close();return 0;
 }catch(const std::exception&e){std::cerr<<"LIFE-INTEGRITY STOP: "<<e.what()<<"\n";return 1;}}
