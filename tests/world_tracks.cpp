// Offline generator only. No interaction or ground plane in this gravity segment.
#include "history.hpp"
#include <iomanip>
#include <iostream>

int main(){
    int count;
    if(!(std::cin >> count) || count<1 || count>10000)return 2;
    std::cout<<std::setprecision(17);
    for(int i=0;i<count;i++){
        sandbox::State s;
        if(!(std::cin >> s.z >> s.v >> s.g) ||
           !(1<=s.z && s.z<=4 && std::abs(s.v)<=2 && -30<=s.g && s.g<=-3))return 2;
        for(int t=0;t<=30;t+=5)std::cout<<s.at(t).z<<' ';
        std::cout<<s.at(60).z<<'\n';
    }
    return 0;
}
