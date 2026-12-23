#include "wake_clock.hpp"
#include <iostream>
#include <string>

using namespace genesis::research;
namespace {
unsigned get() {
    int b=std::cin.get();
    if(b<0) throw std::invalid_argument("short frame");
    return b;
}
template<WakeArm A> void loop() {
    static_assert(sizeof(WakeClock<A>)<=16);
    while(std::cin.peek()!=std::char_traits<char>::eof()) {
        unsigned a=get(),b=get(); WakeClock<A> clock(a,b);
        for(int t=0;t<96;++t) {
            if(get()!=0) throw std::invalid_argument("tick");
            unsigned low=255;
            if constexpr(WakeClock<A>::monitor) low=get();
            bool wake=clock.choose(low);
            std::cout.put(wake).flush();
            if(wake) std::cout.put(clock.perceive(get())).flush();
        }
    }
}
} // namespace
int main(int argc,char**argv) {
    if(argc!=2) return 1;
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::string a=argv[1];
    try {
        if(a=="--size") std::cout<<sizeof(WakeClock<WakeArm::hybrid>)<<'\n';
        else if(a=="timer8") loop<WakeArm::timer8>();
        else if(a=="timer6") loop<WakeArm::timer6>();
        else if(a=="event") loop<WakeArm::event>();
        else if(a=="alarm") loop<WakeArm::alarm>();
        else if(a=="hybrid") loop<WakeArm::hybrid>();
        else if(a=="always") loop<WakeArm::always>();
        else if(a=="never") loop<WakeArm::never>();
        else return 1;
        return std::cin.bad()?1:0;
    } catch(const std::exception&) {return 1;}
}
