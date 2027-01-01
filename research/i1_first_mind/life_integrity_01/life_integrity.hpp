#pragma once
#include "../growth_23/eval_io21.hpp"
#include "../growth_23/guided_life.hpp"
#include "partial_private.hpp"
#include <cstddef>
#include <memory>
#include <stdexcept>
#include <utility>
#include <variant>

// Read-only view over an ORIGINAL pre-window GMGLIFE1. One native PaidBody;
// never copy a world, rebuild a life from a seed, or use movement to reload.
// A refusal is not a completed skill. There is no method to clear it, issue a
// motor, teach, advance the clock, or promote either arm of the inspection.
namespace life_integrity {
class Life {
    using B=gnle21::PaidBody;
    using G=gnle21::Guided;
    using Bytes=gnle7::Bytes;
    using Store=std::variant<std::unique_ptr<G>,PartialGuide>;
    B paid_;
    Store private_;
    int stage_;

    Life(B&& b,G&& g,int stage)
        :paid_(std::move(b)),private_(std::in_place_index<0>,std::make_unique<G>(std::move(g))),stage_(stage){}
    Life(B&& b,PartialGuide&& g,int stage)
        :paid_(std::move(b)),private_(std::in_place_index<1>,std::move(g)),stage_(stage){}
    static void require(bool ok,const char* reason){
        if(!ok)throw std::invalid_argument(reason);
    }
    void exact(const Bytes& input)const{
        require(added_state_bytes()<=512 && private_bytes()<=65536,"life recovery state budget");
        require(save()==input,"noncanonical life joint on reopen");
    }

public:
    Life(const Life&)=delete;
    Life& operator=(const Life&)=delete;
    Life(Life&&)=default;
    Life& operator=(Life&&)=delete;

    bool paused()const noexcept{return private_.index()==1;}
    const char* status()const noexcept{return paused()?"RESTORED_PAUSED_OR_STRANDED":"RESTORED_COMPLETE";}
    const B& body()const noexcept{return paid_;}
    const PartialGuide* partial()const noexcept{return std::get_if<1>(&private_);}
    const G* completed()const noexcept{
        const auto* holder=std::get_if<0>(&private_);
        return holder?holder->get():nullptr;
    }
    // Includes the single owning guide allocation, or the paused guide's one
    // retained original GGD1 allocation, not both. The old charged baseline is
    // the original paid actor + sizeof(Guided); temporary I/O is not actor RAM.
    std::size_t private_bytes()const noexcept{
        const auto* p=partial();
        return B::ActorBudget+(sizeof(Life)-sizeof(B))+
               (p?p->retained_capacity_bytes():sizeof(G));
    }
    std::size_t added_state_bytes()const noexcept{
        const auto n=private_bytes(),old=B::ActorBudget+sizeof(G);
        return n>old?n-old:0;
    }
    Bytes save()const{
        Bytes guide;
        if(const auto* p=partial())guide=p->save(paid_);
        else if(const auto* g=completed())guide=g->save(paid_);
        else throw std::logic_error("missing restored life state");
        require(!guide.empty(),"missing restored private evidence");
        return eval21::pack(int(paid_.body().owner()),stage_,-1,{paid_.save(),std::move(guide)});
    }
    static Life restore(const Bytes& input,int id,int stage,int arm=-1){
        require(id>0 && id<=16 && (stage==1||stage==2) && arm==-1,"unsupported GNLE21 life cut");
        auto wire=eval21::unpack(input,id,stage,arm);
        auto b=B::restore(wire.body,static_cast<std::uint64_t>(id),eval21::wid(id));
        // Pre-window P1/P2 only. The original body validates its guard against
        // the actual settled world, native actor, identity and resource ledger.
        require(b.guiding()&&b.prefix_closed()&&b.prefix_ok()&&!b.window().opened&&
                !b.window_finished(),"not an eligible settled guide cut");
        if(stage==1&&b.blocked()){
            require(b.body().guard_for_recorder()==1&&!b.guide_physical_complete(),
                    "partial cut not stopped by native resource guard");
            auto p=PartialGuide::restore(wire.guide,b);
            require(!p.usable()&&!p.nodes()&&!p.place_count()&&p.skill_count()==unsigned(b.body().step()),
                    "partial evidence contradicts physical life or implies completed learning");
            Life out(std::move(b),std::move(p),stage);out.exact(input);return out;
        }
        // No fallback for a malformed completed or post-naming cut.
        // Keep the original frozen-semantic admission (including strict
        // Learner::restore and Skill::restore) intact and compare its wire.
        auto g=G::restore(wire.guide,b);
        require(!b.blocked()&&b.body().guard_for_recorder()==0&&b.guide_physical_complete()&&
                g.guided()&&g.guide_completed()&&g.place_count()==(stage==1?0u:2u),
                "completed guide/phase contradicts its paid body or naming stage");
        Life out(std::move(b),std::move(g),stage);out.exact(input);return out;
    }
};
static_assert(sizeof(Life)<=sizeof(gnle21::PaidBody)+512,"new life envelope overhead");
} // namespace life_integrity
