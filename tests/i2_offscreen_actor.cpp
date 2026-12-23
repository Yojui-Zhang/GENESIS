// Native research actor. No access to the world/audit. Signed SI tracking; only the typed packet is read.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <limits>
#include <utility>
#include <vector>
namespace {
using U=unsigned char;constexpr int N=85;
using Cap=std::array<U,N>;using V=std::pair<double,double>;
int small(const U*p){int i=p[0]*256+p[1];return i>=32768?i-65536:i;}
void put2(U*p,int v){p[0]=(unsigned(v)>>8)&255;p[1]=unsigned(v)&255;}
int large(const U*p){uint32_t a=0;for(int i=0;i<4;++i)a=(a<<8)|p[i];int32_t x;memcpy(&x,&a,4);return x;}
void put4(U*p,int z){uint32_t a=static_cast<uint32_t>(z);for(int i=0;i<4;++i)p[i]=U(a>>(24-i*8));}
double real(const U*p){uint64_t z=0;for(int i=0;i<8;++i)z=(z<<8)|p[i];double d;memcpy(&d,&z,8);return d;}
void setReal(U*p,double d){uint64_t z;memcpy(&z,&d,8);for(int i=0;i<8;++i)p[i]=U(z>>(56-8*i));}
bool clean(){DIR*d=opendir("/proc/self/fd");if(!d)return false;bool ok=true;while(auto*e=readdir(d)){
    char*end=nullptr;long z=strtol(e->d_name,&end,10);if(end!=e->d_name&&!*end&&z>2&&z!=dirfd(d))ok=false;}closedir(d);return ok;}
int nearest(double value){int f=0;double dist=1e100;for(int q=-1000;q<=1000;q+=20){
    double d=std::abs(value-q);if(d<dist-1e-9||(std::abs(d-dist)<=1e-9&&std::make_pair(std::abs(q),q)<std::make_pair(std::abs(f),f))){dist=d;f=q;}}
    return f;}
struct Worst{
    double el=1e99,eh=-1e99,vl=1e99,vh=-1e99;
    void add(double e,double v){el=std::min(el,e);eh=std::max(eh,e);vl=std::min(vl,v);vh=std::max(vh,v);}
    double loss(double pos,double vel)const{return std::max(
        std::max(std::abs(el-pos),std::abs(eh-pos))/8,
        std::max(std::abs(vl+vel),std::abs(vh+vel))/10);}
};
int minimax(const std::vector<V>&states,bool last){
    Worst one,two;for(auto [e,v]:states){one.add(e-v,v);two.add(e-2*v,v);}
    std::array<double,6> best;best.fill(1e99);int ans=0;
    auto less=[](auto const&a,auto const&b){for(int i=0;i<6;++i){if(a[i]<b[i]-1e-8)return true;if(a[i]>b[i]+1e-8)return false;}return false;};
    for(int f=-1000;f<=1000;f+=20){double now=one.loss(.125*f,.5*f);
        for(int h=last?0:-1000;h<=(last?0:1000);h+=20){
            double future=last?now:two.loss(.625*f+.125*h,.5*(f+h));
            std::array<double,6> k{future,now,double(std::abs(f)+std::abs(h)),double(std::abs(f)),double(f),double(h)};
            if(less(k,best)){best=k;ans=f;}
        }
    }return ans;
}
int run(){
    std::array<U,108> in{};size_t n=fread(in.data(),1,in.size(),stdin);if(!n||n==in.size()||!clean())return 2;
    Cap c{};int f=0,status=0;char op=in[0];
    if(op=='T'){
        if(n!=3||small(in.data()+1)<0||small(in.data()+1)>3000)return 3;
        put2(c.data()+1,small(in.data()+1));put2(c.data()+7,-1);c[15]=31;
        for(int i=0;i<4;++i){setReal(c.data()+21+i*16,-240);setReal(c.data()+29+i*16,240);}
    }else if(op=='P'||op=='O'){
        bool open=op=='O';if(n!=size_t(open?1+N+1:1+N+1+16))return 4;
        std::copy_n(in.data()+1,N,c.begin());const U*p=in.data()+2+N;
        int method=open?2:in[1+N],at=open?in[1+N]:large(p),mm=open?-1:large(p+8),goal=small(c.data()+1);
        if((open&&(at<12||at>22))||(!open&&(large(p+4)!=at+1||large(p+12)!=0||method==2))||mm< -1||mm>3000||method>6)return 4;
        if(at==0&&c[0]==0){if(mm<0)return 4;put2(c.data()+3,mm);f=2*(mm-goal);
            if(std::abs(f)>1000)return 4;
            put2(c.data()+5,f);c[0]=1;}
        else if(at==2&&c[0]==1){f=-small(c.data()+5);c[0]=2;}
        else{
            if(at<12||at>22||at%2||c[0]!=2+(at-12)/2)return 4;
            // Mode 2 is free open-loop; 1/4/6 receive paid UNKNOWN; don't receive the actual reading.
            if((method==1||method==2||method==4||method==6)&&mm!=-1)return 4;
            int prior=small(c.data()+7),pf=small(c.data()+9),cx=large(c.data()+11),cv=small(c.data()+16);
            double base=small(c.data()+3)-.5*small(c.data()+5);
            if(method<=1){if(at>12&&prior>=0&&mm>=0){
                double v=prior-mm+.375*pf;f=nearest(2*(mm-goal)-3.5*v);status=1;}}
            else if(method>=3){
                std::vector<V> states;
                auto state=[&](int when,double a){return V{base-(cx+(2*(at-when)-1)*a)/8.-goal,(cv+a)/2.};};
                if(method<=4){
                    constexpr int times[5]={7,7,7,10,10},amp[5]={0,80,-80,240,-240};
                    unsigned keep=c[15];
                    for(int j=0;j<5;++j)if(keep&(1u<<j)){auto w=state(times[j],amp[j]);
                        if(mm>=0&&std::abs(w.first+goal-mm)>.50000001)keep&=~(1u<<j);
                        else states.push_back(w);}
                    c[15]=U(keep);
                }else{
                    for(int j=0;j<4;++j){int when=7+j;double lo=real(c.data()+21+j*16),hi=real(c.data()+29+j*16);
                        double mult=2*(at-when)-1;
                        if(mm>=0&&lo<=hi){double center=8*(base-mm)-cx;
                            lo=std::max(lo,(center-4.-1e-8)/mult);hi=std::min(hi,(center+4.+1e-8)/mult);}
                        setReal(c.data()+21+j*16,lo);setReal(c.data()+29+j*16,hi);
                        if(lo<=hi){states.push_back(state(when,lo));states.push_back(state(when,hi));}}
                }
                if(states.empty())return 5;
                status=2;if(at>12)f=minimax(states,at==22);
            }
            if(at==12)f=0;
            put2(c.data()+7,mm);put2(c.data()+9,f);put4(c.data()+11,cx+4*cv+f);
            put2(c.data()+16,cv+f);++c[0];
        }
    }else return 3;
    std::array<U,4+N+1> out{};put4(out.data(),f);std::copy(c.begin(),c.end(),out.begin()+4);out.back()=U(status);
    return fwrite(out.data(),1,out.size(),stdout)==out.size()&&fflush(stdout)==0?0:6;
}
}
int main(){return run();}
