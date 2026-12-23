#pragma once
#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>

// Public engineering only. This header contains no world read/write path.
namespace genesis_r16 {
using Nm = std::int64_t;
constexpr Nm limit = 1000000000LL;
struct Bounds { Nm lower, upper; };
enum class Verdict { pass, fail, unknown };
inline Verdict classify(Bounds b,Nm radius,Nm gap) {
    const Nm target=radius+gap;  // validated integer nm; 0.1 nm convention
    return b.lower>target ? Verdict::pass : (b.upper<=target ? Verdict::fail : Verdict::unknown);
}
inline const char* status(Verdict v) {
    return v==Verdict::pass ? "PASS" : (v==Verdict::fail ? "FAIL" : "UNKNOWN");
}
inline const char* reason(Verdict v) {
    return v==Verdict::pass ? "LOWER" : (v==Verdict::fail ? "UPPER" : "OVERLAP");
}
inline bool decimal(const std::string& s,Nm& x) {
    if(s.empty()) return false;
    x=0;
    for(char c:s) {
        if(c<'0'||c>'9') return false;
        const Nm d=c-'0';
        if(x>(limit-d)/10) return false;
        x=x*10+d;
    }
    return true;
}
inline Bounds enclose(const std::vector<Nm>& y,Nm step,Nm error) {
    const Nm m=*std::min_element(y.begin(),y.end());
    return {std::max<Nm>(0,m-error-step/2),m+error};
}
inline std::string observation(const std::vector<std::string>& f) {
    // ID is not passed to the inference function. f starts at n.
    constexpr auto invalid="REJECT - - INVALID";
    if(f.size()<8) return invalid;
    Nm n,step,e,radius,gap,covered;
    if(!decimal(f[0],n)||n<2||n>33||f.size()!=6+static_cast<std::size_t>(n)||
       !decimal(f[1],step)||step<=0||step%2!=0||!decimal(f[2],e)||
       !decimal(f[3],radius)||radius<=0||!decimal(f[4],gap)||
       !decimal(f[5],covered)||covered>1) return invalid;
    std::vector<Nm> y(static_cast<std::size_t>(n));
    for(Nm i=0;i<n;++i) {
        if(!decimal(f[6+i],y[i])) return invalid;
        for(Nm j=0;j<i;++j){
            const Nm delta=std::max(y[j],y[i])-std::min(y[j],y[i]);
            if(delta>(i-j)*step+2*e) return invalid;
        }
    }
    if(!covered) return "UNKNOWN - - UNCOVERED";
    const auto b=enclose(y,step,e);
    const auto v=classify(b,radius,gap);
    return std::string(status(v))+" "+std::to_string(b.lower)+" "+std::to_string(b.upper)+" "+reason(v);
}
} // namespace genesis_r16
