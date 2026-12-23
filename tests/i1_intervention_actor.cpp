// Native private actor: fixed-size messages; no file, audit state, or future-result input.
#include "online_forecast.hpp"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
using namespace forecast;
constexpr std::array<int,5> forces{-80,-40,0,40,80};
bool writeout(const U*p,size_t n){return fwrite(p,1,n,stdout)==n&&fflush(stdout)==0;}
bool get(U*p,size_t n){return fread(p,1,n,stdin)==n;}
bool mmwire(const U*p,int k){return i32(p)==2*k&&i32(p+4)==2*k+1&&i32(p+8)>=0&&i32(p+8)<=3000&&i32(p+12)==0;}
int best(const double*y,int g,bool pair){
    int z=0;for(int j=1;j<5;++j){if(pair&&j!=4)continue;
        double d=std::abs(y[j]-g)-std::abs(y[z]-g);
        if(d < -1e-9 || (std::abs(d)<=1e-9 && std::abs(forces[j])<std::abs(forces[z])))z=j;}return forces[z];}
int main(){
    DIR*d=opendir("/proc/self/fd");if(!d)return 1;
    while(auto*e=readdir(d)){char*z=nullptr;long fd=strtol(e->d_name,&z,10);if(z!=e->d_name&&!*z&&fd>2&&fd!=dirfd(d)){closedir(d);return 1;}}
    closedir(d);
    for(;;){int op=fgetc(stdin);if(op==EOF)return ferror(stdin)?1:0;
        if(op=='P'){std::array<U,108>b{};if(!get(b.data(),b.size()))return 2;int k=i32(b.data()+90)/2;
            if(k<0||k>4||!mmwire(b.data()+90,k)||std::abs(i16(b.data()+106))>320)return 3;
            std::copy_n(b.begin()+90,18,b.begin()+18*k);if(!writeout(b.data(),90)||!writeout(b.data()+106,2))return 4;continue;}
        if(op!='D')return 5;
        // method, g, exact source w, 5 private (delayed range packet, own motor), current range packet.
        std::array<U,141>b{};if(!get(b.data(),b.size()))return 6;
        int me=b[0],goal=i16(b.data()+1);const U*hist=b.data()+35,*raw=b.data()+125;
        if(me<0||me>5||goal<0||goal>3000||!mmwire(raw,5))return 7;
        std::array<double,4>w{};for(int j=0;j<4;++j){w[j]=real(b.data()+3+8*j);if(!std::isfinite(w[j]))return 8;}
        int kind=me<3?me:4;Cap c=init(w,kind);double gain=0;bool found=false;
        for(int k=0;k<5;++k){const U*v=hist+18*k;int u=i16(v+16);
            if(!mmwire(v,k)||!next(c,kind,false,u,v))return 9;
            if(!found&&u!=0){found=true;int dr=i32((k==4?raw:v+18)+8)-i32(v+8);gain=double(dr)/u;}}
        std::array<U,44>out{};double y[5]{};
        for(int j=0;j<5;++j){if(me<=3){Cap trial=c;if(!next(trial,kind,false,forces[j],raw))return 10;y[j]=real(trial.data()+192);}
            else{double s=me==5?gain:((gain>0)-(gain<0))/(8.*1.2);y[j]=i32(raw+8)+s*forces[j];}
            if(!std::isfinite(y[j]))return 11;
            set(out.data()+8*j,y[j]);}
        set16(out.data()+40,best(y,goal,true));set16(out.data()+42,best(y,goal,false));
        if(!writeout(out.data(),out.size()))return 12;
    }
}
