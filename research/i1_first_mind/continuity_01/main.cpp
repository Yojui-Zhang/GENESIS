#include "runtime.hpp"
#include <exception>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

namespace {
std::vector<std::string> split(const std::string& line){
    std::vector<std::string> out;std::size_t pos=0;
    for(;;){const auto end=line.find('\t',pos);out.push_back(line.substr(pos,end==std::string::npos?end:end-pos));if(end==std::string::npos)break;pos=end+1;}
    return out;
}
}
int main(int argc,char** argv){
    const bool test=argc==2&&std::string(argv[1])=="--test";
    if(argc!=1&&!test){std::cerr<<"usage: continuity_01 [--test] (bounded stdin TSV only)\n";return 2;}
    continuity_01::Runtime runtime(test);std::string line;line.reserve(8192);unsigned id=0;
    for(;;){
        line.clear();bool oversized=false,got=false;char c=0;
        while(std::cin.get(c)){got=true;if(c=='\n')break;if(line.size()<8192)line.push_back(c);else oversized=true;}
        if(!got)break;
        if(id==std::numeric_limits<unsigned>::max()){std::cerr<<"CONTINUITY_01_RUNTIME_STOP: command order exhausted\n";return 2;}
        ++id;
        std::vector<std::string> fields=oversized||line.find('\r')!=std::string::npos||line.find('\0')!=std::string::npos?std::vector<std::string>{"invalid"}:split(line);
        bool legal=!fields.empty();for(const auto& f:fields)if(!nc31::valid_input_phrase(f)){legal=false;break;}
        if(!legal)fields={"invalid"};
        try{const auto r=runtime.command(fields,id);runtime.result(fields.front(),r);if(r.exiting)return 0;}
        catch(const std::exception& e){std::cerr<<"CONTINUITY_01_RUNTIME_STOP: "<<e.what()<<'\n';return 1;}
    }
    if(!std::cin.eof()){std::cerr<<"CONTINUITY_01_RUNTIME_STOP: input stream failed\n";return 2;}
    return 0;
}
