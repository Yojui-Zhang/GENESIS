// Offline generator only. No interaction or ground plane in this gravity segment.
#include "history.hpp"
#include <iomanip>
#include <iostream>
#include <string>

int main(int argc, char** argv){
    const bool branches=argc==2 && std::string(argv[1])=="--branches";
    const bool mechanisms=argc==2 && std::string(argv[1])=="--mechanisms";
    const bool wl2=argc==2 && std::string(argv[1])=="--wl2";
    if(argc!=1 && !branches && !mechanisms && !wl2)return 2;
    int count;
    if(!(std::cin >> count) || count<1 || count>10000)return 2;
    std::cout<<std::setprecision(17);
    for(int i=0;i<count;i++){
        sandbox::State s;
        if(!(std::cin >> s.z >> s.v >> s.g) ||
           !(1<=s.z && s.z<=4 && std::abs(s.v)<=2 && -30<=s.g && s.g<=-3))return 2;
        if(mechanisms || wl2){
            // Baseline, two signed impulses, two persistent changes, early changes and optional late controls.
            for(int k=0;k<(wl2?9:7);++k){
                int start=k>=7?20:(k>=5?10:15);
                auto branch=s.at(start);
                double sign=k%2?-1.:1.;
                if(k==1 || k==2)branch.v+=sign*.5;
                if(k>=3)branch.g+=sign*4;
                if(wl2){
                    for(int t=0;t<=30;++t)
                        std::cout<<(t<start?s:branch).at(t).z<<(t==30?'\n':' ');
                    continue;
                }
                for(int t=0;t<=30;t+=5)
                    std::cout<<(t<start?s:branch).at(t).z<<' ';
                std::cout<<branch.at(60).z<<'\n';
            }
            continue;
        }
        for(int t=0;t<=30;t+=5)std::cout<<s.at(t).z<<' ';
        std::cout<<s.at(60).z;
        if(branches){
            for(double delta:{-4.,4.}){
                auto branch=s.at(30);
                branch.g+=delta;
                std::cout<<' '<<branch.at(60).z;
            }
        }
        std::cout<<'\n';
    }
    return 0;
}
