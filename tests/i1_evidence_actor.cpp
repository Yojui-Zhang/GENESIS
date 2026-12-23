#include "evidence_eligibility.hpp"
#include <iostream>
using namespace evidence_eligibility;
int main(){
    std::array<U,39> input{}; // fixed maximum; not a variable-size private replay tape
    if(!std::cin.read(reinterpret_cast<char*>(input.data()),1))return 2;
    int n=input[0]==0?39:input[0]==1?27:0;
    if(!n||!std::cin.read(reinterpret_cast<char*>(input.data()+1),n-1)||std::cin.peek()!=EOF)return 2;
    G up{},g{};Support exact{};std::array<U,17> decision{};
    if(input[0]==0)std::copy_n(input.begin()+1,34,g.begin());
    else if(!build(input.data(),up,g,exact))return 3;
    if(!effect(g,i16(input.data()+n-4),i16(input.data()+n-2),decision,input[0]==1?&exact:nullptr))return 3;
    if(input[0]==1)std::cout.write(reinterpret_cast<const char*>(up.data()),up.size());
    std::cout.write(reinterpret_cast<const char*>(g.data()),g.size());
    std::cout.write(reinterpret_cast<const char*>(decision.data()),decision.size());
    return std::cout?0:4;
}
