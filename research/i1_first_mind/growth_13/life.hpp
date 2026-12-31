#pragma once
#include "carry.hpp"
#include "../growth_10/meaning.hpp"
#include "../growth_09/codec.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>

namespace gnle11 {
// Public exchange. The reply must echo THIS exact issued request, including the
// actor's own cue. No native label, seed, goal, teacher convention or score.
struct Request {
    std::uint64_t owner=0,world=0,word=0;
    int number=0,step=0,cost=0;
    std::uint64_t observation=0;
    gnle8::OwnScene scene{};
};
struct Reply {Request request{};int point=0;}; // 0 = explicit no unique point/refusal
struct Touch { // witnessed paid first hand operation, after navigation, not a teacher assertion
    bool present=false;int step=0,cost_before=0,total=0; // step is BEFORE the operation
    std::uint64_t pre=0,post=0;
    int old_hand=0,new_hand=0,old_front=0,new_front=0;
    int old_wall=0,new_wall=0,old_station=0,new_station=0;
    bool transferred=false;int id=0;
};
struct Lesson {
    Request request{};bool received=false;int point=0;
    Touch pick{};int end_step=0,end_cost=0;
    bool confirmed=false;std::uint8_t before=63,after=63;
};
struct Decision {
    int phase=0,prefix=0,step=0,cost=0,choice=0,holding=0;bool live=false,terminal=false;
    std::uint8_t mask=63;std::uint64_t observation=0;
    gnle8::OwnScene scene{};
};
struct Relocation {
    int phase=0,start_step=0,start_cost=0,end_step=0,end_cost=0,id=0;
    bool origin_seen=false,selected=false,changed=false;Point origin{},site{};
    Touch drop{};gnle8::OwnScene after{};std::uint64_t observation=0;
};

class Life {
public:
    using Ptr=std::unique_ptr<Life>;
    static constexpr std::size_t JointLimit=16*1024,OwnerLimit=64*1024;
    Life(const Life&)=delete;Life& operator=(const Life&)=delete;
    static Ptr birth(Carry&& new_world,std::uint64_t fresh_opaque_word);
    static Ptr open(const gnle7::Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
    gnle7::Bytes pack() const; // only settled stage cuts (including censored L2/L5), never a pending exchange or action
    static gnle7::Bytes inconsistent_mask_for_control(const gnle7::Bytes& valid);
    bool paused() const {return paused_;}
    void resume();
    int stage() const {return stage_;}
    std::uint64_t word() const {return word_;}
    const Carry& carry() const {return carry_;}
    const gnle8::Meaning& knowledge() const {return knowledge_;}
    int lesson_count() const {return nl_;}
    int decision_count() const {return nd_;}
    int relocation_count() const {return nr_;}
    const Lesson& lesson(int index) const;
    const Decision& decision(int index) const;
    const Relocation& relocation(int index) const;
    const Touch& held_pick() const {return held_;}
    std::size_t own_bytes() const;
    int judge(); // L0/L3 -> L1/L4; L6 records committed withdrawal decision before physical suffix
    Request ask(); // L1/L4: reserves exactly one of two opportunities; use reply OR waive, never retry
    void reply(const Reply&);
    void waive(); // teacher unavailable; can never turn an absent reply into a confirmed demonstration
    void finish_lesson(); // L1/L4 -> L2/L5; record even if censored; pending ask must be settled
    std::optional<Point> start_relocation(std::uint64_t frozen_draw); // L2/L5, one selection
    void finish_relocation(); // L2->L3 requires real process reopen before more life activity; L5->L6
    int baseline(int b) const; // ONLY before L6 judge, at the common settled physical cut, b=0..4
    void finish_choice(); // L6->L7 after own first paid Pick or justified refusal/exhaustion
    gnle8::PublicCommit begin(gnle::Action); // exact goal-blind planner action for current stage
    Paid finish(); // the only actual physical step through Life; binds before/after to the retained receipt
private:
    explicit Life(Carry&&,std::uint64_t);
    void pair() const;
    void validate_history() const;
    std::optional<gnle::Action> permitted() const;
    bool can_decide() const;
    void active() const;
    Carry carry_;
    std::uint64_t word_=0;
    int stage_=0,nl_=0,nd_=0,nr_=0;
    std::array<Lesson,2> lessons_{};
    std::array<Decision,3> decisions_{};
    std::array<Relocation,2> moves_{};
    gnle8::Meaning knowledge_{};
    bool paused_=true,reopen_=false,asked_=false,answered_=false,relocating_=false,action_=false;
    Lesson in_{};
    Relocation move_{};
    Touch held_{};
    gnle8::PublicObs old_{};
    gnle8::PublicCommit commit_{};
    int old_cost_=0;
};
} // namespace gnle11
