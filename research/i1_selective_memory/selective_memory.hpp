#pragma once
#include "../i1_native_recall/memory.hpp"
#include <array>
#include <cassert>
#include <cstddef>
#include <optional>

namespace genesis_nc {

// One caller-owned decision record. Omitted handles indicate no such
// event/decision. No discarded event fields are stored in this result.
struct RetentionResult {
    bool accepted{}, selection_called{}, valid_selection{};
    std::optional<Tick> evictee_tick{}, proposed_drop{}, dropped_tick{};
    std::size_t older_candidates{}, recent_count{}, retained_count{};
};

class SelectiveMemory;

// Ephemeral, read-only candidate view: at most three older original Own
// events plus four current recent events, chronological and unique. Only
// older_at() handles are eligible for dropping. Do not retain this view.
class RetentionPool {
    const Memory<4>& recent_;
    const std::array<OwnEvent,3>& older_;
    std::size_t count_;
    bool lost_;
    RetentionPool(const Memory<4>& recent,const std::array<OwnEvent,3>& older,
                  std::size_t count,bool lost) noexcept
        : recent_(recent),older_(older),count_(count),lost_(lost) {}
    friend class SelectiveMemory;
public:
    RetentionPool(const RetentionPool&)=delete;
    RetentionPool& operator=(const RetentionPool&)=delete;
    OwnerId owner() const noexcept { return recent_.owner(); }
    std::size_t size() const noexcept { return count_+recent_.size(); }
    bool closed() const noexcept { return recent_.closed(); }
    bool evicted() const noexcept { return lost_; }
    std::size_t older_size() const noexcept { return count_; }
    const OwnEvent& older_at(std::size_t i) const noexcept {
        assert(i<count_);return older_[i];
    }
    const OwnEvent& at(std::size_t i) const noexcept {
        assert(i<size());return i<count_?older_[i]:recent_.at(i-count_);
    }
};

class SelectiveMemory {
    Memory<4> recent_;
    std::array<OwnEvent,2> retained_{};
    std::uint8_t retained_count_{};
    bool lost_{};

    RetentionResult finish(RetentionResult r) const noexcept {
        r.recent_count=recent_.size();
        r.retained_count=retained_count_;
        return r;
    }

public:
    explicit SelectiveMemory(OwnerId owner) noexcept : recent_(owner) {}
    OwnerId owner() const noexcept { return recent_.owner(); }
    std::size_t size() const noexcept { return retained_count_+recent_.size(); }
    bool closed() const noexcept { return recent_.closed(); }
    // Actual loss from the combined retained view, not merely movement
    // out of the four-event recent component.
    bool evicted() const noexcept { return lost_; }
    std::size_t recent_size() const noexcept { return recent_.size(); }
    const OwnEvent& recent_at(std::size_t i) const noexcept { return recent_.at(i); }
    std::size_t retained_size() const noexcept { return retained_count_; }
    const OwnEvent& retained_at(std::size_t i) const noexcept {
        assert(i<retained_count_);return retained_[i];
    }
    const OwnEvent& at(std::size_t i) const noexcept {
        assert(i<size());return i<retained_count_?retained_[i]:recent_.at(i-retained_count_);
    }

    // The selector returns an optional exact source_tick to discard from
    // the eligible older candidates, only when their count would exceed 2.
    // It sees a transient local view, no source file/future events/labels.
    template<class Selector>
    RetentionResult append(OwnerId owner,const OwnEvent& event,Selector&& selector) noexcept {
        RetentionResult r{};
        std::optional<OwnEvent> displaced;
        if (recent_.size()==4) displaced=recent_.at(0);
        // The unchanged original Memory enforces own source chronology,
        // receipt validity and terminal closure. Invalid arrivals change nothing.
        if (!recent_.append(owner,event)) return finish(r);
        r.accepted=true;
        if (!displaced) return finish(r);
        r.evictee_tick=displaced->source_tick;
        r.older_candidates=retained_count_+1;
        if (closed()) {
            // No new selective retention choice after terminal. Keep prior
            // selected slots, discard only the newly displaced recent event.
            r.dropped_tick=displaced->source_tick;
            lost_=true;
            return finish(r);
        }
        if (retained_count_<retained_.size()) {
            retained_[retained_count_++]=*displaced;
            return finish(r);
        }
        const std::array<OwnEvent,3> candidates{{retained_[0],retained_[1],*displaced}};
        const RetentionPool pool(recent_,candidates,candidates.size(),lost_);
        r.selection_called=true;
        r.proposed_drop=selector(pool);
        // Failed/absent/suspicious handle: retain both already admitted old
        // slots and discard the just displaced event, not a fabricated fact.
        std::size_t drop=2;
        if (r.proposed_drop)
            for (std::size_t i=0;i<candidates.size();++i)
                if (candidates[i].source_tick==*r.proposed_drop) {
                    drop=i;
                    r.valid_selection=true;
                    break;
                }
        r.dropped_tick=candidates[drop].source_tick;
        if (r.valid_selection) {
            std::size_t j=0;
            for (std::size_t i=0;i<candidates.size();++i)
                if (i!=drop) retained_[j++]=candidates[i];
        }
        lost_=true;
        return finish(r);
    }
};

// Deterministic contiguous raw FIFO comparator, using exactly the same
// unmodified Memory<4> admission as SelectiveMemory. K is older raw slots,
// no padded/fake extended lifetimes; total horizon at most 16 actual events.
template<std::size_t K>
class FifoMemory {
    static_assert(K>=2 && K<=12,"NC09 raw FIFO horizon 6..16");
    Memory<4> recent_;
    std::array<OwnEvent,K> older_{};
    std::uint8_t count_{};
    bool lost_{};

    RetentionResult finish(RetentionResult r) const noexcept {
        r.recent_count=recent_.size();
        r.retained_count=count_;
        return r;
    }

public:
    explicit FifoMemory(OwnerId owner) noexcept : recent_(owner) {}
    OwnerId owner() const noexcept { return recent_.owner(); }
    std::size_t size() const noexcept { return count_+recent_.size(); }
    bool closed() const noexcept { return recent_.closed(); }
    bool evicted() const noexcept { return lost_; }
    std::size_t recent_size() const noexcept { return recent_.size(); }
    const OwnEvent& recent_at(std::size_t i) const noexcept { return recent_.at(i); }
    std::size_t retained_size() const noexcept { return count_; }
    const OwnEvent& retained_at(std::size_t i) const noexcept {
        assert(i<count_);return older_[i];
    }
    const OwnEvent& at(std::size_t i) const noexcept {
        assert(i<size());return i<count_?older_[i]:recent_.at(i-count_);
    }

    RetentionResult append(OwnerId owner,const OwnEvent& event) noexcept {
        RetentionResult r{};
        std::optional<OwnEvent> displaced;
        if (recent_.size()==4) displaced=recent_.at(0);
        if (!recent_.append(owner,event)) return finish(r);
        r.accepted=true;
        if (!displaced) return finish(r);
        r.evictee_tick=displaced->source_tick;
        r.older_candidates=count_+1;
        if (count_<K) older_[count_++]=*displaced;
        else {
            // Fixed oldest discard (also at terminal), never an adaptive
            // selection or new authority. The actual latest K+4 are retained.
            r.dropped_tick=older_[0].source_tick;
            for (std::size_t i=1;i<K;++i) older_[i-1]=older_[i];
            older_[K-1]=*displaced;
            lost_=true;
        }
        return finish(r);
    }
};
using Fifo6=FifoMemory<2>;

} // namespace genesis_nc
