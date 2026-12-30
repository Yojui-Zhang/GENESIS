#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include <limits>
#include <new>
#include <vector>
#include <zlib.h>

namespace genesis_nc13 {

constexpr std::size_t input_limit=256*1024;
constexpr std::size_t prefix_limit=512;

enum class Op : std::uint8_t { raw,fast,dense };
struct Features { std::array<double,5> x{}; };
struct Receipt {
    Op op{Op::raw};
    std::uint32_t input_bytes{},output_bytes{};
    bool roundtrip_verified{},ok{};
    std::uint64_t cpu_ns{},workspace_peak_bytes{},zlib_peak_bytes{};
};

// Fixed aggregates of only the current length and first <=512 bytes.
// No name, path, data type, ID, digest, order, codec result or future input.
inline Features observe(const std::vector<std::uint8_t>& data) noexcept {
    Features result{};
    if (data.empty() || data.size()>input_limit) return result;
    const std::size_t m=std::min(data.size(),prefix_limit);
    std::array<std::uint16_t,256> counts{};
    std::size_t repeats=0,printable=0;
    for (std::size_t i=0;i<m;++i) {
        const auto b=data[i];
        ++counts[b];
        repeats+=i!=0 && b==data[i-1];
        printable+=(b>=0x20 && b<=0x7e) || b==9 || b==10 || b==13;
    }
    double entropy=0;
    std::uint16_t peak=0;
    for (const auto n:counts) {
        if (!n) continue;
        peak=std::max(peak,n);
        const double p=static_cast<double>(n)/static_cast<double>(m);
        entropy-=p*std::log2(p);
    }
    result.x={std::log1p(static_cast<double>(data.size()))/std::log1p(static_cast<double>(input_limit)),
              static_cast<double>(peak)/static_cast<double>(m),
              std::clamp(entropy/8.0,0.0,1.0),
              m>1?static_cast<double>(repeats)/static_cast<double>(m-1):0.0,
              static_cast<double>(printable)/static_cast<double>(m)};
    return result;
}

namespace op_detail {
// Measure zlib's requested dynamic arena allocation, including the
// alignment/size header we actually allocate. Not OS RSS or allocator
// implementation hidden padding. The two streams execute sequentially.
struct Arena {
    std::uint64_t live{},peak{};
};
struct alignas(std::max_align_t) Block { std::size_t bytes; };

inline voidpf alloc(voidpf opaque,uInt items,uInt size) noexcept {
    auto& arena=*static_cast<Arena*>(opaque);
    const auto count=static_cast<std::size_t>(items),unit=static_cast<std::size_t>(size);
    if (unit && count>(std::numeric_limits<std::size_t>::max()-sizeof(Block))/unit) return nullptr;
    const auto bytes=count*unit+sizeof(Block);
    if (bytes>std::numeric_limits<std::uint64_t>::max()-arena.live) return nullptr;
    auto* area=static_cast<Block*>(std::calloc(1,bytes));
    if (!area) return nullptr;
    // Begin the trivial header object's lifetime in allocated storage.
    new (area) Block{bytes};
    arena.live+=bytes;
    arena.peak=std::max(arena.peak,arena.live);
    return area+1;
}
inline void release(voidpf opaque,voidpf ptr) noexcept {
    if (!ptr) return;
    auto& arena=*static_cast<Arena*>(opaque);
    auto* area=static_cast<Block*>(ptr)-1;
    arena.live-=area->bytes;
    area->~Block();
    std::free(area);
}

inline void attach(z_stream& stream,Arena& arena) noexcept {
    stream.zalloc=alloc;
    stream.zfree=release;
    stream.opaque=&arena;
}

inline std::uint64_t elapsed(std::clock_t start) noexcept {
    const auto stop=std::clock();
    if (start==static_cast<std::clock_t>(-1) || stop==static_cast<std::clock_t>(-1) ||
        stop<start) return 0;
    // Actual process CPU time, quantized to the platform clock resolution.
    return static_cast<std::uint64_t>((static_cast<long double>(stop)-static_cast<long double>(start))
                                      *1000000000.0L/static_cast<long double>(CLOCKS_PER_SEC));
}
} // namespace op_detail

// Real native operation on external-owned bytes. For zlib use the
// installed default zlib format and level 1 or 9, never a new codec.
// Verify complete byte roundtrip; no persisted encoded payload.
inline Receipt execute(Op op,const std::vector<std::uint8_t>& data) {
    Receipt r{};
    r.op=op;
    if (data.size()<=std::numeric_limits<std::uint32_t>::max())
        r.input_bytes=static_cast<std::uint32_t>(data.size());
    if (data.empty() || data.size()>input_limit ||
        (op!=Op::raw && op!=Op::fast && op!=Op::dense)) return r;
    const auto started=std::clock();
    try {
        if (op==Op::raw) {
            // Actual identity encode/decode copies, not just a length guess.
            const std::vector<std::uint8_t> encoded(data);
            const std::vector<std::uint8_t> decoded(encoded);
            r.output_bytes=static_cast<std::uint32_t>(encoded.size());
            r.workspace_peak_bytes=static_cast<std::uint64_t>(data.capacity())+
                                   encoded.capacity()+decoded.capacity();
            r.roundtrip_verified=decoded==data;
            r.ok=r.roundtrip_verified;
        } else {
            // Allocate both buffers before either zlib stream. Extra one
            // byte of decode space avoids a boundary ambiguity; verify
            // actual output byte length equals the original length.
            const auto bound=compressBound(static_cast<uLong>(data.size()));
            std::vector<std::uint8_t> encoded(static_cast<std::size_t>(bound));
            std::vector<std::uint8_t> decoded(data.size()+1);
            const std::uint64_t buffers=static_cast<std::uint64_t>(data.capacity())+
                                        encoded.capacity()+decoded.capacity();
            op_detail::Arena arena{};
            z_stream encoder{};
            op_detail::attach(encoder,arena);
            bool encoded_ok=false;
            if (deflateInit(&encoder,op==Op::fast?1:9)==Z_OK) {
                encoder.next_in=const_cast<Bytef*>(reinterpret_cast<const Bytef*>(data.data()));
                encoder.avail_in=static_cast<uInt>(data.size());
                encoder.next_out=reinterpret_cast<Bytef*>(encoded.data());
                encoder.avail_out=static_cast<uInt>(encoded.size());
                const int status=deflate(&encoder,Z_FINISH);
                encoded_ok=status==Z_STREAM_END && encoder.total_in==data.size() &&
                           encoder.total_out>0 && encoder.total_out<=encoded.size();
                if (encoded_ok) r.output_bytes=static_cast<std::uint32_t>(encoder.total_out);
                const int ended=deflateEnd(&encoder);
                encoded_ok=encoded_ok && ended==Z_OK && arena.live==0;
            }
            if (encoded_ok) {
                z_stream decoder{};
                op_detail::attach(decoder,arena);
                if (inflateInit(&decoder)==Z_OK) {
                    decoder.next_in=reinterpret_cast<Bytef*>(encoded.data());
                    decoder.avail_in=static_cast<uInt>(r.output_bytes);
                    decoder.next_out=reinterpret_cast<Bytef*>(decoded.data());
                    decoder.avail_out=static_cast<uInt>(decoded.size());
                    const int status=inflate(&decoder,Z_FINISH);
                    const bool exact=status==Z_STREAM_END && decoder.total_in==r.output_bytes &&
                        decoder.total_out==data.size() &&
                        std::equal(data.begin(),data.end(),decoded.begin());
                    const int ended=inflateEnd(&decoder);
                    r.roundtrip_verified=exact && ended==Z_OK && arena.live==0;
                    r.ok=r.roundtrip_verified;
                }
            }
            r.zlib_peak_bytes=arena.peak;
            r.workspace_peak_bytes=buffers+arena.peak;
        }
    } catch (const std::bad_alloc&) {
        // Allocation failure is not successful evidence or a reward.
        r.ok=false;
        r.roundtrip_verified=false;
    }
    r.cpu_ns=op_detail::elapsed(started);
    return r;
}

} // namespace genesis_nc13
