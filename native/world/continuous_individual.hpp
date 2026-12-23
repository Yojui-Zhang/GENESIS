#pragma once
// V01: a bounded private controller. The state/wire contains no material, identity or world path.
#include "active_gain.hpp"
#include <array>
#include <algorithm>
#include <cmath>
namespace individual {
using active_gain::U;using active_gain::i16;using active_gain::put16;using active_gain::real;using active_gain::put;
using BState=std::array<U,40>;
inline constexpr int Q0=4,PEAK=6,RETURN=8,FRESH=10,FINAL=12,GOAL=14,PENDING=16,DWELL=18,DEADLINE=20;
inline int get(const BState&s,int k){return i16(s.data()+k);}
inline void set(BState&s,int k,int n){put16(s.data()+k,n);}
inline BState initial(){
    BState s{};s[0]=1;for(int k:{Q0,PEAK,RETURN,FRESH,FINAL,GOAL})set(s,k,-1);
    put(s.data()+24,.25);put(s.data()+32,1.);return s;
}
inline bool valid(const BState&s){
    if(s[0]!=1||s[1]>12||s[2]>1||s[3]||s[22]||s[23])return false;
    for(int k:{Q0,PEAK,RETURN,FRESH,FINAL,GOAL})if(get(s,k)<-1||get(s,k)>2000)return false;
    double lo=real(s.data()+24),hi=real(s.data()+32);if(!std::isfinite(lo)||!std::isfinite(hi)||lo<.25||hi>1||lo>hi)return false;
    if(!s[2]&&(get(s,PEAK)!=-1||lo!=.25||hi!=1.))return false;
    int p=get(s,PENDING),d=get(s,DWELL),t=get(s,DEADLINE);
    return (p==0&&d==0&&t==0)||(std::abs(p)==200&&d>0&&d<=75&&t>0&&t<=300);
}
inline bool sense(BState&s,int mm,int now){
    if(!valid(s)||mm<0||mm>2000||now<1||now>300)return false;
    switch(s[1]){
    case 0:set(s,Q0,mm);s[1]=1;break;
    case 3:{
        int delta=mm-get(s,Q0);double lo=std::max(.25,std::nextafter((delta-1)/250.,-std::numeric_limits<double>::infinity())),hi=std::min(1.,std::nextafter((delta+1)/250.,std::numeric_limits<double>::infinity()));
        if(lo>hi)return false;
        set(s,PEAK,mm);s[2]=1;put(s.data()+24,lo);put(s.data()+32,hi);s[1]=4;break;}
    case 6:set(s,RETURN,mm);s[1]=7;break;
    case 8:set(s,FRESH,mm);s[1]=9;break;
    case 11:set(s,FINAL,mm);s[1]=12;break;
    default:return false;
    }
    return valid(s);
}
inline bool teach(BState&s,int goal){if(!valid(s)||s[1]!=7||get(s,GOAL)!=-1||goal<0||goal>2000)return false;set(s,GOAL,goal);s[1]=8;return true;}
inline bool revoke(BState&s){if(!valid(s)||s[1]!=8||!s[2])return false;set(s,PEAK,-1);s[2]=0;put(s.data()+24,.25);put(s.data()+32,1.);return true;}
struct Proposal{U kind=0;int j=0,dwell=0;};
inline bool propose(BState&s,int now,Proposal&p){
    if(!valid(s)||now<1||now>300)return false;
    p={};int phase=s[1];
    auto start=[&](int j,int dur,int next){p={1,j,dur};set(s,PENDING,j);set(s,DWELL,dur);set(s,DEADLINE,now+dur);s[1]=U(next);};
    auto brake=[&](int next){if(get(s,DEADLINE)!=now||!get(s,PENDING))return false;p={1,-get(s,PENDING),0};set(s,PENDING,0);set(s,DWELL,0);set(s,DEADLINE,0);s[1]=U(next);return true;};
    if(phase==1)start(200,75,2);
    else if(phase==2){if(!brake(3))return false;}
    else if(phase==4)start(-200,75,5);
    else if(phase==5){if(!brake(6))return false;}
    else if(phase==10){if(!brake(11))return false;}
    else if(phase==8||phase==9){
        int mm=get(s,phase==8?RETURN:FRESH),goal=get(s,GOAL);if(mm<0||goal<0)return false;
        int lo=250,hi=1000;if(s[2]){int delta=get(s,PEAK)-get(s,Q0);lo=std::max(lo,4*(delta-1));hi=std::min(hi,4*(delta+1));}
        // Exact rational millimetre support test (denominator 60000). Exposed menu; neither direction nor time is supplied from a density/world tag.
        if(std::abs(mm-goal)+.5>4.)for(int t:{37,75}){
            for(int j:{200,-200}){int a=j*t*lo,b=j*t*hi;const int64_t offset=120000LL*(mm-goal);
                if(offset-60000+2LL*std::min(a,b)>=-480000&&offset+60000+2LL*std::max(a,b)<=480000){start(j,t,10);return valid(s);}}
        }
        p={0,0,0};s[1]=11; // private abstention/already-at-goal, no zero impulse world event
    }else return false;
    return valid(s);
}
}
