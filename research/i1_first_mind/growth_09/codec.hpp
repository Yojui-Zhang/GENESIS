#pragma once
#include <cstdint>
#include <cstddef>
#include <vector>
#include <stdexcept>
#include <limits>
#include <string>
namespace gnle7 {
using Bytes=std::vector<std::uint8_t>;
inline constexpr std::size_t FileLimit=128u*1024u;
struct Writer {
    Bytes bytes;
    void u8(std::uint8_t x){if(bytes.size()>=FileLimit)throw std::runtime_error("write cap");bytes.push_back(x);}
    void u32(std::uint32_t x){for(int i=0;i<4;i++)u8(std::uint8_t(x>>(8*i)));}
    void u64(std::uint64_t x){for(int i=0;i<8;i++)u8(std::uint8_t(x>>(8*i)));}
    void i32(int x){static_assert(sizeof(int)==4,"protocol int");u32(static_cast<std::uint32_t>(x));}
    void boolean(bool v){u8(v?1:0);}
    void blob(const Bytes& b){if(b.size()>FileLimit||bytes.size()>FileLimit-b.size())throw std::runtime_error("blob cap");bytes.insert(bytes.end(),b.begin(),b.end());}
};
struct Reader {
    const Bytes& bytes; std::size_t pos=0;
    explicit Reader(const Bytes&b):bytes(b){if(b.size()>FileLimit)throw std::runtime_error("read cap");}
    std::uint8_t u8(){if(pos>=bytes.size())throw std::runtime_error("truncated");return bytes[pos++];}
    std::uint32_t u32(){std::uint32_t v=0;for(int i=0;i<4;i++)v|=std::uint32_t(u8())<<(8*i);return v;}
    std::uint64_t u64(){std::uint64_t v=0;for(int i=0;i<8;i++)v|=std::uint64_t(u8())<<(8*i);return v;}
    int i32(){auto u=u32();return u<=std::uint32_t(std::numeric_limits<int>::max())?int(u):int(std::int64_t(u)-4294967296ll);}
    bool boolean(){auto v=u8();if(v>1)throw std::runtime_error("invalid bool");return v!=0;}
    Bytes blob(std::size_t n){if(n>bytes.size()-pos)throw std::runtime_error("truncated blob");Bytes b(bytes.begin()+pos,bytes.begin()+pos+n);pos+=n;return b;}
    void end() const{if(pos!=bytes.size())throw std::runtime_error("trailing bytes");}
};
// Non-cryptographic deterministic corruption checksum, not a security signature.
// Domain and version are included in serialized header.
inline std::uint64_t checksum(const Bytes& b){std::uint64_t h=14695981039346656037ull;for(auto x:b){h^=x;h*=1099511628211ull;}return h;}
}
