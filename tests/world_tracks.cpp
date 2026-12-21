#include <vector>
// Offline generator only. No interaction or ground plane in this gravity segment.
#include "gravity.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>

int main(int argc, char** argv){
    const bool branches=argc==2 && std::string(argv[1])=="--branches";
    const bool mechanisms=argc==2 && std::string(argv[1])=="--mechanisms";
    const bool timing=argc==2 && std::string(argv[1])=="--timing";
    const bool wl2=argc==2 && std::string(argv[1])=="--wl2";
    const bool onset=argc==2 && std::string(argv[1])=="--onset";
    const bool velocity=argc==2 && std::string(argv[1])=="--velocity";
    const bool witness=argc==2 && std::string(argv[1])=="--witness";
    const bool futures=argc==2 && std::string(argv[1])=="--futures";
    const bool reliability=argc==2 && std::string(argv[1])=="--reliability";
    const bool sensor=reliability || (argc==2 && std::string(argv[1])=="--sensor");
    const bool delays=sensor || (argc==2 && std::string(argv[1])=="--delays");
    if(argc!=1 && !delays && !futures && !witness && !branches && !mechanisms && !timing && !wl2 && !onset && !velocity)return 2;
    int count;
    if(!(std::cin >> count) || count<1 || count>10000)return 2;
    std::cout<<std::setprecision(17);
    for(int i=0;i<count;i++){
        sandbox::GravitySample s;
        if(!(std::cin >> s.z >> s.v >> s.g) ||
           !(1<=s.z && s.z<=4 && std::abs(s.v)<=2 && -30<=s.g && s.g<=-3))return 2;
        if(futures || delays){
            std::vector<int> cases{60,31,40,49,59,-40};
            std::vector<int> clocks{3,8,17,30,40,50,58};
            if(delays){
                cases.clear();
                for(int t=31;t<=60;++t)cases.push_back(t);
                for(int t=31;t<60;++t)cases.push_back(-t);
                clocks={3,8,17,30,39,40,42,48,50,53,58};
            }
            for(double delta:{-4.,4.}){
                auto active=s.at(10);
                active.g+=delta;
                for(int stop:cases){
                    // Negative stop denotes the out-of-library reversal.
                    auto changed=active.at(std::abs(stop));
                    changed.g=stop<0?s.g-delta:s.g;
                    auto sample=[&](int t){
                        return t<10?s.at(t):t<std::abs(stop)?active.at(t):changed.at(t);
                    };
                    for(int t=0;t<=30;t+=5)std::cout<<sample(t).z<<' ';
                    for(int t:clocks)std::cout<<sample(t).v<<' ';
                    if(reliability)std::cout<<sample(57).z<<' ';
                    if(sensor)std::cout<<sample(58).z<<' ';
                    std::cout<<sample(60).z<<'\n';
                }
            }
            continue;
        }
        if(onset || velocity || witness){
            // Start tick, duration (zero for persistent), signed magnitude applied below.
            struct Change { int start, duration; double acceleration, velocity; };
            for(auto c:{Change{15,0,0,0}, Change{15,0,0,.5}, Change{15,0,4,0},
                        Change{10,0,4,0}, Change{20,0,4,0}, Change{12,0,4,0},
                        Change{18,0,4,0}, Change{13,0,4,0}, Change{17,0,4,0},
                        Change{15,0,3,0}, Change{10,10,4,0}, Change{10,19,4,0}, Change{10,21,4,0}}){
                if(!witness && (c.start==13 || c.start==17 || c.duration>10))continue;
                for(double sign:{-1.,1.}){
                    auto branch=s.at(c.start);
                    branch.g+=sign*c.acceleration;
                    branch.v+=sign*c.velocity;
                    for(int t=0;t<=(witness?60:30);t+=((velocity || witness)?1:5)){
                        if(c.duration && t==c.start+c.duration){
                            branch=branch.at(t);
                            branch.g=s.g;
                        }
                        auto sample=(t<c.start?s:branch).at(t);
                        if(witness){
                            if(t==3 || t==8 || t==17 || t==28 || t==30)std::cout<<sample.v<<' ';
                            if(t<=30 && t%5==0)std::cout<<sample.z<<' ';
                            if(t==60)std::cout<<sample.z<<'\n';
                            continue;
                        }
                        if(velocity)std::cout<<sample.v<<' ';
                        std::cout<<sample.z<<(t==30?'\n':' ');
                    }
                    if(!c.acceleration && !c.velocity)break;
                }
            }
            continue;
        }
        if(mechanisms || wl2 || timing){
            // Baseline, two signed impulses, two persistent changes, early changes and optional late controls.
            constexpr int starts[]={15,10,20,12,18,13,17};
            for(int k=0;k<(timing?17:wl2?9:7);++k){
                int start=k<3?15:starts[(k-3)/2];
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
