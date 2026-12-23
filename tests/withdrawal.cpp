#include "withdrawal.hpp"
#include <iostream>
#include <string>

using namespace genesis::research;
namespace {
unsigned field(unsigned max=255) {
    const int b=std::cin.get();
    if(b<0 || static_cast<unsigned>(b)>max) throw std::invalid_argument("field");
    return b;
}
AttributeMemory<true> train() {
    AttributeMemory<true> fit;
    for(int i=0;i<96;++i) {
        auto w=field(127); auto y=field(1); fit.observe(w,y!=0);
    }
    return fit;
}
template<WithdrawalArm A>
void episode() {
    WithdrawalLedger<A> mind(train());
    for(unsigned i=0;i<12;++i) {
        unsigned w=field(127);
        std::cout.put(1+mind.predict(i%4,w)).flush();
        mind.receive(w,field(1));
    }
    auto score=[&]{
        for(unsigned j=0;j<32;++j) std::cout.put(1+mind.predict(j%4,field(127)));
        std::cout.flush();
    };
    auto notice=[&]{std::cout.put(mind.withdraw(field())).flush();};
    score();                 // B0 committed; a notice has not entered the pipe
    notice(); score();       // B1
    notice(); notice();      // duplicate and foreign; no old values returned
    for(int i=0;i<3;++i) notice();
    score();                 // B4
    for(int i=0;i<8;++i) notice();
    score();                 // B12
}
template<WithdrawalArm A> void loop() {
    static_assert(sizeof(WithdrawalLedger<A>)==33);
    while(std::cin.peek()!=std::char_traits<char>::eof()) episode<A>();
}
} // namespace
int main(int argc,char** argv) {
    if(argc!=2) return 1;
    std::ios::sync_with_stdio(false); std::cin.tie(nullptr);
    const std::string a=argv[1];
    try {
        if(a=="--sizes") std::cout<<sizeof(AttributeMemory<true>)<<' '
            <<sizeof(WithdrawalLedger<WithdrawalArm::exact>)<<'\n';
        else if(a=="exact") loop<WithdrawalArm::exact>();
        else if(a=="reset") loop<WithdrawalArm::reset>();
        else if(a=="global") loop<WithdrawalArm::global>();
        else if(a=="frozen") loop<WithdrawalArm::frozen>();
        else if(a=="latest") loop<WithdrawalArm::latest>();
        else return 1;
        return std::cin.bad()?1:0;
    } catch(const std::exception&) {return 1;}
}
