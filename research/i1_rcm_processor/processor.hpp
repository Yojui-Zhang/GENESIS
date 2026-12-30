// A1-S isolated abstract finite-work source. No world, learner, or I/O.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>

namespace rcm_a1 {
using Byte = std::uint8_t;

enum class Action : Byte { Hold, Start, Claim, Leave, Return };
enum class Observation : Byte { None, Tracking, Complete, Censored };
enum class Result : Byte { Rejected, Advanced };
enum class Setup : Byte { Normal, EmptyRaw, InsufficientCapacity, ZeroReserve };

struct Command {
    Action action;
    Byte cut;       // trusted supervisor's current Own cut; stale cuts rejected
    Byte quantity;  // Start/Claim exactly one, other actions zero
    Byte claim_key; // current local output authorization, distinct from activation handle
};

struct Own {
    Byte cut, reserve, stock, claim_key, obs_handle, elapsed;
    bool alive, local;
    Observation observation;
};

struct Snapshot {
    Byte cut{0}, capacity{3}, raw_n{2}, active_token{0}, active_handle{0},
         remaining{0}, output_token{0}, output_handle{0}, reserve_n{1},
         paid_n{0}, next_handle{1};
    std::array<Byte, 2> raw{{2, 3}}, reserve{{1, 0}};
    std::array<Byte, 3> paid{};
    bool alive{true}, local{true};
    Observation observation{Observation::None};
    Byte obs_handle{0}, elapsed{0};
};

// Token IDs: 1 = R, 2 = X, 3 = Y; token 4 is always body-locked.
// Work is an evaluator-side abstract property, not a sensed physical quantity.
inline constexpr Byte body_locked = 4;
inline constexpr Byte max_cuts = 16;
inline constexpr Byte unknown_stock = 255;
inline constexpr Byte throughput = 1;
inline constexpr Byte reserve_cap = 2;
inline constexpr Byte first_claim_key = 32;

class Processor {
    Snapshot s_{};

    static constexpr Byte work(Byte token) noexcept {
        return token == 2 ? 1 : token == 3 ? 2 : 0;
    }

    static Own project(const Snapshot& s) noexcept {
        const bool visible = s.alive && s.local;
        const Byte stock = visible ? Byte(s.output_token != 0) : unknown_stock;
        const Byte key = visible && stock == 1 && s.reserve_n < reserve_cap
            ? Byte(first_claim_key + s.cut) : Byte{0};
        return Own{s.cut, s.reserve_n, stock, key, s.obs_handle, s.elapsed,
                   s.alive, s.local, s.observation};
    }

    static bool admitted(const Snapshot& s, const Command& c) noexcept {
        if (!s.alive || s.cut >= max_cuts || c.cut != s.cut) return false;
        switch (c.action) {
        case Action::Hold:
            return c.quantity == 0 && c.claim_key == 0;
        case Action::Leave:
            return s.local && c.quantity == 0 && c.claim_key == 0;
        case Action::Return:
            return !s.local && c.quantity == 0 && c.claim_key == 0;
        case Action::Start:
            return s.local && c.quantity == 1 && c.claim_key == 0 &&
                   s.active_token == 0 && s.output_token == 0 &&
                   s.raw_n > 0 && work(s.raw[0]) > 0 &&
                   s.capacity >= work(s.raw[0]) && s.next_handle <= 2;
        case Action::Claim: {
            const Byte key = project(s).claim_key;
            return c.quantity == 1 && key != 0 && c.claim_key == key;
        }
        }
        return false;
    }

public:
    explicit Processor(Setup setup = Setup::Normal) noexcept {
        switch (setup) {
        case Setup::Normal:
            break;
        case Setup::EmptyRaw:
            // Controlled abstract mount: X/Y already in inert sink.
            s_.raw = {{0, 0}}; s_.raw_n = 0;
            s_.paid = {{2, 3, 0}}; s_.paid_n = 2;
            break;
        case Setup::InsufficientCapacity:
            s_.raw = {{3, 2}}; s_.capacity = 1; // Y requires two units
            break;
        case Setup::ZeroReserve:
            // Controlled abstract mount: R in inert sink.
            s_.reserve = {{0, 0}}; s_.reserve_n = 0;
            s_.paid = {{1, 0, 0}}; s_.paid_n = 1;
            break;
        }
    }

    Own own() const noexcept { return project(s_); }
    Snapshot snapshot() const noexcept { return s_; } // independent supervisor only

    Result step(Command command) noexcept {
        if (!admitted(s_, command)) return Result::Rejected;
        Snapshot n = s_; // atomically publish an admitted abstract cut only
        ++n.cut;
        if (command.action == Action::Leave) n.local = false;
        if (command.action == Action::Return) n.local = true;

        // 1. OLD reserve due. Paying the last token is not terminal.
        if (n.cut % 4 == 0) {
            if (n.reserve_n == 0) {
                n.alive = false;
            } else {
                n.paid[n.paid_n++] = n.reserve[0];
                n.reserve[0] = n.reserve[1]; n.reserve[1] = 0;
                --n.reserve_n;
            }
        }

        // 2. Only an OLD available output may be claimed, after the due.
        // A same-cut terminal suppresses even a previously admitted claim.
        if (command.action == Action::Claim && n.alive) {
            n.reserve[n.reserve_n++] = s_.output_token;
            n.output_token = 0;
            n.output_handle = 0;
        }

        // Lose observation at the first unqualified cut, including departure
        // or terminal. Preserve exactly the last verified elapsed exposure.
        if (n.observation == Observation::Tracking && (!n.local || !n.alive))
            n.observation = Observation::Censored;

        // 3. OLD active work progresses independently of local observation.
        // Never use a newly admitted activation for work on this cut.
        if (s_.active_token != 0) {
            const Byte u = std::min({s_.remaining, throughput, s_.capacity});
            n.remaining = Byte(s_.remaining - u);
            n.capacity = Byte(s_.capacity - u);
            if (n.observation == Observation::Tracking) ++n.elapsed;
            if (n.remaining == 0) {
                n.output_token = s_.active_token;
                n.output_handle = s_.active_handle;
                n.active_token = 0;
                n.active_handle = 0;
                if (n.observation == Observation::Tracking)
                    n.observation = Observation::Complete;
            }
        }

        // 4. A fresh local activation locks exactly one actual raw FIFO
        // token. Capacity is not replenished or debited until real work.
        if (command.action == Action::Start && n.alive) {
            const Byte token = n.raw[0];
            n.raw[0] = n.raw[1]; n.raw[1] = 0; --n.raw_n;
            n.active_token = token;
            n.active_handle = n.next_handle++;
            n.remaining = work(token);
            n.obs_handle = n.active_handle;
            n.elapsed = 0;
            n.observation = Observation::Tracking;
        }

        s_ = n;
        return Result::Advanced;
    }
};
} // namespace rcm_a1
