#include <iostream>
#include "link_energy.hpp"
int main(int argc,char**argv){
    if(argc!=3) return 2;
    crossings::LinkEnergy energy(argv[1],argv[2]);
    std::array<float,28> x{};
    while(std::cin.read(reinterpret_cast<char*>(x.data()),4*energy.width)){
        double v=-energy(x);
        std::cout.write(reinterpret_cast<char*>(&v),8);
    }
    return std::cin.gcount()!=0;
}
