// Independent B41c spatial partition. No production or candidate headers are used.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
using V=std::array<double,3>;using F=std::array<int,3>;using U=uint64_t;
using Clock=std::chrono::steady_clock;
static double dn(double x){return std::nextafter(x,-INFINITY);}static double up(double x){return std::nextafter(x,INFINITY);}
V sub(const V&a,const V&b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
V cross(const V&a,const V&b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
double dot(const V&a,const V&b){return (a[0]*b[0]+a[1]*b[1])+a[2]*b[2];}
struct Box{V lo{INFINITY,INFINITY,INFINITY},hi{-INFINITY,-INFINITY,-INFINITY};void put(const V&v){for(int k=0;k<3;++k){lo[k]=std::min(lo[k],v[k]);hi[k]=std::max(hi[k],v[k]);}}void merge(const Box& b){put(b.lo);put(b.hi);}};
struct Node{int l=-1,r=-1,i=0,j=0;std::array<Box,2> b;};
struct Mesh{
 std::vector<V> v[2];std::vector<F> f;std::vector<V> centers;std::vector<std::array<Box,2>> fb;
 std::vector<int> ix;std::vector<Node> n;V org;double unit,mg[2],gap,tol;
 Mesh(const std::string& filename,bool legacy){
  std::ifstream is(filename);if(!is)throw std::runtime_error("no private input");std::string ln;Box full;
  while(std::getline(is,ln)){std::istringstream s(ln);char c;if(!(s>>c))continue;
   if(c=='v'){V p{};if(!(s>>p[0]>>p[1]>>p[2]))throw std::runtime_error("bad coordinate");for(double x:p)if(!std::isfinite(x)||std::abs(x)>1e6)throw std::runtime_error("source input domain");v[0].push_back(p);full.put(p);}
   else if(c=='f'){F ids{};if(!(s>>ids[0]>>ids[1]>>ids[2]))throw std::runtime_error("bad face");for(auto& x:ids){--x;if(x<0||size_t(x)>=v[0].size())throw std::runtime_error("bad original index");}f.push_back(ids);}
   else throw std::runtime_error("unexpected source record");}
  if(f.empty()||v[0].empty())throw std::runtime_error("empty mesh");
  org=full.lo;V h=sub(full.hi,full.lo);unit=std::sqrt(dot(h,h));if(!(unit>1e-8))throw std::runtime_error("bad scale");gap=1e-5/unit;tol=(unit*2e-10)/unit;
  double ss=0;for(double a:h){double z=up(a);ss=up(ss+up(z*z));}mg[0]=up(up(1e-5)+up(up(std::sqrt(ss))*up(2e-10)));mg[1]=up(gap+tol);
  double inv=1./unit;for(const auto& p:v[0]){auto q=sub(p,org);for(double& z:q)z*=inv;v[1].push_back(q);}
  for(auto ids:f){std::array<Box,2> b;for(int k=0;k<2;++k)for(int id:ids)b[k].put(v[k][id]);fb.push_back(b);V ctr;
   for(int k=0;k<3;++k)ctr[k]=legacy?((v[1][ids[0]][k]+v[1][ids[1]][k])+v[1][ids[2]][k])*(1./3):(b[0].lo[k]+b[0].hi[k])*.5;
   centers.push_back(ctr);}
  ix.resize(f.size());std::iota(ix.begin(),ix.end(),0);build(0,int(f.size()),legacy);
 }
 int build(int a,int b,bool legacy){
  int id=int(n.size());n.emplace_back();n[id].i=a;n[id].j=b;
  for(int i=a;i<b;++i)for(int d=0;d<2;++d)n[id].b[d].merge(fb[ix[i]][d]);
  if(b-a>(legacy?6:8)){
   Box c;for(int i=a;i<b;++i)c.put(centers[ix[i]]);auto span=sub(c.hi,c.lo);int k=int(std::max_element(span.begin(),span.end())-span.begin()),m=a+(b-a)/2;
   auto cmp=[&](int i,int j){double x=centers[i][k],y=centers[j][k];
    if(legacy){auto a0=f[i],b0=f[j];x=(v[1][a0[0]][k]+v[1][a0[1]][k])+v[1][a0[2]][k];y=(v[1][b0[0]][k]+v[1][b0[1]][k])+v[1][b0[2]][k];}
    return x!=y?x<y:i<j;};
   std::nth_element(ix.begin()+a,ix.begin()+m,ix.begin()+b,cmp);int l=build(a,m,legacy),r=build(m,b,legacy);n[id].l=l;n[id].r=r;
  }else if(!legacy)std::sort(ix.begin()+a,ix.begin()+b);
  return id;
 }
 bool adjacent(int i,int j)const{for(int a:f[i])for(int b:f[j])if(a==b)return true;return false;}
 auto edges(int i,int d)const{std::array<V,3> e;for(int k=0;k<3;++k)e[k]=sub(v[d][f[i][(k+1)%3]],v[d][f[i][k]]);return e;}
};
bool apartlegacy(const Box&a,const Box&b,double m){for(int k=0;k<3;++k)if(a.lo[k]>b.hi[k]+m||a.hi[k]<b.lo[k]-m)return true;return false;}
bool boxlower(const Box&a,const Box&b,double m){
 double r=0;for(int k=0;k<3;++k){double z=std::max({0.,dn(a.lo[k]-b.hi[k]),dn(b.lo[k]-a.hi[k])});r=std::max(0.,dn(r+std::max(0.,dn(z*z))));}
 return r>up(m*m);
}
bool bothboxes(const std::array<Box,2>&a,const std::array<Box,2>&b,const Mesh&m){return boxlower(a[0],b[0],m.mg[0])&&boxlower(a[1],b[1],m.mg[1]);}
struct Pair{int i,j;};
void split(const Mesh&m,int i,int j,std::vector<Pair>&st){
 auto a=m.n[i],b=m.n[j];
 if(i==j&&a.l>=0){st.push_back({a.r,a.r});st.push_back({a.l,a.r});st.push_back({a.l,a.l});}
 else if(a.l>=0&&(b.l<0||a.j-a.i>=b.j-b.i)){st.push_back({a.r,j});st.push_back({a.l,j});}
 else if(b.l>=0){st.push_back({i,b.r});st.push_back({i,b.l});}
}
void splitlegacy(const Mesh&m,int i,int j,std::vector<Pair>&st){
 auto a=m.n[i];if(i==j&&a.l>=0){st.push_back({a.l,a.r});st.push_back({a.r,a.r});st.push_back({a.l,a.l});}else split(m,i,j,st);
}
bool gap_legacy(const Mesh&m,int i,int j,V n,double margin){
 auto n2=dot(n,n);if(n2<1e-44)return false;double amin=INFINITY,amax=-INFINITY,bmin=INFINITY,bmax=-INFINITY;
 for(auto v:m.f[i]){auto q=dot(m.v[1][v],n);amin=std::min(amin,q);amax=std::max(amax,q);}
 for(auto v:m.f[j]){auto q=dot(m.v[1][v],n);bmin=std::min(bmin,q);bmax=std::max(bmax,q);}
 return std::max(amin-bmax,bmin-amax)>margin*std::sqrt(n2);
}
bool unresolved_legacy(const Mesh&m,int i,int j,double margin){
 auto A=m.fb[i][1],B=m.fb[j][1];
 for(int k=0;k<3;++k)if(A.lo[k]>B.hi[k]+margin||B.lo[k]>A.hi[k]+margin)return false;
 auto e=m.edges(i,1),g=m.edges(j,1);auto n=cross(e[0],e[1]),p=cross(g[0],g[1]);
 if(gap_legacy(m,i,j,n,margin)||gap_legacy(m,i,j,p,margin))return false;
 for(int k=0;k<3;++k){if(gap_legacy(m,i,j,cross(n,e[k]),margin)||gap_legacy(m,i,j,cross(p,g[k]),margin))return false;
  for(auto h:g)if(gap_legacy(m,i,j,cross(e[k],h),margin))return false;}
 return true;
}
void first(const Mesh&m){
 U ticks=0,first_count=0;int wi=-1,wj=-1;
 for(int phase=0;phase<2;++phase){double mg=phase?m.gap+m.tol:m.gap;std::vector<Pair> stack{{0,0}};
  while(!stack.empty()){auto [i,j]=stack.back();stack.pop_back();const auto&a=m.n[i];const auto&b=m.n[j];if(apartlegacy(a.b[1],b.b[1],mg))continue;
   if(a.l>=0||b.l>=0){splitlegacy(m,i,j,stack);continue;}
   for(int l=a.i;l<a.j;++l)for(int r=i==j?l+1:b.i;r<b.j;++r){int u=m.ix[l],v=m.ix[r];if(ticks==5000000)goto end;++ticks;
    if(phase&&!m.adjacent(u,v)&&unresolved_legacy(m,u,v,mg)){wi=u;wj=v;goto end;}}
  }if(!phase)first_count=ticks;
 }
 end:std::cout<<"{\"i\":"<<wi<<",\"j\":"<<wj<<",\"first_pass_charged\":"<<first_count<<",\"visit\":"<<ticks<<"}\n";
}
// Conservative interval dot of a finite proposed axis with all nine source differences.
// The geometric conclusion does not require the proposed axis to be mathematically optimal.
bool direction(const Mesh&m,int i,int j,int d,const V&ax){
 double n2=0;for(double x:ax){if(!std::isfinite(x))return false;n2=up(n2+up(x*x));}if(!(n2>0))return false;
 const double floor=up(m.mg[d]*up(std::sqrt(n2)));bool plus=true,minus=true;
 for(int u:m.f[i])for(int v:m.f[j]){double lo=0,hi=0;
  for(int k=0;k<3;++k){double x=m.v[d][u][k]-m.v[d][v][k],l=dn(x),h=up(x);if(ax[k]<0)std::swap(l,h);
   lo=dn(lo+dn(l*ax[k]));hi=up(hi+up(h*ax[k]));}
  plus=plus&&lo>floor;minus=minus&&hi< -floor;if(!plus&&!minus)return false;
 }return plus||minus;
}
bool axes(const Mesh&m,int i,int j,int d,V&out,U&tries,U lim){
 auto a=m.edges(i,d),b=m.edges(j,d);auto n=cross(a[0],a[1]),p=cross(b[0],b[1]);
 std::array<V,17> v;int sz=0;v[sz++]=n;v[sz++]=p;
 for(auto u:a)v[sz++]=cross(n,u);
 for(auto u:b)v[sz++]=cross(p,u);
 for(auto u:a)for(auto w:b)v[sz++]=cross(u,w);
 for(auto x:v){if(tries>=lim)return false;++tries;if(direction(m,i,j,d,x)){out=x;return true;}}
 return false;
}
void u32(std::ofstream&f,uint32_t x){for(int k=0;k<4;++k)f.put(char((x>>(k*8))&255));}
void f64(std::ofstream&f,double x){uint64_t v;std::memcpy(&v,&x,8);for(int k=0;k<8;++k)f.put(char(v>>(k*8)));}
void global(const Mesh&m,const std::string&dir,double seconds,U maxnodes,U maxleaf,U maxnear,U maxfeatures){
 std::ofstream blocks(dir+"/blocks.bin",std::ios::binary),pairs(dir+"/pairs.bin",std::ios::binary),directions(dir+"/directions.bin",std::ios::binary);
 if(!blocks||!pairs||!directions)throw std::runtime_error("opening new independent proof files");
 auto start=Clock::now();U node=0,leaf=0,near=0,features=0,blocks_done=0;std::vector<Pair> stack{{0,0}};std::string why;
 auto block=[&](int i,int j,int tag,U num){u32(blocks,i);u32(blocks,j);u32(blocks,tag);u32(blocks,uint32_t(num));++blocks_done;};
 auto put=[&](int i,int j,int c){u32(pairs,i);u32(pairs,j);u32(pairs,c);};
 auto expired=[&](){return std::chrono::duration<double>(Clock::now()-start).count()>=seconds;};
 while(!stack.empty()){
  auto [i,j]=stack.back();stack.pop_back();const auto&a=m.n[i];const auto&b=m.n[j];
  if(node>=maxnodes||expired()){why=node>=maxnodes?"node quota":"independent spatial time";stack.push_back({i,j});break;}++node;
  if(i!=j&&bothboxes(a.b,b.b,m)){block(i,j,1,0);continue;}
  if(a.l>=0||b.l>=0){split(m,i,j,stack);continue;}
  U used=0;bool stop=false;
  for(int l=a.i;l<a.j&&!stop;++l)for(int r=i==j?l+1:b.i;r<b.j;++r){
   if(leaf>=maxleaf||near>=maxnear||features>=maxfeatures||expired()){why=expired()?"independent spatial time":"leaf/near/feature quota";stop=true;break;}
   int u=m.ix[l],v=m.ix[r];++leaf;++used;
   if(m.adjacent(u,v)){put(u,v,1);continue;}
   if(bothboxes(m.fb[u],m.fb[v],m)){put(u,v,2);continue;}
   ++near;V nw{},nn{};
   if(axes(m,u,v,0,nw,features,maxfeatures)&&axes(m,u,v,1,nn,features,maxfeatures)){
    put(u,v,3);u32(directions,u);u32(directions,v);for(double x:nw)f64(directions,x);for(double x:nn)f64(directions,x);
   }else put(u,v,4);
  }
  block(i,j,stop?3:2,used);if(stop)break;
 }
 while(!stack.empty()){auto p=stack.back();stack.pop_back();block(p.i,p.j,0,0);}
 blocks.flush();pairs.flush();directions.flush();if(!blocks||!pairs||!directions)throw std::runtime_error("incomplete independent evidence");
 std::cout<<"{\"node_tests\":"<<node<<",\"leaf_charges\":"<<leaf<<",\"potential_expensive\":"<<near<<",\"support_trials\":"<<features<<",\"terminal_entries\":"<<blocks_done<<",\"stop\":\""<<why<<"\"}\n";
}
int main(int argc,char**argv){try{
 if(argc<3)return 2;
 bool legacy=std::string(argv[1])=="first";if(!legacy&&std::string(argv[1])!="global")return 2;
 Mesh mesh(argv[2],legacy);if(legacy){first(mesh);return 0;}if(argc!=9)return 2;
 global(mesh,argv[3],std::stod(argv[4]),std::stoull(argv[5]),std::stoull(argv[6]),std::stoull(argv[7]),std::stoull(argv[8]));return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}}
