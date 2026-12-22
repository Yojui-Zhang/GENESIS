// This individual has only stdio, immutable executable and two ternary state fields.
// It neither links physical geometry/DB nor receives owner IDs or a tape at restart.
#include "r15_a2_wire.hpp"
#include <unistd.h>
#include <cerrno>
#include <cstdlib>
#include <algorithm>
using namespace a2w;
static size_t receive(char* b,size_t n){size_t i=0;while(i<n){ssize_t k=read(0,b+i,n-i);if(k<0&&errno==EINTR)continue;ck(k>=0,"stdin");if(!k)break;i+=size_t(k);}return i;}
static void sendraw(const S& s){size_t i=0;while(i<s.size()){ssize_t k=write(1,s.data()+i,s.size()-i);if(k<0&&errno==EINTR)continue;ck(k>0,"stdout");i+=size_t(k);}}
int main(){try{M m{{0,0}};int n=0,prevdose=0;bool done=false;for(;;){S b(66,0);auto sz=receive(&b[0],b.size());if(!sz){ck(done,"early EOF");break;}ck(!done&&sz==66,"bad frame");auto x=ints<16>(b);int op=x[1];auto a=req(op,x[2],x[3]);int command=0,status=0,hm=0,am=0;auto suffix=tail(b);
    if(op==4){ck(n==0&&x[2]==3&&x[3]==4&&valid(suffix),"bad restart");m=suffix;int g=x[13];ck(g>=1&&g<=3,"goal");a[7]=a[8]=4;a[9]=0;a[10]=a[11]=1;a[13]=g;a[14]=g==1?4000:g==2?-4000:6000;
        // Enumerate physical *hypotheses*, never the actual tank configuration.
        for(int h=0;h<4;++h){int u=1+h/2,l=1+h%2;if((m[0]&&u!=m[0])||(m[1]&&l!=m[1]))continue;hm|=1<<h;int k=g==3?u+l-2:g==1?u-1:l-1;am|=1<<k;}
        status=am==0?3:((am&(am-1))?2:1);if(status==1){if(g==3){command=am==1?3072:am==2?4096:6144;}else{command=(g==1?1:-1)*(am==1?4096:8192);}}done=true;
    }else{int order[]={0,1,2,1,2,3};ck(n<6&&op==order[n],"online ordering");if(op==0){ck(x[2]==0&&x[3]==0&&suffix==M{{0,0}},"init");}else{ck(suffix==M{{255,255}},"no restored online state");if(op==3){ck(x[2]==3&&x[3]==4,"seal");done=true;}else{int r=n<=2?1:2;ck(x[2]==r&&x[3]==(op==1?2*r-2:2*r)&&std::abs(x[4])==8192,"probe");a[4]=x[4];if(op==1){command=prevdose=x[4];}else{ck(x[4]==prevdose,"ticket dose");a[6]=x[4]>0?117720:-117720;a[7]=2*r-1;a[8]=2*r;for(int k=9;k<=11;k++){ck(x[k]==0||x[k]==1,"diode");a[k]=x[k];}if(!x[11]){ck(x[9]==0&&x[10]==0,"inconsistent dark");}else{bool up=x[4]>0;ck(up?x[9]==0:x[10]==1,"inconsistent flank");unsigned char v=up?(x[10]?2:1):(x[9]?1:2);int side=up?0:1;ck(m[side]==0||m[side]==v,"contradiction");m[side]=v;}}}}}
    ck(x==a,"unregistered semantic field");sendraw(pack(std::array<int,5>{{op,command,status,hm,am}},m));n++;}
    return 0;}catch(...){return 2;}}
