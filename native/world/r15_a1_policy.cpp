// Transparent finite-hypothesis actor. No SQLite, case file, group, identity, clock, IO other than one frame.
#include "r15_a1_native_wire.hpp"
#include <cstdio>
#include <cstdint>
namespace {
using namespace a1wire;
using W=std::int64_t;
struct Interval {
    W lo,hi;bool openlo=false,openhi=false;
    bool nonempty()const{return lo<hi||(lo==hi&&!openlo&&!openhi);}
    void lower(W n,bool open){if(n>lo){lo=n;openlo=open;}else if(n==lo)openlo=openlo||open;}
    void upper(W n,bool open){if(n<hi){hi=n;openhi=open;}else if(n==hi)openhi=openhi||open;}
    // Is a single continuous latent d compatible with every measured channel?
    bool constrain(int coeff,W offset,W measured,W radius,bool open){
        W lowerV=measured-radius-offset,upperV=measured+radius-offset;
        if(coeff==0)return open?(lowerV<0&&0<upperV):(lowerV<=0&&0<=upperV);
        if(coeff==1){lower(lowerV,open);upper(upperV,open);}
        else {lower(-upperV,open);upper(-lowerV,open);}
        return nonempty();
    }
};
bool fits(const In& w,bool peerLinked){
    const W shift=W(w[10])*62500; // closed diagnostic's first half-beat, not the terminal goal
    const W y=peerLinked?0:-shift, ballast=peerLinked?-shift:0;
    const std::array<W,3> primaryOffsets{{y,0,ballast}};
    for(int moving=0;moving<=1;++moving)for(W picked:primaryOffsets){
        Interval d{W(w[11])-1,W(w[11])+1};
        if(w[12]!=erased&&!d.constrain(1-moving,picked,w[12],1,false))continue;
        if(w[13]!=erased&&!d.constrain(1-moving,y,W(w[13])*15625,15625,true))continue;
        if(w[14]!=erased&&!d.constrain(-moving,0,w[14],1,false))continue;
        if(d.nonempty())return true;
    }return false;
}
bool choose(const In& w,Out& y){
    if(w[0]!=1||w[3]!=1||w[4]!=2||w[5]!=4||w[15]!=0||
       (w[6]!=100&&w[6]!=250&&w[6]!=450)||(w[7]!=0&&w[7]!=500&&w[7]!=1000)||
       !sgn(w[8])||!sgn(w[9])||w[10]<-1||w[10]>1)return false;
    if(w[1]==1&&w[2]==1){
        if(w[10]||w[11]!=pending||w[12]!=pending||w[13]!=pending||w[14]!=pending)return false;
        y={{1,(400*w[7]>1000*w[6])?w[8]*1000:0,3,0}};return true;
    }
    if(w[11]<=erased)return false;
    if(w[1]==2&&w[2]==3){if(w[12]!=pending||w[13]!=pending||w[14]!=pending)return false;y={{2,0,3,0}};return true;}
    if(w[1]!=3||w[2]!=4||w[12]==pending||w[13]==pending||w[14]==pending)return false;
    I mask=(fits(w,true)?1:0)|(fits(w,false)?2:0);
    y={{3,(mask==1?1000:mask==2?2000:0)*w[9],mask,0}};return true;
}
}
int main(){std::array<unsigned char,64> raw{};if(std::fread(raw.data(),1,raw.size(),stdin)!=raw.size()||std::fgetc(stdin)!=EOF||std::ferror(stdin))return 2;
    a1wire::Out y{};if(!choose(a1wire::unpack<16>(raw.data()),y))return 3;auto b=a1wire::pack(y);
    return std::fwrite(b.data(),1,b.size(),stdout)==b.size()&&std::fflush(stdout)==0?0:4;}
