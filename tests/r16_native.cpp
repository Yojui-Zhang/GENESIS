#include "../native/runtime/r16_clearance.hpp"
#include <iostream>
#include <set>
#include <string>
#include <vector>

namespace {
bool valid_id(const std::string& id){
    if(id.empty()||id.size()>32) return false;
    for(char c:id) if(!((c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_')) return false;
    return true;
}
std::vector<std::string> fields(const std::string& line){
    std::vector<std::string> out;
    auto p=line.find_first_not_of(' ');
    while(p!=std::string::npos){
        const auto end=line.find(' ',p);
        out.push_back(line.substr(p,end-p));
        p=end==std::string::npos ? end : line.find_first_not_of(' ',end);
    }
    return out;
}
}
int main(int argc,char**){
    if(argc!=1) return 2;
    std::set<std::string> ids;
    std::vector<std::string> output;
    std::string line;
    auto add=[&](){
        auto f=fields(line);
        if(output.size()>=64 || f.empty() || !valid_id(f[0]) || !ids.insert(f[0]).second) return false;
        const std::string id=f.front();
        f.erase(f.begin());
        output.emplace_back(id+" "+genesis_r16::observation(f));
        line.clear();
        return true;
    };
    char c;
    while(std::cin.get(c)){
        if(c=='\n'){ if(!add()) return 2; }
        else{
            if(line.size()>=1024) return 2; // fail before allocating unbounded input
            line+=c;
        }
    }
    if(!std::cin.eof()||std::cin.bad()||(!line.empty()&&!add())) return 2;
    for(const auto& row:output) std::cout<<row<<'\n';
    return std::cout ? 0 : 3;
}
