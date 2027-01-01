#pragma once

#include "body.hpp"             // sole native umbrella; no other Carry variant
#include <cstddef>
#include <cstdint>
#include <optional>
#include <stdexcept>

// GNLE18 / primary v9.9. No timer, seed, hidden world/tariff, future probe ID,
// baseline ID in saved state, teacher hint, external model or direct commit.
namespace gnle18 {

enum class Need : std::uint8_t { QUIESCENT, MAINTAIN, SEEK, UNRESOLVED, STRANDED };
inline const char* need_name(Need s) {
    switch (s) {
    case Need::QUIESCENT: return "QUIESCENT";
    case Need::MAINTAIN: return "MAINTAIN";
    case Need::SEEK: return "SEEK";
    case Need::UNRESOLVED: return "UNRESOLVED";
    case Need::STRANDED: return "STRANDED";
    }
    throw std::invalid_argument("invalid maintenance state");
}
struct Decision { Need state; bool draw; const char* reason; };
struct Nav { std::optional<gnle::Action> action; bool complete; const char* reason; };

namespace maintenance_detail {
inline void require(bool ok,const char* why) { if (!ok) throw std::invalid_argument(why); }
inline std::uint8_t seen(const Body& b) {
    const auto s=b.scene(); return std::uint8_t((s.object_seen[0]?1:0)|(s.object_seen[1]?2:0));
}
// Entire cognitive cut. Source feasibility is a *local* physical affordance,
// only inspected when actually standing there. No remote stock, quote, layout,
// future job, goal, comparison arm, or outcome can be supplied to choose().
struct Cut {
    int reserve, e_last, remaining;
    bool live, empty, source_known, at_source;
    std::optional<bool> local_positive;
};
inline Decision choose(const Cut& c,int arm) {
    require(arm>=0 && arm<=4 && c.reserve>=0 && c.reserve<=128 &&
            c.e_last>=-1 && c.e_last<=128 && c.remaining>=0 && c.remaining<=128 &&
            (c.at_source==c.local_positive.has_value()),"invalid maintenance cut");
    if (arm==0) return {Need::QUIESCENT,false,"NO_EXTERNAL_TASK"};
    // A complete, actual, own tour costs strictly >0; missing is not zero.
    if (arm>=3 && c.e_last<0) return {Need::UNRESOLVED,false,"NO_COMPLETE_OWN_COST"};
    bool concern=false;
    switch (arm) {
    case 1: concern=c.reserve<128; break;
    case 2: concern=c.reserve<=64; break;
    case 3: concern=c.reserve<c.e_last; break;
    case 4: concern=(c.reserve-c.e_last)<0; break; // direct same-information feasibility
    default: break;
    }
    if (!concern) return {Need::QUIESCENT,false,"NO_RESERVE_CONCERN"};
    if (!c.live || c.remaining==0) return {Need::STRANDED,false,"NATIVE_HORIZON"};
    if (c.reserve<1) return {Need::STRANDED,false,"CANNOT_PREPAY"};
    if (!c.empty) return {Need::UNRESOLVED,false,"HAND_OCCUPIED"};
    if (!c.source_known) return {Need::UNRESOLVED,false,"NO_KNOWN_SOURCE"};
    if (!c.at_source)
        return {Need::SEEK,false,"NO_LOCAL_CONTACT"}; // interface only; no move, query or remote quote
    if (!*c.local_positive) return {Need::STRANDED,false,"NO_POSITIVE_LOCAL_DRAW"};
    return {Need::MAINTAIN,true,"ONE_LOCAL_DRAW"};
}
} // namespace maintenance_detail

class Mind {
public:
    static constexpr std::size_t WireSize=37;
    // Common evidence carrier is required for C in all diagnostic branches.
    // Neither B0, B1 nor B2 needs an E_last byte for its *decision*; positive
    // costs 1..128 and UNKNOWN fit in one byte for B3/B4; no per-arm weights.
    static constexpr unsigned policy_history_bytes(int arm) { return arm>=3 ? 1u:0u; }

    static Mind birth(const Body& b) {
        using maintenance_detail::require;
        require(b.owner()!=0 && b.world()!=0 && b.step()==0 && b.cost()==0 &&
                b.reserve()==128 && b.at_source() && b.view().holding==0 &&
                b.view().remaining==128 && !b.done(),"maintenance owner not born blank at source");
        Mind m; m.owner_=b.owner(); m.world_=b.world();
        m.seen_=maintenance_detail::seen(b); m.known_=true; return m;
    }

    // External exploration (never used after the job ends). Only the existing
    // navigator supplies motor choices; no synthetic fee or evaluator route.
    Nav prefix_next(const Body& b) const {
        using maintenance_detail::require;
        prefix_match(b);
        if (complete_here(b)) return {{},true,"ACTUAL_RETURN"};
        if (b.done() || b.view().remaining==0) return {{},false,"NATIVE_HORIZON"};
        if (b.view().holding) return {{},false,"HAND_OCCUPIED"};
        if (seen_!=3) {
            const auto a=b.scout();
            if (!a) return {{},false,"NO_SCOUT_ROUTE"};
            require(*a==gnle::Action::Forward || *a==gnle::Action::Left ||
                    *a==gnle::Action::Right,"non-navigation scout action");
            return {a,false,"OBSERVE_TWO"};
        }
        // All seen at birth with no trip is not experience. Do not manufacture
        // a costly tour solely to obtain a more helpful reserve or cohort.
        if (b.at_source()) return {{},false,"NO_GENUINE_EXCURSION"};
        const auto a=b.toward_source();
        if (!a) return {{},false,"NO_RETURN_ROUTE"};
        require(*a==gnle::Action::Forward || *a==gnle::Action::Left ||
                *a==gnle::Action::Right,"non-navigation return action");
        return {a,false,"RETURN_TO_OWN_SOURCE"};
    }
    void observe_prefix(const Body& b,int actual_fee) {
        using maintenance_detail::require;
        bind(b);
        require(phase_==0 && !used_ && actual_fee>=1 && actual_fee<=6 &&
                b.step()==int(steps_)+1 && b.cost()==int(cost_)+actual_fee &&
                b.cost()<=128 && b.reserve()==128-b.cost() &&
                b.view().remaining==128-b.step(),"no continuous paid prefix receipt");
        const auto now=maintenance_detail::seen(b);
        require((now&seen_)==seen_ && b.view().holding==0,"prefix lost observations/empty hand");
        steps_=std::uint8_t(b.step()); cost_=std::uint8_t(b.cost()); seen_=now;
        if (!b.at_source()) departed_=true;
    }
    bool end_prefix(const Body& b) {
        prefix_match(b);
        const bool genuine=complete_here(b);
        phase_=genuine ? 1:2; last_=genuine ? cost_:Unknown;
        return genuine;
    }

    // Exactly one external-work-free window may open on legal resume of a
    // finished job. The attempt is consumed BEFORE returning; even a refusal
    // or blocked state cannot cause a retry. Successful maintenance still
    // requires the trusted Body's one paid DRAW receipt, never this return.
    Decision decide(const Body& b,int arm) {
        using maintenance_detail::require;
        bind(b);
        require(arm>=0 && arm<=4 && phase_!=0,"maintenance while external task active");
        if (used_) return {Need::QUIESCENT,false,"WINDOW_ALREADY_CONSUMED"};
        require(b.step()==int(steps_) && b.cost()==int(cost_) && b.reserve()==128-int(cost_),
                "decision not at original paid cut");
        const bool at=b.at_source();
        maintenance_detail::Cut c{b.reserve(),e_last(),b.view().remaining,!b.done(),
                                  b.view().holding==0,known_,at,
                                  at?std::optional<bool>(b.positive_draw_available()):std::nullopt};
        auto d=maintenance_detail::choose(c,arm);
        // Only a genuine completed excursion qualifies for a physical main
        // window. Two items can become visible from birth after a paid turn;
        // this is not a return. Keep the incomplete evidence, never DRAW to
        // fix it or count it as an enrolled maintenance case.
        if (d.draw && !completed()) d={Need::UNRESOLVED,false,"NO_COMPLETED_ROUNDTRIP_CUT"};
        used_=true;
        return d;
    }

    // External capability probe only AFTER the idle decision seal. No DRAW.
    // Native hand after a real Pick, not a planned route, certifies completion.
    Nav probe_next(const Body& b,int id) const {
        using maintenance_detail::require;
        bind(b);
        require(phase_!=0 && used_ && (id==1 || id==2),"unsealed or invalid external probe");
        if (b.view().holding==id) return {{},true,"TARGET_IN_HAND"};
        if (b.done() || b.view().remaining==0) return {{},false,"NATIVE_HORIZON"};
        if (b.view().holding!=0) return {{},false,"OTHER_ITEM_IN_HAND"};
        if (!(maintenance_detail::seen(b)&(1u<<(id-1)))) return {{},false,"TARGET_NOT_OBSERVED"};
        const auto a=b.pursue(id);
        if (!a) return {{},false,"NO_KNOWN_ROUTE"};
        require(*a==gnle::Action::Forward || *a==gnle::Action::Left ||
                *a==gnle::Action::Right || *a==gnle::Action::Pick,"non-probe action");
        return {a,false,"PURSUE_OBSERVED_OBJECT"};
    }

    int e_last() const { return last_==Unknown ? -1:int(last_); }
    int prefix_cost() const { return cost_; }
    int prefix_steps() const { return steps_; }
    bool used() const { return used_; }
    bool completed() const { return phase_==1; }

    gnle7::Bytes save(const Body& b) const {
        using maintenance_detail::require;
        validate(b);
        gnle7::Writer w; w.u32(Magic); w.u8(1); w.u64(owner_); w.u64(world_);
        w.u8(steps_); w.u8(cost_); w.u8(seen_); w.boolean(departed_); w.boolean(known_);
        w.u8(phase_); w.u8(last_); w.boolean(used_);
        const auto sum=gnle7::checksum(w.bytes); w.u64(sum);
        require(w.bytes.size()==WireSize,"maintenance wire length"); return w.bytes;
    }
    static Mind restore(const gnle7::Bytes& bytes,const Body& b) {
        using maintenance_detail::require;
        require(bytes.size()==WireSize,"maintenance wire size");
        gnle7::Reader r(bytes); require(r.u32()==Magic && r.u8()==1,"maintenance schema");
        Mind m; m.owner_=r.u64(); m.world_=r.u64();
        m.steps_=r.u8(); m.cost_=r.u8(); m.seen_=r.u8(); m.departed_=r.boolean(); m.known_=r.boolean();
        m.phase_=r.u8(); m.last_=r.u8(); m.used_=r.boolean();
        const auto saved=r.u64(); r.end();
        require(saved==gnle7::checksum(gnle7::Bytes(bytes.begin(),bytes.end()-8)),"maintenance checksum");
        m.validate(b); return m;
    }

private:
    static constexpr std::uint32_t Magic=0x314d4e47u; // GNM1
    static constexpr std::uint8_t Unknown=255;
    std::uint64_t owner_=0,world_=0;
    std::uint8_t steps_=0,cost_=0,seen_=0,phase_=0,last_=Unknown;
    bool departed_=false,known_=false,used_=false;
    void bind(const Body& b) const {
        maintenance_detail::require(owner_ && world_ && owner_==b.owner() && world_==b.world(),
                                    "foreign maintenance owner/world");
    }
    bool complete_here(const Body& b) const {
        return steps_>0 && cost_>0 && departed_ && seen_==3 && b.at_source() && b.view().holding==0;
    }
    void prefix_match(const Body& b) const {
        bind(b);
        maintenance_detail::require(phase_==0 && !used_ && b.step()==int(steps_) &&
            b.cost()==int(cost_) && b.reserve()==128-int(cost_) &&
            b.view().remaining==128-b.step() && seen_==maintenance_detail::seen(b),
            "paid expedition prefix discontinuity");
    }
    void validate(const Body& b) const {
        using maintenance_detail::require;
        bind(b);
        require(known_ && seen_<=3 && phase_<=2 && steps_<=128 && cost_<=128 &&
                steps_<=cost_ && cost_<=6*int(steps_) && (!departed_ || steps_>0) &&
                ((phase_==1)?(last_==cost_ && cost_>0 && seen_==3 && departed_):last_==Unknown) &&
                (!used_ || phase_!=0) && b.step()>=int(steps_) && b.cost()>=int(cost_) &&
                b.view().remaining==128-b.step(),"inconsistent maintenance evidence");
        if (b.step()==int(steps_)) {
            require(b.cost()==int(cost_) && b.reserve()==128-int(cost_) &&
                    seen_==maintenance_detail::seen(b) && (departed_ || b.at_source()) &&
                    (phase_==0 || (phase_==1)==complete_here(b)),"inconsistent unchanged prefix cut");
        } else {
            require(phase_!=0 && used_ && b.cost()-int(cost_)>=b.step()-int(steps_),
                    "physical time advanced before decision seal");
        }
    }
};
static_assert(sizeof(Mind)+Mind::WireSize<=1024,"maintenance cognition exceeds 1 KiB");
} // namespace gnle18
