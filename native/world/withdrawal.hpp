#pragma once
#include "attribute_memory.hpp"

namespace genesis::research {
enum class WithdrawalArm { exact, reset, global, frozen, latest };

template<WithdrawalArm A>
class WithdrawalLedger {
    AttributeMemory<true> base;
    std::array<std::uint8_t,3> journal{};
    std::uint8_t delivered{};

    unsigned code(unsigned i) const {
        return (journal[i/4] >> (2*(i%4))) & 3u;
    }
    void assign(unsigned i,unsigned value) {
        unsigned shift=2*(i%4);
        journal[i/4]=(journal[i/4] & ~(3u<<shift)) | (value<<shift);
    }
    static int sign(unsigned c) { return c==1 ? 1 : c==2 ? -1 : 0; }
public:
    explicit WithdrawalLedger(const AttributeMemory<true>& old) : base(old) {}
    unsigned used() const { return delivered; }
    int predict(unsigned s, unsigned word) const {
        if (s>=4) throw std::invalid_argument("site");
        const int original=base.predict(word);
        if constexpr (A==WithdrawalArm::frozen) return original;
        int vote=0;
        for (unsigned i=0;i<delivered;++i) {
            if (A!=WithdrawalArm::global && i%4!=s) continue;
            int value=sign(code(i));
            if constexpr (A==WithdrawalArm::latest) { if (value) vote=value; }
            else vote+=value;
        }
        bool flip=A==WithdrawalArm::latest ? vote<0 : 2*vote+3<0;
        return flip ? -original : original;
    }
    void receive(unsigned word,unsigned y) {
        if (delivered>=12 || word>127 || y>1) throw std::invalid_argument("receipt");
        const int v=base.predict(word)*(y ? 1 : -1);
        assign(delivered++,v>0 ? 1 : v<0 ? 2 : 3);
    }
    // 0 not delivered (including foreign 255), 1 previously live, 2 already withdrawn.
    unsigned withdraw(unsigned i) {
        if (i>=delivered) return 0;
        if (!code(i)) return 2;
        assign(i,0);
        if constexpr (A==WithdrawalArm::reset) {
            // Forget other votes without pretending their authorization was withdrawn.
            for (unsigned j=i%4;j<delivered;j+=4)
                if (code(j)) assign(j,3);
        }
        return 1;
    }
};
static_assert(sizeof(WithdrawalLedger<WithdrawalArm::exact>)==33);
} // namespace genesis::research
