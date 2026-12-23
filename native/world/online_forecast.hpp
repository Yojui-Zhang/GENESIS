#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
namespace forecast {
using U=unsigned char;constexpr int W=214, F=4;
using Cap=std::array<U,W>;
inline int i16(const U*p){int b=p[0]*256+p[1];return b>=32768?b-65536:b;}
inline void set16(U*p,int b){p[0]=(unsigned(b)>>8)&255;p[1]=unsigned(b)&255;}
inline int i32(const U*p){uint32_t b=0;for(int i=0;i<4;++i)b=(b<<8)|p[i];int32_t z;memcpy(&z,&b,4);return z;}
inline double real(const U*p){uint64_t b=0;for(int i=0;i<8;++i)b=(b<<8)|p[i];double x;memcpy(&x,&b,8);return x;}
inline void set(U*p,double x){uint64_t b;memcpy(&b,&x,8);for(int i=0;i<8;++i)p[i]=U(b>>(56-8*i));}
inline Cap init(const std::array<double,4>&w,int kind){Cap c{};for(int j=0;j<F;++j)set(c.data()+8*j,w[j]);
    if(kind==1||kind==2){int dim=kind==1?4:2;for(int j=0;j<dim;++j)set(c.data()+32+8*(4*j+j),4);}
    set16(c.data()+200,-1);return c;}
// kind 0=NLMS, 1=4-feature RLS, 2=known structural 2-feature RLS, 3=last, 4=untrained drift.
inline bool next(Cap&c,int kind,bool learn,int motor,const U*wire){
    int at=i32(wire),mm=i32(wire+8),n=at/2,dim=kind==2?2:4;
    if(at<0||at>30||at%2||n!=c[209]||kind<0||kind>4||i32(wire+4)!=at+1||i32(wire+12)||mm< -1||mm>3000||
        (n==15?motor!=0:std::abs(motor)>320))return false;
    int last=i16(c.data()+200),u1=i16(c.data()+202),u2=i16(c.data()+204),delta=mm>=0&&last>=0?mm-last:0;
    std::array<double,F>w{},x{},q{};double P[4][4]{};
    for(int j=0;j<F;++j){w[j]=real(c.data()+8*j);x[j]=real(c.data()+160+8*j);
        for(int l=0;l<F;++l)P[j][l]=real(c.data()+32+8*(4*j+l));}
    if(mm>=0&&(c[208]&1)){++c[212];
        if(learn&&(c[208]&2)&&kind<=2){
            double err=(mm-real(c.data()+192))/160.,den=kind==0?.05:1.;auto old=w;
            if(kind==0){for(int j=0;j<dim;++j){q[j]=.55*x[j];den+=x[j]*x[j];}}
            else{
                for(int j=0;j<dim;++j){for(int k=0;k<dim;++k)q[j]+=P[j][k]*x[k];den+=q[j]*x[j];}
                if(!(den>0))return false;
                for(int j=0;j<dim;++j)for(int k=0;k<dim;++k)P[j][k]-=q[j]*q[k]/den;
            }
            for(int j=0;j<dim;++j)w[j]+=err*q[j]/den;
            ++c[210];if(old!=w)++c[211];
        }}
    bool valid=mm>=0&&n<15,complete=valid&&last>=0;
    x={delta/160.,u2/160.,u1/160.,motor/160.};
    if(kind==2)x={(3.*u1+motor)/1280.,(u2+3.*u1)/1280.,0,0};
    double pred=valid?mm:0.;
    if(valid){
        if(kind==4)pred+=delta;
        else if(kind<=2){if(kind==2)pred+=delta;for(int j=0;j<dim;++j)pred+=160.*w[j]*x[j];}
    }
    for(int j=0;j<F;++j){if(!std::isfinite(w[j]))return false;set(c.data()+8*j,w[j]);set(c.data()+160+8*j,x[j]);
        for(int k=0;k<F;++k){if(!std::isfinite(P[j][k]))return false;set(c.data()+32+8*(4*j+k),P[j][k]);}}
    if(!std::isfinite(pred))return false;
    set(c.data()+192,pred);set16(c.data()+200,mm);set16(c.data()+202,motor);set16(c.data()+204,u1);
    set16(c.data()+206,delta);c[208]=U(valid+2*complete);++c[209];return true;
}
} // forecast
