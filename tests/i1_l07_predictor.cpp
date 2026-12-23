// Native, no file access: L07 fixed prequential ABI, IEEE754 little-endian host.
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <algorithm>
#include <stdexcept>
#include <type_traits>
#include <cstring>
#include <limits>
using Byte=uint8_t;
constexpr unsigned N=30600;
constexpr double ALPHA=.01,LAMBDA=.995;
using U32=uint32_t; using U64=uint64_t;
template<size_t K> using Vec=std::array<double,K>;
template<size_t K> using Mat=std::array<Vec<K>,K>;
void require(bool yes){if(!yes)throw std::runtime_error("L07 ABI/numeric/sequence invariant");}
template<class T> void put(const T& x){require(std::fwrite(&x,sizeof x,1,stdout)==1);}
template<class T> T get(){T x{};require(std::fread(&x,sizeof x,1,stdin)==1);return x;}
void flush(){require(std::fflush(stdout)==0);}
double clip(double x){require(std::isfinite(x));return std::min(1.,std::max(0.,x));}
template<size_t K> double dot(const Vec<K>& a,const Vec<K>& b){
 double v=0;for(size_t i=0;i<K;i++)v+=a[i]*b[i];return v;
}
template<size_t K> Vec<K> solve(const Mat<K>& a,const Vec<K>& b){
 Mat<K> l{};Vec<K> v{},w{};
 for(size_t i=0;i<K;i++)for(size_t j=0;j<=i;j++){
   double s=a[i][j];for(size_t t=0;t<j;t++)s-=l[i][t]*l[j][t];
   if(i==j){require(s>0&&std::isfinite(s));l[i][j]=std::sqrt(s);}else l[i][j]=s/l[j][j];
 }
 for(size_t i=0;i<K;i++){double s=b[i];for(size_t j=0;j<i;j++)s-=l[i][j]*v[j];v[i]=s/l[i][i];}
 for(size_t i=K;i-->0;){double s=v[i];for(size_t j=i+1;j<K;j++)s-=l[j][i]*w[j];w[i]=s/l[i][i];require(std::isfinite(w[i]));}
 return w;
}
template<size_t K> Mat<K> diag(double v){Mat<K>a{};for(size_t i=0;i<K;i++)a[i][i]=v;return a;}
template<size_t K> struct Gram{
 Mat<K> G=diag<K>(ALPHA);Vec<K> b{};
 void add(const Vec<K>& x,double y){
   for(size_t i=0;i<K;i++){b[i]+=x[i]*y;for(size_t j=0;j<K;j++)G[i][j]+=x[i]*x[j];}
 }
};
template<size_t K> struct RLS{
 Mat<K>P=diag<K>(100.);Vec<K>w{};
 bool update(const Vec<K>&x,double y){
   auto oldw=w;Vec<K> z{};for(size_t i=0;i<K;i++)z[i]=dot(P[i],x);
   double den=1+dot(x,z),d=y-dot(w,x);require(den>0&&std::isfinite(den)&&std::isfinite(d));
   for(size_t i=0;i<K;i++){w[i]+=z[i]*d/den;require(std::isfinite(w[i]));
     for(size_t j=0;j<=i;j++){double p=P[i][j]-z[i]*z[j]/den;require(std::isfinite(p));P[i][j]=P[j][i]=p;}}
   return w!=oldw;
 }
 void dump()const{put(w);put(P);}
};
template<size_t K> struct EW{
 Gram<K> a;Vec<K>w{};
 bool update(const Vec<K>&x,double y){
   auto oldw=w;
   for(size_t i=0;i<K;i++){double b=LAMBDA*a.b[i]+x[i]*y;a.b[i]=b;
     for(size_t j=0;j<=i;j++){double v=LAMBDA*a.G[i][j]+(i==j?(1-LAMBDA)*ALPHA:0.)+x[i]*x[j];a.G[i][j]=a.G[j][i]=v;}}
   w=solve(a.G,a.b);return w!=oldw;
 }
 void dump()const{put(w);put(a.G);put(a.b);}
};
// Proxy -1 is exactly fixed 0.5, never retroactively overwritten.
struct Slot{double u=0;U32 age=32;int16_t q=-1,proxy=-1;};
struct Hist{
 std::array<Slot,3> h{};U32 k=0,age=32,gap=0;int16_t last=-1,prior=-1;
 void push(int16_t q,double u){
   require(k<N&&q>=-1&&q<=255&&std::isfinite(u)&&u>=0&&u<=100);
   if(last>=0)++age;
   if(q>=0){prior=last;gap=prior>=0?age:0;last=q;age=0;}
   h[2]=h[1];h[1]=h[0];h[0]=Slot{u,last<0?32u:age,q,last};++k;
 }
 bool anchor()const{return last>=0;}
 double anchorval()const{return anchor()?last/255.:.5;}
 double value(size_t i)const{return h[i].proxy>=0?h[i].proxy/255.:.5;}
 double slope()const{return prior>=0&&gap?((last-prior)/255.)/gap:0.;}
 bool warm()const{return k>=3;}
 bool origin()const{return warm()&&k<=N-2&&anchor();}
 bool ar_ok()const{return warm()&&h[0].q>=0&&h[1].q>=0&&h[2].q>=0;}
 Vec<16> f()const{
   return {1,value(0),value(1),value(2),h[0].u/100,h[1].u/100,h[2].u/100,
    double(h[0].q<0),double(h[1].q<0),double(h[2].q<0),std::min(age,32u)/32.,
    std::sqrt(value(0)),double(h[0].u==100),double(h[0].u==0),value(0)-value(1),slope()};
 }
 Vec<4> ar()const{return {1,value(1),value(2),h[2].u/100};}
 double recurse(const Vec<4>& w)const{
   double y1=clip(dot(w,Vec<4>{1,value(0),value(1),h[1].u/100}));
   return clip(dot(w,Vec<4>{1,y1,value(0),h[0].u/100}));
 }
 void dump()const{
   for(auto s:h){put(s.q);put(s.proxy);put(s.u);put(s.age);}
   put(k);put(age);put(gap);put(last);put(prior);
 }
};
struct Pending{Vec<18> g{};double anchor=0,base=0;bool valid=false;
 Vec<16> f()const{Vec<16>x{};std::copy_n(g.begin(),16,x.begin());return x;}
 void dump()const{put(g);put(anchor);put(base);put(Byte(valid));}
};
struct Parent{Vec<16>d{};Vec<4>a{};};
static_assert(sizeof(Parent)==160,"snapshot ABI");
struct Train{
 Hist hist{};std::array<Pending,2> pending{};Gram<16>d;Gram<4>a;
 U64 totald=0,totala=0,lastd=0,lasta=0;bool running=false;
 void start(){require(!running);hist={};pending={};lastd=totald;lasta=totala;running=true;put(Byte(1));flush();}
 void row(int16_t q,double u){
   require(running);auto k=hist.k;hist.push(q,u);auto &old=pending[k%2];Byte flags=0;
   if(old.valid&&q>=0){d.add(old.f(),q/255.-old.anchor);++totald;flags|=1;}
   if(hist.ar_ok()){a.add(hist.ar(),q/255.);++totala;flags|=2;}
   old={};if(hist.origin()){auto f=hist.f();std::copy(f.begin(),f.end(),old.g.begin());old.anchor=hist.anchorval();old.valid=true;}
   put(flags);flush();
 }
 void end(){require(running&&hist.k==N);running=false;put(totald-lastd);put(totala-lasta);flush();}
 void snapshot(){require(!running&&totald>0&&totala>0);
   Parent p{solve(d.G,d.b),solve(a.G,a.b)};put(p);put(d.G);put(d.b);put(a.G);put(a.b);put(totald);put(totala);flush();
 }
};
struct Test{
 Hist hist{};std::array<Pending,2> pending{};Parent fb{},fa{};
 double mf=0,ms=0;Vec<18>nl{};RLS<16>r16;RLS<18>r18;EW<18>e18;RLS<4>ar;EW<4>ae;
 std::array<U32,7> opportunity{},change{};bool boot=false;
 void load(){require(!boot);fb=get<Parent>();fa=get<Parent>();for(auto p:{fb,fa}){
   for(double w:p.d)require(std::isfinite(w));
   for(double w:p.a)require(std::isfinite(w));}
   boot=true;put(Byte(1));flush();
 }
 void row(int16_t q,double u){
   require(boot);auto k=hist.k;hist.push(q,u);auto &old=pending[k%2];
   uint16_t flags=uint16_t(hist.anchor())|uint16_t(q<0)*2|uint16_t(!hist.anchor())*4|uint16_t(hist.warm())*8,changed=0;
   auto record=[&](unsigned i,bool diff){flags|=uint16_t(1u<<(6+i));++opportunity[i];if(diff){changed|=uint16_t(1u<<i);++change[i];}};
   if(old.valid&&q>=0){
     flags|=16;double y=q/255.,e=y-old.base,oldmf=mf,oldms=ms;
     mf=(15./16)*mf+e/16.;ms=(127./128)*ms+e/128.;record(0,mf!=oldmf||ms!=oldms);
     auto f=old.f();double d=y-old.anchor-dot(fa.d,f);
     auto before=nl;double delta=.125*(d-dot(nl,old.g))/(1e-6+dot(old.g,old.g));
     for(size_t i=0;i<nl.size();i++){double x=nl[i]+delta*old.g[i];require(std::isfinite(x));nl[i]=std::max(-1.,std::min(1.,x));}
     record(1,nl!=before);record(2,r16.update(f,d));record(3,r18.update(old.g,d));record(4,e18.update(old.g,d));
   }
   if(hist.ar_ok()){flags|=32;auto f=hist.ar();double d=q/255.-dot(fa.a,f);record(5,ar.update(f,d));record(6,ae.update(f,d));}
   Vec<14> pred{};pred.fill(.5);old={};
   if(hist.anchor()&&hist.warm()){
     const auto f=hist.f();Vec<18>g{};std::copy(f.begin(),f.end(),g.begin());g[16]=mf;g[17]=ms;
     double a=hist.anchorval(),base=a+dot(fa.d,f),b=clip(base);
     Vec<4>aw=fa.a,ew=fa.a;for(size_t i=0;i<4;i++){aw[i]+=ar.w[i];ew[i]+=ae.w[i];}
     pred={a,clip(a+hist.slope()*(hist.age+2)),clip(a+dot(fb.d,f)),b,
       clip(base+dot(r16.w,f)),clip(base+dot(r18.w,g)),clip(base+dot(e18.w,g)),
       clip(b+mf),clip(b+ms),hist.recurse(fb.a),hist.recurse(fa.a),hist.recurse(aw),hist.recurse(ew),clip(base+dot(nl,g))};
     if(hist.origin())old=Pending{g,a,b,true};
   }
   for(double &v:pred)v*=255.;
   put(pred);put(flags);put(changed);flush();
 }
 void end()const{
   require(boot&&hist.k==N&&!pending[0].valid&&!pending[1].valid);
   put(U32(sizeof(Test)));put(U32(sizeof(Train)));put(opportunity);put(change);hist.dump();put(fb);put(fa);put(mf);put(ms);for(auto p:pending)p.dump();put(nl);r16.dump();r18.dump();e18.dump();ar.dump();ae.dump();flush();
 }
};
static_assert(sizeof(Test)<=16384,"persistent finite state");
template<class T> void rows(T&t){auto q=get<int16_t>();auto u=get<double>();t.row(q,u);}
int main(int argc,char**argv){
 try{
   uint16_t endian=1;require(sizeof(double)==8&&std::numeric_limits<double>::is_iec559&&*reinterpret_cast<Byte*>(&endian)==1&&argc==2);
   if(std::strcmp(argv[1],"train")==0){Train t;for(;;){auto op=get<Byte>();switch(op){
     case 'B':t.start();break;case 'Y':rows(t);break;case 'E':t.end();break;case 'S':t.snapshot();break;
     case 'X':require(!t.running);return 0;default:require(false);}
   }}else if(std::strcmp(argv[1],"test")==0){Test t;for(;;){auto op=get<Byte>();switch(op){
     case 'B':t.load();break;case 'Y':rows(t);break;case 'E':t.end();return 0;default:require(false);}
   }}else if(std::strcmp(argv[1],"sizes")==0){std::printf("%zu %zu %zu %zu\n",sizeof(Test),sizeof(Train),sizeof(Hist),sizeof(Pending));return 0;}
   return 1;
 }catch(const std::exception&e){std::fprintf(stderr,"L07: %s\n",e.what());return 1;}
}
