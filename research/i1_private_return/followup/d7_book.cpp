// D7 offline bounded request-correlation contract only. No policy/world/clock.
// Fresh initial offers must come from a trusted supervisor; handles are local
// transport bindings, never model features. No restart or cross-session claim.
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <type_traits>

namespace {
using Byte = std::uint8_t;
constexpr int slot_count = 4, max_pending = 2, max_handle = 18;
constexpr Byte absent = 2;
enum Phase : Byte { free_slot, warm_pending, waiting_c, query_pending };
enum Response : Byte { no_response, value, refused, timeout };
struct Slot {
    Byte handle{}, phase{free_slot}, source{absent}, response{no_response}, bit{absent};
};
struct Book {
    Byte issued{};
    std::array<Slot, slot_count> slots{};

    static bool valid_slot(int s) { return s >= 0 && s < slot_count; }
    static bool valid_handle(int h) { return h >= 1 && h <= max_handle; }
    static bool valid_bit(int b) { return b == 0 || b == 1; }
    unsigned pending() const {
        unsigned n = 0;
        for (const auto& s : slots) n += s.phase != free_slot;
        return n;
    }
    bool waiting() const {
        for (const auto& s : slots) if (s.phase == waiting_c) return true;
        return false;
    }
    bool matches(int slot, int handle) const {
        return valid_slot(slot) && valid_handle(handle) &&
               slots[slot].phase != free_slot && slots[slot].handle == handle;
    }
private:
    // W/Q is a trusted fresh offer, not itself replay-detectable. Invalid offers
    // consume no handle; accepted offers consume one even if later expired.
    int open(int slot, int source, Phase phase) {
        if (!valid_slot(slot) || issued >= max_handle || waiting() ||
            slots[slot].phase != free_slot || pending() >= max_pending) return 0;
        if (!((phase == warm_pending && source == absent) ||
              (phase == waiting_c && valid_bit(source)))) return 0;
        Book next = *this;
        ++next.issued;
        next.slots[slot] = Slot{next.issued, phase, Byte(source), no_response, absent};
        *this = next;
        return issued;
    }
public:
    int warm(int slot) { return open(slot, absent, warm_pending); }
    int query(int slot, int source) { return open(slot, source, waiting_c); }
    bool c(int slot, int handle, int source, int disposition, int bit) {
        if (!matches(slot, handle) || !valid_bit(source)) return false;
        const auto& s = slots[slot];
        if (s.phase != waiting_c || s.source != source ||
            !((disposition == value && valid_bit(bit)) ||
              ((disposition == refused || disposition == timeout) && bit == -1))) return false;
        Book next = *this;
        auto& q = next.slots[slot];
        q.phase = query_pending;
        q.response = Byte(disposition);
        q.bit = disposition == value ? Byte(bit) : absent;
        *this = next;
        return true;
    }
private:
    // Same serialized receipt boundary as D4: no R/E while a Q awaits C.
    // A real R must contain one bit; E has no bit and is a distinct operation.
    // Neither fabricates a model prediction or learning update.
    bool settle(int slot, int handle) {
        if (!matches(slot, handle) || waiting()) return false;
        const auto phase = slots[slot].phase;
        if (phase != warm_pending && phase != query_pending) return false;
        Book next = *this;
        next.slots[slot] = Slot{};
        *this = next;
        return true;
    }
public:
    bool r(int slot, int handle, int actual) {
        return valid_bit(actual) && settle(slot, handle);
    }
    bool e(int slot, int handle) { return settle(slot, handle); }
};
static_assert(sizeof(Byte) == 1);
static_assert(sizeof(Slot) == 5 && alignof(Slot) == 1);
static_assert(sizeof(Book) == 21 && alignof(Book) == 1);
static_assert(std::is_trivially_copyable<Book>::value);
static_assert(sizeof(Book) * 2 <= 256 && max_handle <= 255);

// Book contains only canonical byte fields, and sizes above exclude padding.
// The fixture retains an exact before copy; every refusal must be unchanged.
void require(bool condition) {
    if (!condition) throw std::runtime_error("fixture expectation failed");
}
void dump(const Book& b) {
    const auto* bytes = reinterpret_cast<const unsigned char*>(&b);
    for (std::size_t i = 0; i < sizeof(Book); ++i)
        std::cout << std::hex << std::setw(2) << std::setfill('0') << unsigned(bytes[i]);
    std::cout << std::dec;
}
template <typename Fn>
void check(Book& b, const char* label, int expected, Fn op) {
    const Book before = b;
    const int actual = op();
    const bool equal = std::memcmp(&before, &b, sizeof(Book)) == 0;
    std::cout << label << " expected=" << expected << " actual=" << actual
              << " unchanged=" << (equal ? 1 : 0) << " state=";
    dump(b);
    std::cout << '\n';
    require(actual == expected && (actual == 0 ? equal : !equal));
    require(b.pending() <= max_pending && b.issued <= max_handle);
}
void skip_fixture() {
    std::cout << "G1 same slot after skipped external generation; no skipped event input\n";
    Book b;
    check(b, "G1.W(slot0)->handle1", 1, [&]{ return b.warm(0); });
    check(b, "G1.R(slot0,h1,bit1)", 1, [&]{ return b.r(0,1,1); });
    // The observer misses one external opportunity: deliberately no Book call
    // and no external slot-generation or skipped-count input.
    check(b, "G1.Q(slot0,source1)->handle2", 2, [&]{ return b.query(0,1); });
    check(b, "G1.C(slot0,h2,source1,value0)", 1, [&]{ return b.c(0,2,1,value,0); });
    // Both R payload bits are 1; only the actor-issued binding differs.
    check(b, "G1.stale warm R(slot0,h1,bit1)", 0, [&]{ return b.r(0,1,1); });
    check(b, "G1.current R(slot0,h2,bit1)", 1, [&]{ return b.r(0,2,1); });
    require(b.issued == 2 && b.pending() == 0 && !b.waiting());
}
void negative_fixture() {
    std::cout << "G2 phase, typed bindings, capacity, atomic reject and unknown\n";
    Book b;
    check(b, "G2.W invalid negative slot", 0, [&]{ return b.warm(-1); });
    check(b, "G2.Q invalid high slot", 0, [&]{ return b.query(4,0); });
    check(b, "G2.Q invalid source", 0, [&]{ return b.query(0,2); });
    check(b, "G2.Q invalid negative source", 0, [&]{ return b.query(0,-1); });
    check(b, "G2.R no pending", 0, [&]{ return b.r(0,1,0); });
    check(b, "G2.E no pending", 0, [&]{ return b.e(0,1); });
    check(b, "G2.C no pending", 0, [&]{ return b.c(0,1,0,value,0); });
    check(b, "G2.W slot0", 1, [&]{ return b.warm(0); });
    check(b, "G2.C for warm", 0, [&]{ return b.c(0,1,0,value,0); });
    check(b, "G2.W live slot", 0, [&]{ return b.warm(0); });
    check(b, "G2.Q live slot", 0, [&]{ return b.query(0,0); });
    check(b, "G2.R invalid value", 0, [&]{ return b.r(0,1,-1); });
    check(b, "G2.R wrong slot", 0, [&]{ return b.r(3,1,1); });
    check(b, "G2.Q slot1 source0", 2, [&]{ return b.query(1,0); });
    check(b, "G2.Q second while waiting", 0, [&]{ return b.query(2,1); });
    check(b, "G2.W while waiting", 0, [&]{ return b.warm(2); });
    check(b, "G2.R query before C", 0, [&]{ return b.r(1,2,0); });
    check(b, "G2.E query before C", 0, [&]{ return b.e(1,2); });
    check(b, "G2.R older warm while waiting", 0, [&]{ return b.r(0,1,1); });
    check(b, "G2.C invalid slot", 0, [&]{ return b.c(4,2,0,value,0); });
    check(b, "G2.C wrong slot", 0, [&]{ return b.c(0,2,0,value,0); });
    check(b, "G2.C invalid zero handle", 0, [&]{ return b.c(1,0,0,value,0); });
    check(b, "G2.C invalid overcap handle", 0, [&]{ return b.c(1,19,0,value,0); });
    check(b, "G2.C wrong handle", 0, [&]{ return b.c(1,1,0,value,0); });
    check(b, "G2.C invalid source", 0, [&]{ return b.c(1,2,2,value,0); });
    check(b, "G2.C wrong source", 0, [&]{ return b.c(1,2,1,value,0); });
    check(b, "G2.C invalid disposition", 0, [&]{ return b.c(1,2,0,99,-1); });
    check(b, "G2.C value missing", 0, [&]{ return b.c(1,2,0,value,-1); });
    check(b, "G2.C invalid bit", 0, [&]{ return b.c(1,2,0,value,2); });
    check(b, "G2.C refused with illegal bit", 0, [&]{ return b.c(1,2,0,refused,0); });
    check(b, "G2.C timeout with illegal bit", 0, [&]{ return b.c(1,2,0,timeout,1); });
    check(b, "G2.C refused without bit", 1, [&]{ return b.c(1,2,0,refused,-1); });
    require(b.slots[1].phase == query_pending && b.slots[1].response == refused &&
            b.slots[1].bit == absent && !b.waiting());
    check(b, "G2.C duplicate", 0, [&]{ return b.c(1,2,0,refused,-1); });
    check(b, "G2.W third pending", 0, [&]{ return b.warm(2); });
    check(b, "G2.Q third pending", 0, [&]{ return b.query(2,1); });
    check(b, "G2.R wrong handle", 0, [&]{ return b.r(1,1,0); });
    check(b, "G2.E wrong handle", 0, [&]{ return b.e(1,1); });
    check(b, "G2.R invalid high bit", 0, [&]{ return b.r(1,2,2); });
    check(b, "G2.R actual bit after refused C (not prediction)", 1, [&]{ return b.r(1,2,0); });
    check(b, "G2.R duplicate retired handle", 0, [&]{ return b.r(1,2,0); });
    check(b, "G2.E retired handle", 0, [&]{ return b.e(1,2); });
    check(b, "G2.E warm missing (no bit)", 1, [&]{ return b.e(0,1); });
    check(b, "G2.R after warm expiry", 0, [&]{ return b.r(0,1,0); });
    check(b, "G2.E duplicate expiry", 0, [&]{ return b.e(0,1); });
    check(b, "G2.Q reuse expired slot0", 3, [&]{ return b.query(0,1); });
    check(b, "G2.C timeout without bit", 1, [&]{ return b.c(0,3,1,timeout,-1); });
    require(b.slots[0].phase == query_pending && b.slots[0].response == timeout &&
            b.slots[0].bit == absent);
    check(b, "G2.E query missing (no bit)", 1, [&]{ return b.e(0,3); });
    check(b, "G2.R after query expiry", 0, [&]{ return b.r(0,3,0); });
    require(b.issued == 3 && b.pending() == 0 && !b.waiting());
}
void exhaustion_fixture() {
    std::cout << "G3 18 accepted openings; no wrap; refused/timeout/expired count\n";
    Book b;
    for (int h = 1; h <= max_handle; ++h) {
        const int slot = (h-1) % slot_count;
        if (h <= 2) {
            check(b, "G3.W", h, [&]{ return b.warm(slot); });
        } else {
            const int source = h % 2;
            check(b, "G3.Q", h, [&]{ return b.query(slot,source); });
            const int disposition = h % 3 == 0 ? refused : h % 3 == 1 ? timeout : value;
            const int bit = disposition == value ? h % 2 : -1;
            check(b, "G3.C", 1, [&]{ return b.c(slot,h,source,disposition,bit); });
        }
        if (h % 2 == 0) check(b, "G3.E", 1, [&]{ return b.e(slot,h); });
        else check(b, "G3.R", 1, [&]{ return b.r(slot,h,1); });
        require(b.issued == h && b.pending() == 0);
    }
    check(b, "G3.W beyond cap", 0, [&]{ return b.warm(0); });
    check(b, "G3.Q beyond cap", 0, [&]{ return b.query(0,0); });
    check(b, "G3.old handle1 still absent", 0, [&]{ return b.r(0,1,0); });
    require(b.issued == max_handle && b.pending() == 0 && !b.waiting());
}
} // namespace

int main() {
    try {
        std::cout << "D7 bounded local response correlation; engineering only; bytes="
                  << sizeof(Book) << " with atomic copy=" << 2*sizeof(Book) << '\n';
        skip_fixture();
        negative_fixture();
        exhaustion_fixture();
        std::cout << "PASS G1 G2 G3; trusted current-offer assumption; no learning or restart claim\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
