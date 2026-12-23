#pragma once
// A bounded goal-conditioned controller over a genuinely inherited continuous signed gain.
#include "active_gain.hpp"
#include <array>
#include <cmath>
#include <cstdint>
namespace dual_control{
using active_gain::U;using active_gain::i16;using active_gain::put16;using active_gain::i32;using active_gain::put32;using active_gain::real;
using G=active_gain::G;using State=std::array<U,64>;
inline bool mode(char m){return m=='A'||m=='F'||m=='M'||m=='N'||m=='O'||m=='S'||m=='E';}
inline int sign(int x){return (x>0)-(x<0);}
inline bool start(State&s,const G&g,int goal,char m){
    if(!active_gain::valid(g)||!mode(m)||goal<0||goal>3000||g[32]==0)return false;
    s.fill(0);std::copy(g.begin(),g.end(),s.begin());put16(s.data()+34,goal);for(int k=0;k<4;++k)put16(s.data()+36+2*k,-1);
    s[51]=U(m);s[52]=g[32]==1?2:g[32]==2?1:0; // status 1 positive, 2 negative, 0 unknown, 3 inconsistent.
    if(m=='S'){if(!s[52])return false;}else{
        if(g[32]!=3||real(g.data())!=-real(g.data()+24)||real(g.data()+8)!=-real(g.data()+16))return false;}
    return true;
}
inline double betaLo(const State&s){return (s[32]&2)?real(s.data()+16):-real(s.data()+8);}
inline double betaHi(const State&s){return (s[32]&2)?real(s.data()+24):-real(s.data());}
inline void infer(State&s,int coeff,int mm){
    int q0=i16(s.data()+36);if(q0<0||mm<0||q0==mm||coeff==0)return;
    int dir=-sign(mm-q0)*sign(coeff);U x=dir>0?1:2;auto&known=s[52];
    if(known==0)known=x;else if(known!=x)known=3;
}
inline int direct(double delta,double lo,double hi){int first=static_cast<int>(std::ceil((delta-3.5)/lo));if(first<0||first*hi>delta+3.5+1e-9)return 10000;return first;}
inline bool advance(State&s,const U*raw,int&proposed,int&terminalError){
    int k=s[50];if(k>3||!active_gain::validWire(raw,2*k))return false;
    int mm=i32(raw+8);put16(s.data()+36+2*k,mm);char m=char(s[51]);int a=i16(s.data()+44),b=i16(s.data()+46),c=i16(s.data()+48);
    int q0=i16(s.data()+36),g=i16(s.data()+34);double delta=q0-g,lo=betaLo(s),hi=betaHi(s),mid=(lo+hi)/2.;
    if(q0<0||lo<=0||!std::isfinite(mid))return false;
    proposed=0;terminalError=32767;
    if(k==0){
        bool reached=std::abs(delta)+.5<=4.;s[53]=U(!reached&&s[52]==0);
        if(m=='E'){if(!reached)return false;proposed=9;s[54]=3;}
        else if(reached){proposed=0;s[54]=0;}
        else if(delta<=0){return false;}
        else if(m=='S'||m=='O'){int q=direct(delta,lo,hi);proposed=(m=='S'&&s[52]==2)?-q:q;s[54]=2;}
        else if(m=='N'){proposed=0;s[54]=0;}
        else{proposed=m=='F'?9:static_cast<int>(std::floor(8./lo))+1;s[54]=1;}
    }else if(k==1){
        infer(s,a,mm);
        if(m=='E')proposed=-2*a;
        else if(std::abs(delta)+.5<=4.||m=='S'||m=='O')proposed=0;
        else if(s[52]==1||s[52]==2){int side=s[52]==1?1:-1;proposed=static_cast<int>(std::lround(2*(side*delta/mid-a)));}
        else{ // A real guess does not assign the hidden sign. Strong minimum effort for the guessed positive support.
            int u=static_cast<int>(std::ceil(2*((delta-3.5)/lo-a)));
            if((a+u/2.)*hi>delta+3.5+1e-9)return false;
            proposed=u;
        }
    }else if(k==2){infer(s,5*a+b,mm);proposed=-(a+b);}
    else{infer(s,9*a+5*b+c,mm);if(mm>=0)terminalError=mm-g;}
    if(k<3){if(std::abs(proposed)>128)return false;put16(s.data()+44+2*k,proposed);}
    ++s[50];return true;
}
}
