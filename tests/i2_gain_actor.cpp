// The process receives exactly one typed packet, no world, path, identity labels or hidden parameters.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <vector>
namespace {
using U=unsigned char;using V=std::array<double,3>;using C=std::array<U,14>;
constexpr int NA=-32768;
int be(const U*s){int n=s[0]*256+s[1];return n>=32768?n-65536:n;}
void set(U*s,int n){s[0]=(unsigned(n)>>8)&255;s[1]=unsigned(n)&255;}
int read32(const U*s){uint32_t a=0;for(int i=0;i<4;++i)a=(a<<8)|s[i];int32_t z;std::memcpy(&z,&a,4);return z;}
bool clean(){auto*d=opendir("/proc/self/fd");if(!d)return false;bool yes=true;
    while(auto*e=readdir(d)){char*end=nullptr;long k=strtol(e->d_name,&end,10);if(end!=e->d_name&&!*end&&k>2&&k!=dirfd(d))yes=false;}
    closedir(d);return yes;}
double dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
struct Plane{V n;double h;};
void bound(std::vector<Plane>&p,V n,double l,double h){p.push_back({n,h});for(auto&x:n)x=-x;p.push_back({n,-l});}
std::vector<V> corners(int r,int d,int e,double f){
    std::vector<V> v;
    for(int s:{-1,1}){
        std::vector<Plane> p;bound(p,{1,0,0},r-.5,r+.5);bound(p,{0,1,0},-60,60);
        bound(p,{0,0,1},s<0?-250:62.5,s<0?-62.5:250);
        if(d!=NA)bound(p,{1,-1,0},r-d-.5,r-d+.5);
        if(e!=NA)bound(p,{1,-2,-f},r-e-.5,r-e+.5);
        for(size_t i=0;i<p.size();++i)for(size_t j=0;j<i;++j)for(size_t l=0;l<j;++l){
            V a=cross(p[j].n,p[l].n),b=cross(p[l].n,p[i].n),c=cross(p[i].n,p[j].n);
            double det=dot(p[i].n,a);if(std::abs(det)<1e-10)continue;V x;
            for(int h=0;h<3;++h)x[h]=(p[i].h*a[h]+p[j].h*b[h]+p[l].h*c[h])/det;
            bool yes=true;for(auto&q:p)if(dot(q.n,x)>q.h+1e-8)yes=false;
            if(yes)v.push_back(x);
        }
    }return v;
}
template<class L> int choose(L loss,double&best){
    int ans=0;best=1e100;
    for(int f=-2000;f<=2000;f+=50){double v=loss(f/1000.);
        if(v<best-1e-8||(std::abs(v-best)<=1e-8&&(std::abs(f)<std::abs(ans)||
          (std::abs(f)==std::abs(ans)&&f<ans)))){best=v;ans=f;}}
    return ans;
}
int run(){
    std::array<U,34> p{};auto n=fread(p.data(),1,p.size(),stdin);if(!clean()||ferror(stdin)||n<15||n==p.size())return 2;
    const char op=p[0];C c;std::copy_n(p.data()+1,c.size(),c.begin());auto arg=p.data()+15;
    if((c[12]!=10&&c[12]!=110)||c[13]>2)return 2;
    int force=0,status=0;
    if(op=='A'||op=='S'){
        if(n!=31)return 3;
        int tick=read32(arg),ready=read32(arg+4),r=read32(arg+8);if(ready!=tick+1||r< -1||r>3000||read32(arg+12)!=0)return 3;
        if(op=='A'&&tick==0&&c[0]==0){if(r<0)return 3;set(c.data()+2,r);c[0]=1;}
        else if(op=='A'&&tick==2&&c[0]==1){set(c.data()+4,r<0?NA:be(c.data()+2)-r);
            c[1]=c[13]==1||(c[13]==0&&c[12]==10);force=200*c[1];c[0]=2;}
        else if(op=='S'&&tick==4&&c[0]==2){int d=be(c.data()+4),e=r<0?NA:be(c.data()+2)-r;
            set(c.data()+6,e);set(c.data()+8,d==NA||e==NA||!c[1]?NA:e-2*d);c[0]=3;}
        else return 3;
    }else if(op=='T'){
        if(n!=17||c[0]!=3||be(arg)<0||be(arg)>3000)return 4;
        set(c.data()+10,be(arg));c[0]=4;
    }else if(op=='F'){
        if(n!=16||c[0]!=4||arg[0]>3)return 5;
        double best=0,f=.2*c[1];int r=be(c.data()+2),d=be(c.data()+4),e=be(c.data()+6),a=be(c.data()+8),g=be(c.data()+10),method=arg[0];
        if(method==2){
            auto v=corners(r,d,e,f);if(v.empty())return 5;
            force=choose([&](double x){double worst=0;for(auto z:v)worst=std::max(worst,std::abs(z[0]-3*z[1]-z[2]*(5*f+x)-g));return worst;},best);
            status=best<=8.+1e-8?2:3;
        }else if(method==3){int vote=r>=1350?1:-1;
            if(d!=NA)vote+=(r-d)>=1350?1:-1;
            if(e!=NA)vote+=(r-e)>=1350?1:-1;
            force=vote>0?2000:vote<0?-2000:0;status=4;}
        else if(a!=NA&&std::abs(a)>2&&d!=NA&&f>0){
            double k=method==0?a/f:(a>0?125.:-125.);
            force=choose([&](double x){return std::abs(r-3*d-k*(5*f+x)-g);},best);status=1;
        }else{force=-1000*c[1];status=0;}
        c[0]=5;
    }else return 2;
    std::array<U,19> out{};uint32_t ff=static_cast<uint32_t>(force);
    for(int j=0;j<4;++j)out[j]=U(ff>>(24-8*j));
    std::copy(c.begin(),c.end(),out.begin()+4);out[18]=U(status);
    return fwrite(out.data(),1,out.size(),stdout)==out.size()&&fflush(stdout)==0?0:6;
}
}
int main(){return run();}
