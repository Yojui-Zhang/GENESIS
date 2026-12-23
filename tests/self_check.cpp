#include <algorithm>
#include "self_check.hpp"
#include <iostream>
#include <string>
using namespace genesis::research;
namespace {
unsigned get(){
    int b=std::cin.get();if(b<0)throw std::invalid_argument("short input");return b;
}
void report(const RMass& h){
    for(auto v:h){std::cout.put(v&255);std::cout.put(v>>8);}
    for(auto v:SelfCheck::choices(h))std::cout.put(v);
}
void episode(RArm arm){
    std::array<unsigned,4> raw{};for(auto&v:raw)v=get();
    SelfCheck mind(raw);
    for(int i=0;i<12;++i){std::cout.put(mind.predict_paid()).flush();mind.receive(get());}
    for(int i=0;i<4;++i)std::cout.put(mind.withdraw(get())).flush();
    std::array<unsigned,4> v{};for(auto&x:v)x=get();mind.values(v);
    auto h=mind.posterior();auto s=mind.seal(arm);report(h);std::cout.put(s).flush();
    // A fixed slot: echo/no-query control bytes never gain evidence status.
    unsigned answer=get();report(mind.finish(answer,arm));std::cout.flush();
}
} // namespace
int main(int argc,char** argv){
    if(argc!=2)return 1;
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::string a=argv[1];RArm arm;
    if(a=="--size"){std::cout<<sizeof(SelfCheck)<<'\n';return 0;}
    if(a=="reflect")arm=RArm::reflect;else if(a=="direct")arm=RArm::direct;
    else if(a=="stakes")arm=RArm::stakes;else if(a=="fixed")arm=RArm::fixed;
    else if(a=="doubt")arm=RArm::doubt;else if(a=="missing")arm=RArm::missing;
    else if(a=="repeat")arm=RArm::repeat;else if(a=="none")arm=RArm::none;
    else if(a=="optional")arm=RArm::optional;else return 1;
    try {while(std::cin.peek()!=std::char_traits<char>::eof())episode(arm);return std::cin.bad()?1:0;}
    catch(const std::exception&){return 1;}
}
