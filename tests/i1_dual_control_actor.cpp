#include "dual_control.hpp"
#include <iostream>
#include <string>
using namespace dual_control;
bool receive(U*p,int n){return bool(std::cin.read(reinterpret_cast<char*>(p),n));}
template<class T>bool send(const T&x){std::cout.write(reinterpret_cast<const char*>(x.data()),x.size()).flush();return bool(std::cout);}
int main(int n,char**a){
    if(n!=2||std::string(a[1]).size()!=1)return 2;
    G g{};std::array<U,2>goal{};State s{};
    if(!receive(g.data(),g.size())||!receive(goal.data(),goal.size())||!start(s,g,i16(goal.data()),a[1][0]))return 3;
    std::array<U,16> raw{};
    for(int k=0;k<4;++k){int force=0,error=32767;if(!receive(raw.data(),16)||!advance(s,raw.data(),force,error))return 4;
        if(k<3){std::array<U,4>q{};put32(q.data(),force);if(!send(q))return 5;}
        else {std::array<U,2>q{};put16(q.data(),error);if(!send(q))return 6;}
        if(!send(s))return 7;}
    return 0;
}
