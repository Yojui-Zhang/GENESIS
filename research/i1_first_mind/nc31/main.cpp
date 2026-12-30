#include "runtime.hpp"
#include <exception>
#include <iostream>
#include <string>
#include <string_view>
#include <vector>

namespace {
std::vector<std::string> split(const std::string& line){
    std::vector<std::string> out;std::size_t pos=0;
    for(;;){const auto end=line.find('\t',pos);out.push_back(line.substr(pos,end==std::string::npos?end:end-pos));if(end==std::string::npos)break;pos=end+1;}
    return out;
}
}
int main(int argc,char** argv){
    const bool test=argc==2&&std::string_view(argv[1])=="--test";
    if(argc!=1&&!test){std::cerr<<"usage: genesis_mind [--test] (stdin TSV; dedicated cwd)\n";return 2;}
    nc31::Runtime runtime;std::string line;line.reserve(8192);unsigned id=0;
    for(;;){
        // Bounded storage even for an overlong rejected input line. Reading
        // a line is never a native activity or a virtual-time advance.
        line.clear();bool oversized=false,got=false;char c=0;
        while(std::cin.get(c)){got=true;if(c=='\n')break;if(line.size()<8192){line.push_back(c);}else{oversized=true;}}
        if(!got)break;
        ++id;std::vector<std::string> fields;
        if(oversized||line.find('\r')!=std::string::npos||line.find('\0')!=std::string::npos){
            runtime.print_result("invalid",{"rejected","invalid bounded TSV line",false},id);continue;
        }
        fields=split(line);const std::string command=fields.empty()?"":fields.front();
        try{
            const auto result=runtime.command(fields,test,id);runtime.print_result(command,result,id);if(result.exit)return 0;
        }catch(const std::exception& e){
            // Unexpected native/protocol failure is not a user-error recovery
            // or a second attempted slot. Preserve partial actual receipts.
            std::cerr<<"NC31_RUNTIME_STOP: "<<e.what()<<'\n';
            return 1;
        }
    }
    if(!std::cin.eof()||runtime.buffered()){std::cerr<<"NC31_RUNTIME_STOP: input ended with incomplete or buffered input\n";return 2;}
    return 0;
}
