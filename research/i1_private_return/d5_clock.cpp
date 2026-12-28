// No clock is told any opening, deadline, source, target, or alarm label.
#include <cstdint>
#include <iostream>
#include <string>
#include <string_view>

struct Clock {
    std::uint16_t tick{}, last{}; // local slot clock, not an external event ID
    std::uint8_t mode{}, used{};
    bool step(bool pulse) {
        const bool trigger = mode==0 ? tick%4==0 : mode==1 ? pulse :
                             (tick==0 || pulse || tick-last>=4);
        const bool wake = used<16 && trigger;
        if (wake) { ++used; last=tick; }
        ++tick;
        return wake;
    }
};
static_assert(sizeof(Clock)<=8);
int main(int argc,char** argv) {
    if (argc!=2) return 2;
    const std::string_view mode=argv[1];
    Clock clock;
    if (mode=="timer") clock.mode=0;
    else if (mode=="event") clock.mode=1;
    else if (mode=="hybrid") clock.mode=2;
    else return 2;
    std::string line;
    while (std::getline(std::cin,line)) {
        if (line!="0" && line!="1") { std::cout<<"X"<<std::endl; continue; }
        if (clock.tick==65535) { std::cout<<"X"<<std::endl; continue; }
        std::cout<<(clock.step(line=="1")?"W":"N")<<std::endl;
    }
    return std::cin.eof()?0:3;
}
