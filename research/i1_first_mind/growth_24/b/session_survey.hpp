#pragma once
#include "../../growth_23/guided_life.hpp"
#include "../../life_integrity_01/partial_private.hpp"
#include "survey.hpp"
#include <array>
#include <functional>
#include <memory>
#include <string>
#include <cstdint>
#include <utility>

namespace gnle22b {
using U=std::uint64_t;
using Bytes=gnle7::Bytes;
using ReceiptSink=std::function<void(const gnle21::Paid&,const gnle21::PaidBody&,const char*)>;
class Session {
    using B=gnle21::PaidBody;using G=gnle21::Guided;
    using P=life_integrity::PartialGuide;
    enum class Stage:std::uint8_t {Blank,Explored,Guided,HalfNamed,Ready,Final,Stranded,Failed};
    B paid_;
    std::unique_ptr<G> guide_;
    std::unique_ptr<P> partial_;
    std::string display_;
    std::array<std::string,2> labels_{};
    U seed_=0;
    bool automatic_=false,paused_=false,maintenance_=false,job_=false;
    Stage stage_=Stage::Blank;
    unsigned attempts_=0,resources_=0,blocked_=0,other_=0;
    std::uint8_t decision_code_=0;
    gnle19::Estimate decision_{}; // actual frozen pre-window bounds only
    SurveyOutcome survey_{};
    bool opened_ready_=false,survey_active_=false; // ephemeral lease admission; never create on birth
    Session(B&&,const std::string&,U,bool);
    void count(const gnle21::Paid&,const char*,const ReceiptSink&);
    void maintain(const ReceiptSink&);
    void validate()const;
    void check_budget()const;
    bool saveable()const;
    Bytes save_product()const; // exact old GLP1 envelope, inner only
    static Session load_product(const Bytes&,const std::string&,U,U);
    void validate_survey()const;
    static constexpr U mix(U);
    U rank(U)const;
public:
    Session(Session&&)=default;
    Session(const Session&)=delete;
    Session& operator=(const Session&)=delete;
    Session& operator=(Session&&)=delete;
    static Session birth(const std::string& display,U seed,U owner,U world,bool automatic=false);
    static Session load(const Bytes&,const std::string& expected_display,U expected_owner=0,U expected_world=0);
    Bytes save()const;
    std::string explore(const ReceiptSink& sink={});
    std::string guide(int object,const ReceiptSink& sink={});
    std::string teach(int slot,const std::string& label,const ReceiptSink& sink={});
    std::string work(int object,const std::string& label,const ReceiptSink& sink={});
    SurveyOutcome survey(int arm,const Predictor&,const ReceiptSink& sink={},const SurveyDecisionSink& decisions={});
    bool survey_used()const noexcept{return survey_.used;}
    std::size_t survey_manager_bytes()const noexcept{return sizeof(SurveyOutcome)+survey_.reason.capacity()+1+2*sizeof(bool);}
    const SurveyOutcome& survey_outcome()const noexcept{return survey_;}
    std::string pause();
    std::string resume();
    const B& paid()const noexcept{return paid_;}
    const gnle18::Body& body()const noexcept{return paid_.body();}
    const std::string& name()const noexcept{return display_;}
    const std::array<std::string,2>& labels()const noexcept{return labels_;}
    std::optional<gnle17::Candidates> candidates()const{return guide_?guide_->pair():std::nullopt;}
    bool guided()const noexcept{return guide_&&!stranded()&&guide_->guided();}
    bool paused()const noexcept{return paused_;}
    bool automatic()const noexcept{return automatic_;}
    bool stranded()const noexcept{return stage_==Stage::Stranded;}
    std::string stage()const;
    std::string why()const;
    int guided_object()const;
    unsigned hand_count()const;
    unsigned skill_count()const;
    unsigned nodes()const;
    unsigned place_count()const;
    unsigned resource_denials()const noexcept{return resources_;}
    unsigned blocked_denials()const noexcept{return blocked_;}
    unsigned other_denials()const noexcept{return other_;}
    unsigned attempts()const noexcept{return attempts_;}
    bool maintenance_requested()const noexcept{return maintenance_;}
    const char* decision_reason()const;
    const gnle19::Estimate& decision_estimate()const noexcept{return decision_;}
    int decision_remaining()const noexcept{return paid_.window().opened?128-paid_.window().cut_step:-1;}
    int maintenance_pre_r()const noexcept{return paid_.window().opened?paid_.window().cut_r:-1;}
    int maintenance_pre_s()const noexcept{return paid_.window().opened?64:-1;}
    int maintenance_post_r()const noexcept{return paid_.window().opened?paid_.window().cut_r+paid_.window().net():-1;}
    int maintenance_post_s()const noexcept{return paid_.window().opened?64-paid_.window().q:-1;}
    bool job_issued()const noexcept{return job_;}
    bool work_success()const noexcept{return job_&&guide_&&guide_->named_success();}
    Bytes hand_bytes()const;
    Bytes skill_bytes()const;
    Bytes place_bytes()const;
    std::size_t private_bytes()const;
    std::size_t extra_bytes()const;
};
} // namespace gnle22b
