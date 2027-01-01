#pragma once
#include <cstdint>
#include <cstring>
#include <string>

namespace guided01 {
// User text stays data. No locale, Unicode folding, hash-only comparison,
// escaping-to-shell, or filename interpolation. Decode shortest UTF-8 scalars.
inline bool label_ok(const std::string& s) noexcept {
    if (s.empty() || s.size()>48 || s=="." || s==".." || s.front()==' ' || s.back()==' ') return false;
    for (std::size_t i=0;i<s.size();) {
        unsigned a=static_cast<unsigned char>(s[i++]);
        std::uint32_t v; unsigned more;
        if (a<0x80) {v=a;more=0;}
        else if (a>=0xc2 && a<=0xdf) {v=a&31;more=1;}
        else if (a>=0xe0 && a<=0xef) {v=a&15;more=2;}
        else if (a>=0xf0 && a<=0xf4) {v=a&7;more=3;}
        else return false;
        if (i+more>s.size()) return false;
        for (unsigned j=0;j<more;++j) {
            unsigned b=static_cast<unsigned char>(s[i++]);
            if ((b&0xc0)!=0x80) return false;
            v=(v<<6)|(b&63);
        }
        if ((more==2 && v<0x800) || (more==3 && v<0x10000) ||
            v>0x10ffff || (v>=0xd800&&v<=0xdfff) ||
            v<0x20 || (v>=0x7f&&v<=0x9f) || v==0xad ||
            v==0x61c || (v>=0x200b&&v<=0x200f) ||
            (v>=0x2028&&v<=0x202e) || (v>=0x2060&&v<=0x206f) ||
            v==0xfeff || (v>=0xfff9&&v<=0xfffb) ||
            (v>=0xe0000&&v<=0xe007f) || v==0xfffe || v==0xffff)
            return false;
        // Refuse common filesystem/shell metacharacters rather than
        // reinterpreting these as syntax or altering the submitted bytes.
        if (v<128 && std::strchr("/\\`;$|&<>\"'*?{}[]()",static_cast<int>(v))!=nullptr)
            return false;
    }
    return true;
}
}
