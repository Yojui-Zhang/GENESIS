#include "continuous_individual.hpp"
#include <iostream>
using namespace individual;
bool recv(U*v,size_t n){return bool(std::cin.read(reinterpret_cast<char*>(v),n));}
bool send(const U*v,size_t n){std::cout.write(reinterpret_cast<const char*>(v),n).flush();return bool(std::cout);}
int main(int n,char**a){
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
