#pragma once
#include "../growth_19/life.hpp"
#include <array>
#include <string>
#include <cstdint>

namespace guided01 {
using U=std::uint64_t; using Bytes=gnle7::Bytes; using Hooks=gnle12::Hooks;
class Session {
public:
    static Session birth(const std::string& display,std::uint32_t terrain_seed,U owner,U world);
    static Session load(const Bytes&,const std::string& expected_display,U expected_owner=0,U expected_world=0);
    Bytes save() const;
    std::string explore(unsigned maxsteps,const Hooks& sink={});
    std::string guide(int first_id,const Hooks& sink={});
    std::string teach(int candidate_0_or_1,const std::string&);
    std::string deliver(int object,const std::string& exact_label);
    std::string run(unsigned maxsteps,const Hooks& sink={});
    std::string pause(); std::string resume();
    const gnle17::Individual& individual()const noexcept{return life_;}
    const std::string& name()const noexcept{return name_;}
    const std::array<std::string,2>& labels()const noexcept{return labels_;}
    std::optional<gnle17::Candidates> candidates()const{return pair_;}
    bool guided()const noexcept{return learn_ok();}
    bool paused()const noexcept{return paused_;}
    int guided_object()const noexcept{return first_;}
    int current_object()const noexcept{return active_.object;}
    int current_code()const noexcept{return active_.code;}
    int last_object()const noexcept{return last_.object;}
    int last_code()const noexcept{return last_.code;}
    int last_result()const noexcept{return result_;}
    std::size_t extra_bytes()const;
    std::string why()const;
private:
    struct Job {int object=0,code=0,begin=0,cost=0;};
    gnle17::Individual life_;
    std::string name_; std::array<std::string,2> labels_{};
    std::optional<gnle17::Candidates> pair_;
    int first_=0; bool paused_=false;
    Job active_{},last_{}; int result_=0,end_=0,endcost_=0;
    explicit Session(gnle17::Individual p,const std::string& n):life_(std::move(p)),name_(n){}
    bool learn_ok()const noexcept{return life_.hand.frozen()&&life_.skill.frozen()&&life_.skill.nodes()>0;}
    void form_pair();
    void validate()const;
};
} // namespace guided01

