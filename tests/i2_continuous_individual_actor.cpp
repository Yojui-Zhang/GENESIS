#include "continuous_individual.hpp"
#include "commitment_individual.hpp"
#include <iostream>
using namespace individual;
bool recv(U*v,size_t n){return bool(std::cin.read(reinterpret_cast<char*>(v),n));}
bool send(const U*v,size_t n){std::cout.write(reinterpret_cast<const char*>(v),n).flush();return bool(std::cout);}
int runV02(){
    U op=0;commitment::BState live{};
    if(!recv(&op,1)||op!='B'||!recv(live.data(),live.size())||!commitment::valid(live))return 2;
    U ack=1;if(!send(&ack,1))return 2;
    while(recv(&op,1)){
        auto next=live;std::array<U,14>x{};Proposal p{};
        if(op=='R'){if(!recv(x.data(),5)||x[0]!=1||!commitment::sense(next,i16(x.data()+1),i16(x.data()+3)))return 3;}
        else if(op=='T'){if(!recv(x.data(),14)||!commitment::teach(next,x.data(),commitment::get(next,commitment::REST)))return 3;}
        else if(op=='P'){if(!recv(x.data(),2)||!commitment::propose(next,i16(x.data()),p))return 3;
            x[0]=p.kind;put16(x.data()+1,p.j);put16(x.data()+3,p.dwell);if(!send(x.data(),5))return 4;}
        else return 2;
        if(!send(next.data(),next.size())||!recv(&ack,1)||ack>1)return 4;
        if(ack)live=next;
    }
    return 0;
}
int main(int n,char**a){
    if(n==2&&std::string(a[1])=="v02")return runV02();
    if(n==2&&std::string(a[1])=="teacher2"){
        std::array<U,18>x{};if(!recv(x.data(),x.size()))return 2;
        auto id=[&](int k){return unsigned(x[k])*256+x[k+1];};
        if(!id(0)||!id(8)||id(0)==id(8))return 2;
        for(int k:{0,8})if(!commitment::legalGoal({i16(x.data()+k+2),i16(x.data()+k+4),i16(x.data()+k+6)}))return 2;
        int q=i16(x.data()+16);return (q==400||q==800)&&send(x.data(),x.size())?0:2;
    }
    if(n==2&&std::string(a[1])=="teacher"){
        std::array<U,2>x{};return recv(x.data(),2)&&i16(x.data())>=0&&i16(x.data())<=2000&&send(x.data(),2)?0:2;
    }
    if(n!=1)return 2;
    U op=0;BState live{};
    if(!recv(&op,1)||op!='B'||!recv(live.data(),40)||!valid(live))return 2;
    U ack=1;if(!send(&ack,1))return 2;
    while(recv(&op,1)){
        BState next=live;std::array<U,5>x{};Proposal p{};
        if(op=='R'){if(!recv(x.data(),5)||x[0]!=1||!sense(next,i16(x.data()+1),i16(x.data()+3)))return 3;}
        else if(op=='T'){if(!recv(x.data(),2)||!teach(next,i16(x.data())))return 3;}
        else if(op=='P'){if(!recv(x.data(),2)||!propose(next,i16(x.data()),p))return 3;
            x[0]=p.kind;put16(x.data()+1,p.j);put16(x.data()+3,p.dwell);if(!send(x.data(),5))return 4;}
        else return 2;
        if(!send(next.data(),40)||!recv(&ack,1)||ack>1)return 4;
        if(ack)live=next;
    }
    return 0;
}
