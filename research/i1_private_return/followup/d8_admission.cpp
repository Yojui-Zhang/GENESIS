// D8: offline source-side timing admission. No actor, clock, fee, or world.
// Source context and actual C issuance/arrival are trusted supervisor facts,
// not information made available to a learning policy.
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>

namespace {
using Tick = std::int64_t;
using Byte = std::uint8_t;
constexpr Tick tick_max = std::numeric_limits<std::uint32_t>::max();
using Time = std::optional<Tick>;
using Lease = std::optional<Byte>;

struct Offer {
    Time opened, deadline, due, now;
    bool current, eligible, served, result_delivered;
};

bool valid_time(const Time& t) {
    return t && *t >= 0 && *t <= tick_max;
}

// All ordering checks precede subtraction. Both operands are then in the
// bounded nonnegative domain and deadline >= opened >= 0.
Lease admit(const Offer& o) {
    if (!o.current || !o.eligible || o.served || o.result_delivered ||
        !valid_time(o.opened) || !valid_time(o.deadline) ||
        !valid_time(o.due) || !valid_time(o.now)) return std::nullopt;
    const Tick opened = *o.opened, deadline = *o.deadline, due = *o.due, now = *o.now;
    if (deadline < opened || due <= opened || now < opened ||
        now > deadline || now >= due) return std::nullopt;
    const Tick duration = deadline - opened;
    if (duration != 1 && duration != 2) return std::nullopt;
    // No absolute clock, due time, identity, or unused responses in the lease.
    return static_cast<Byte>(deadline - now);
}

enum class Kind : Byte { value, refused, timeout, absent };
struct Reply {
    Kind kind;
    std::optional<Byte> bit;
};
bool operator==(const Reply& a, const Reply& b) {
    return a.kind == b.kind && a.bit == b.bit;
}
using Receipt = std::optional<Reply>;

struct Response {
    // Immutable admission-time supervisor context; the flags below represent
    // the actual current receipt context, not a replay of admission certainty.
    Offer offer;
    Lease accepted;
    Time issued_at, arrived_at;
    bool current, same_offer, same_source, actually_issued, actually_received;
    bool result_delivered, duplicate;
    Kind kind;
    std::optional<int> bit;
};

Receipt accept_same_cut_reply(const Response& r) {
    const Lease permitted = admit(r.offer);
    if (!permitted || !r.accepted || *permitted != *r.accepted ||
        !r.current || !r.same_offer || !r.same_source ||
        !r.actually_issued || !r.actually_received ||
        r.result_delivered || r.duplicate ||
        !valid_time(r.issued_at) || !valid_time(r.arrived_at)) return std::nullopt;
    // D4's immediate query-return model: no deferred C, even if its arrival
    // would still lie in the original opening window. No retroactive response.
    if (*r.issued_at != *r.offer.now || *r.arrived_at != *r.issued_at ||
        *r.arrived_at > *r.offer.deadline || *r.arrived_at >= *r.offer.due)
        return std::nullopt;
    if (r.kind == Kind::value && r.bit && (*r.bit == 0 || *r.bit == 1))
        return Reply{Kind::value, static_cast<Byte>(*r.bit)};
    if ((r.kind == Kind::refused || r.kind == Kind::timeout) && !r.bit)
        return Reply{r.kind, std::nullopt};
    // Absence of an actual C, absence of a value for a value receipt, and an
    // invalid typed response are rejected, not converted into a result bit.
    return std::nullopt;
}

void require(bool ok) {
    if (!ok) throw std::runtime_error("D8 fixture expectation failed");
}
template <typename T>
void write_optional(const std::optional<T>& v) {
    if (v) std::cout << +*v;
    else std::cout << '-';
}
void write_offer(const Offer& o) {
    std::cout << " open="; write_optional(o.opened);
    std::cout << " deadline="; write_optional(o.deadline);
    std::cout << " due="; write_optional(o.due);
    std::cout << " now="; write_optional(o.now);
    std::cout << " current=" << o.current << " eligible=" << o.eligible
              << " served=" << o.served << " result=" << o.result_delivered;
}
void write_receipt(const Receipt& r) {
    if (!r) { std::cout << "reject"; return; }
    std::cout << unsigned(r->kind) << ':';
    write_optional(r->bit);
}
void check_offer(const char* label, const Offer& o, Lease expected) {
    const Lease actual = admit(o);
    std::cout << "O " << label;
    write_offer(o);
    std::cout << " expected="; write_optional(expected);
    std::cout << " actual="; write_optional(actual);
    std::cout << '\n';
    require(actual == expected);
}
void check_reply(const char* label, const Response& r, Receipt expected) {
    const Receipt actual = accept_same_cut_reply(r);
    std::cout << "C " << label;
    write_offer(r.offer);
    std::cout << " accepted="; write_optional(r.accepted);
    std::cout << " issued="; write_optional(r.issued_at);
    std::cout << " arrived="; write_optional(r.arrived_at);
    std::cout << " rcurr=" << r.current << " same_offer=" << r.same_offer
              << " same_source=" << r.same_source << " did_issue=" << r.actually_issued
              << " did_receive=" << r.actually_received << " rresult=" << r.result_delivered
              << " dup=" << r.duplicate << " kind=" << unsigned(r.kind) << " bit=";
    write_optional(r.bit);
    std::cout << " expected="; write_receipt(expected);
    std::cout << " actual="; write_receipt(actual);
    std::cout << '\n';
    require(actual == expected);
}

void fixture() {
    const Offer endpoint{46,48,51,48,true,true,false,false};
    const Offer one{46,48,51,47,true,true,false,false};
    const Offer two{46,48,51,46,true,true,false,false};
    // Old D5 metadata only. These C values are new artificial typed controls,
    // not the archived opportunity's actual response or prediction.
    const Response exact{endpoint,Byte(0),48,48,true,true,true,true,true,false,false,Kind::value,1};
    const Receipt value1=Reply{Kind::value,Byte(1)};
    const Receipt value0=Reply{Kind::value,Byte(0)};
    const Receipt refusal=Reply{Kind::refused,std::nullopt};
    const Receipt timeout=Reply{Kind::timeout,std::nullopt};
    std::cout << "G1 current inclusive endpoint before own result, synthetic C only\n";
    check_offer("G1.endpoint",endpoint,Byte(0));
    check_reply("G1.exact_same_cut",exact,value1);

    std::cout << "G2 legal remaining controls and source-side refusals\n";
    check_offer("G2.remaining1",one,Byte(1));
    check_offer("G2.remaining2",two,Byte(2));
    check_offer("G2.duration1_open",{46,47,51,46,true,true,false,false},Byte(1));
    check_offer("G2.duration1_endpoint",{46,47,51,47,true,true,false,false},Byte(0));
    check_offer("G2.early",{46,48,51,45,true,true,false,false},std::nullopt);
    check_offer("G2.expired",{46,48,51,49,true,true,false,false},std::nullopt);
    check_offer("G2.due_equal",{46,48,48,48,true,true,false,false},std::nullopt);
    check_offer("G2.due_before_now",{46,48,47,48,true,true,false,false},std::nullopt);
    check_offer("G2.due_before_open",{46,48,45,46,true,true,false,false},std::nullopt);
    check_offer("G2.deadline_before_open",{46,45,51,46,true,true,false,false},std::nullopt);
    check_offer("G2.duration0_invalid",{46,46,51,46,true,true,false,false},std::nullopt);
    check_offer("G2.duration3_invalid",{46,49,51,46,true,true,false,false},std::nullopt);
    check_offer("G2.missing_open",{std::nullopt,48,51,48,true,true,false,false},std::nullopt);
    check_offer("G2.missing_deadline",{46,std::nullopt,51,48,true,true,false,false},std::nullopt);
    check_offer("G2.missing_due",{46,48,std::nullopt,48,true,true,false,false},std::nullopt);
    check_offer("G2.missing_now",{46,48,51,std::nullopt,true,true,false,false},std::nullopt);
    check_offer("G2.no_current",{46,48,51,48,false,true,false,false},std::nullopt);
    check_offer("G2.ineligible",{46,48,51,48,true,false,false,false},std::nullopt);
    check_offer("G2.duplicate_offer",{46,48,51,48,true,true,true,false},std::nullopt);
    check_offer("G2.result_already",{46,48,51,48,true,true,false,true},std::nullopt);
    check_offer("G2.negative_open",{-1,1,2,0,true,true,false,false},std::nullopt);
    check_offer("G2.negative_deadline",{0,-1,2,0,true,true,false,false},std::nullopt);
    check_offer("G2.negative_due",{0,1,-1,0,true,true,false,false},std::nullopt);
    check_offer("G2.negative_now",{0,1,2,-1,true,true,false,false},std::nullopt);
    check_offer("G2.out_of_domain",{tick_max-1,tick_max+1,tick_max+2,tick_max,true,true,false,false},std::nullopt);
    check_offer("G2.extreme_no_subtract",{std::numeric_limits<Tick>::min(),std::numeric_limits<Tick>::max(),51,48,true,true,false,false},std::nullopt);
    check_offer("G2.upper_legal",{tick_max-3,tick_max-1,tick_max,tick_max-1,true,true,false,false},Byte(0));

    auto c=exact;
    c.kind=Kind::refused; c.bit.reset(); check_reply("G2.refused_no_bit",c,refusal);
    c=exact; c.kind=Kind::timeout; c.bit.reset(); check_reply("G2.timeout_no_bit",c,timeout);
    c=exact; c.bit=0; check_reply("G2.value0",c,value0);
    c=exact; c.offer=one; c.accepted=Byte(1); c.issued_at=47; c.arrived_at=47;
    check_reply("G2.remaining1_same_cut",c,value1);
    c=exact; c.arrived_at=49; check_reply("G2.late",c,std::nullopt);
    c=exact; c.offer=one; c.accepted=Byte(1); c.issued_at=47; c.arrived_at=48;
    check_reply("G2.next_cut_even_inside_deadline",c,std::nullopt);
    c=exact; c.arrived_at=47; check_reply("G2.arrival_before_issuance",c,std::nullopt);
    c=exact; c.issued_at=47; c.arrived_at=47; check_reply("G2.issued_not_admission_cut",c,std::nullopt);
    c=exact; c.result_delivered=true; check_reply("G2.after_result",c,std::nullopt);
    c=exact; c.current=false; check_reply("G2.no_current_context",c,std::nullopt);
    c=exact; c.same_offer=false; check_reply("G2.unmatched_offer",c,std::nullopt);
    c=exact; c.same_source=false; check_reply("G2.unmatched_source",c,std::nullopt);
    c=exact; c.duplicate=true; check_reply("G2.duplicate_reply",c,std::nullopt);
    c=exact; c.actually_issued=false; check_reply("G2.no_actual_issue",c,std::nullopt);
    c=exact; c.actually_received=false; check_reply("G2.no_actual_reply",c,std::nullopt);
    c=exact; c.accepted.reset(); check_reply("G2.not_admitted",c,std::nullopt);
    c=exact; c.accepted=Byte(1); check_reply("G2.wrong_admitted_lease",c,std::nullopt);
    c=exact; c.offer.eligible=false; check_reply("G2.invalid_admitted_offer",c,std::nullopt);
    c=exact; c.offer.due=48; check_reply("G2.due_equal_not_admitted",c,std::nullopt);
    c=exact; c.issued_at.reset(); check_reply("G2.unknown_issue_time",c,std::nullopt);
    c=exact; c.arrived_at.reset(); check_reply("G2.unknown_arrival_time",c,std::nullopt);
    c=exact; c.issued_at=-1; check_reply("G2.negative_issue_time",c,std::nullopt);
    c=exact; c.arrived_at=tick_max+1; check_reply("G2.invalid_arrival_domain",c,std::nullopt);
    c=exact; c.kind=Kind::absent; c.bit.reset(); check_reply("G2.absent_disposition",c,std::nullopt);
    c=exact; c.bit.reset(); check_reply("G2.value_missing_bit",c,std::nullopt);
    c=exact; c.bit=-1; check_reply("G2.value_invalid_negative",c,std::nullopt);
    c=exact; c.bit=2; check_reply("G2.value_invalid_high",c,std::nullopt);
    c=exact; c.kind=Kind::refused; check_reply("G2.refused_illegal_bit",c,std::nullopt);
    c=exact; c.kind=Kind::timeout; check_reply("G2.timeout_illegal_bit",c,std::nullopt);
    c=exact; c.kind=static_cast<Kind>(99); c.bit.reset(); check_reply("G2.invalid_disposition",c,std::nullopt);
}
} // namespace

int main() {
    try {
        std::cout << "D8 pure source-time and same-cut response admission; trusted context; no actor or fee\n";
        fixture();
        std::cout << "PASS G1 G2; no historic response, lease extension, score, or runtime authority\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
