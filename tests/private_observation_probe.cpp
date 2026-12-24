// Typed actual input probe, no World dependency, file APIs, DB, paths, audit, policy or learning.
#include <iostream>
#include <array>
int main(int argc,char**){
    if(argc!=1)return 2;
    std::cout.put('R').flush();if(!std::cout)return 3;
    char op=0;while(std::cin.get(op)){
        if(op=='I'){const char reply[3]={'J',0,1};std::cout.write(reply,3).flush();if(!std::cout)return 3;}
        else if(op=='D'){
            std::array<unsigned char,10> frame{};frame[0]='D';if(!std::cin.read(reinterpret_cast<char*>(frame.data()+1),9))return 4;
            auto u16=[&](int i){return int(frame[i])*256+frame[i+1];};
            if(frame[1]!=1||u16(6)!=u16(4)+1||u16(8)<u16(6))return 4;
            std::cout.write(reinterpret_cast<const char*>(frame.data()),frame.size()).flush();if(!std::cout)return 3;
        }else return 2;
    }
    return std::cin.eof()?0:4;
}
