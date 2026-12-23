#include "active_gain.hpp"
#include <iostream>
#include <string>
using namespace active_gain;
bool receive(U*p,int n){return bool(std::cin.read(reinterpret_cast<char*>(p),n));}
template<class T>bool send(const T&x){std::cout.write(reinterpret_cast<const char*>(x.data()),x.size()).flush();return bool(std::cout);}
int main(int n,char**a){
    if(n!=2){return 2;}std::string mode=a[1];
    if(mode=="predict"){G g{};std::array<U,32>wire{};P p{};if(!receive(g.data(),g.size())||!receive(wire.data(),wire.size())||!prediction(g,wire.data(),wire.data()+16,p))return 3;return send(p)?0:4;}
    if(mode.size()!=1||(mode!="A"&&mode!="P"&&mode!="N")){return 5;}C state=initialize(mode[0]);std::array<U,16> raw{};
    for(int k=0;k<3;++k){int f=0;if(!receive(raw.data(),raw.size())||!advance(state,raw.data(),f))return 6;
        if(k<2){std::array<U,4>command{};put32(command.data(),f);if(!send(command))return 7;}
        else if(!send(freeze(state)))return 8;
        if(!send(state))return 9;
    }return 0;
}
