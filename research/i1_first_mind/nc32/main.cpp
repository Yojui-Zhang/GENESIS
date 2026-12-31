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
#ifdef GENESIS_BRIDGE_02
    const std::string_view requested=argc>=2?std::string_view(argv[1]):std::string_view{};
    const auto profile=requested=="--lifetime-a26"?nc32::LifetimeProfile::A26:requested=="--lifetime-b"?nc32::LifetimeProfile::B24x2:nc32::LifetimeProfile::Legacy24;
    const bool bridge=requested=="--bridge"||profile!=nc32::LifetimeProfile::Legacy24;
    const bool test=(!bridge&&argc==2&&requested=="--test")||(bridge&&argc==3&&std::string_view(argv[2])=="--test");
    if(argc!=1&&!(bridge&&(argc==2||test))&&!(!bridge&&test)){std::cerr<<"usage: first_mind_candidate [--bridge|--lifetime-a26|--lifetime-b] [--test] (stdin TSV; dedicated cwd)\n";return 2;}
    nc32::Runtime runtime(bridge,profile);
#else
    const bool test=argc==2&&std::string_view(argv[1])=="--test";
    if(argc!=1&&!test){std::cerr<<"usage: first_mind_candidate [--test] (stdin TSV; dedicated cwd)\n";return 2;}
    nc32::Runtime runtime;
#endif
    std::string line;line.reserve(8192);unsigned id=0;
    for(;;){
        // Bounded storage even for an overlong rejected input line. Reading
        // a line is never a native activity or a virtual-time advance.
        line.clear();bool oversized=false,got=false;char c=0;
        while(std::cin.get(c)){got=true;if(c=='\n')break;if(line.size()<8192){line.push_back(c);}else{oversized=true;}}
        if(!got)break;
        ++id;std::vector<std::string> fields;
        if(oversized||line.find('\r')!=std::string::npos||line.find('\0')!=std::string::npos){
            runtime.print_result("invalid",{"rejected","invalid bounded TSV line","無效或過長的 TSV 指令。",0,-1,false},id);continue;
        }
        fields=split(line);const std::string command=fields.empty()?"":fields.front();
        try{
            if(!command.empty()&&!nc31::valid_input_phrase(command)){runtime.print_result("invalid",{"rejected","invalid UTF8/bounded command token","無效或過長的指令名稱。",0,-1,false},id);continue;}
            const auto result=runtime.command(fields,test,id);runtime.print_result(command,result,id);if(result.exit)return 0;
        }catch(const std::exception& e){
            // Unexpected native/protocol failure is not a user-error recovery
            // or a second attempted slot. Preserve partial actual receipts.
            std::cerr<<"NC32_RUNTIME_STOP: "<<e.what()<<'\n';
            return 1;
        }
    }
    if(!std::cin.eof()){std::cerr<<"NC32_RUNTIME_STOP: input stream failed\n";return 2;}
    return 0;
}
