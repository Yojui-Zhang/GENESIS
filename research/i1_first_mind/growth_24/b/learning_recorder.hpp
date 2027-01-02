#pragma once
#include "learner.hpp"
#include "../a2/recorder.hpp"

// Synchronous research-only observer. A2 old authority executes every actual
// movement. Commit both next-forward forecasts at the current settled public
// state before that physical transaction. Actual geometry and forecasts are
// never input to the old scout or guide controller.
namespace gnle22b {
class LearningRecorder {
    using Snapshot=gnle22a2::record_detail::Snapshot;
    enum class Phase {Blank,Scout,Guide,Sealed};
    gnle22a2::Recorder actual_;
    std::ostream& out_;
    Predictor live_,scout_frozen_;
    Phase phase_=Phase::Blank;
    Snapshot previous_{};
    gnle22::GainBound pre_bound_{};
    std::uint64_t owner_=0,world_=0;
    unsigned receipts_=0,serial_=0,pending_=0;
    std::size_t bytes_=0;
    static void need(bool b,const char*c){if(!b)throw std::runtime_error(c);}
    const char* phase()const{
        switch(phase_){
        case Phase::Scout:return "SCOUT";case Phase::Guide:return "GUIDE";
        case Phase::Sealed:return "SEALED";case Phase::Blank:return "BLANK";
        }
        throw std::runtime_error("unknown learner phase");
    }
    static void hex(std::ostream& o,const Predictor& p){
        static constexpr char digits[]="0123456789abcdef";o<<'"';
        for(auto v:p.save())o<<digits[v>>4]<<digits[v&15];
        o<<'"';
    }
    static void fraction(std::ostream& o,Fraction f){o<<'['<<f.numerator<<','<<f.denominator<<']';}
    void emit(const std::ostringstream& row){
        const auto text=row.str();
        need(text.size()+1<=4096&&bytes_+text.size()+1<=512u*1024,"bounded forecast output");
        out_<<text<<'\n'<<std::flush;
        need(bool(out_),"forecast write failure");bytes_+=text.size()+1;
    }
    void head(std::ostream& o,const char* t){
        o<<"{\"type\":\""<<t<<"\",\"serial\":"<<++serial_
         <<",\"owner\":"<<owner_<<",\"world\":"<<world_
         <<",\"phase\":\""<<phase()<<"\",\"receipt_seq\":"<<receipts_;
    }
    void match(const gnle21::PaidBody& p)const{
        using namespace gnle22a2::record_detail;
        const auto& b=p.body();const auto s=snap(p);
        need(b.owner()==owner_&&b.world()==world_&&
             s.step==previous_.step&&s.r==previous_.r&&s.s==previous_.s&&s.d==previous_.d&&
             s.terminal==previous_.terminal&&samepose(s,previous_)&&sameview(s,previous_)&&
             s.known==previous_.known&&s.visible==previous_.visible,"learner cut/owner/world changed without actual receipt");
    }
    void commit(const gnle21::PaidBody& p){
        match(p);need(phase_==Phase::Scout||phase_==Phase::Guide,"forecast beyond admitted phase");
        // Existing public fixed geometry. Record before subsequent receipt;
        // no hypothetical native action, oracle, or policy choice.
        pre_bound_=gnle22::analyze_geometry(p.body(),p.evidence()).forward;
        const auto& g=pre_bound_;const auto& frozen=phase_==Phase::Guide?scout_frozen_:live_;
        const bool class1=g.unknown_blockers>0;
        Fraction b2{},b3{},b4{},online3{},online4{};
        if(g.valid){
            b2={g.lower+g.upper,2};
            b3=frozen.predict(g.lower,g.upper);
            b4=frozen.conditional(g.lower,g.upper,class1);
            online3=live_.predict(g.lower,g.upper);
            online4=live_.conditional(g.lower,g.upper,class1);
        }
        std::ostringstream row;head(row,"commit");pending_=serial_;
        row<<",\"next_receipt_seq\":"<<receipts_+1<<",\"step\":"<<previous_.step
           <<",\"x\":"<<previous_.pose.x<<",\"y\":"<<previous_.pose.y<<",\"dir\":"<<previous_.view.dir
           <<",\"hand\":"<<previous_.view.holding<<",\"geometry\":[";
        gnle22a2::record_detail::bound(row,g);
        row<<"],\"class\":"<<int(class1)<<",\"frozen\":";hex(row,frozen);
        row<<",\"live\":";hex(row,live_);
        row<<",\"b2\":";fraction(row,b2);
        row<<",\"b3\":";fraction(row,b3);
        row<<",\"b4\":";fraction(row,b4);
        row<<",\"online3\":";fraction(row,online3);
        row<<",\"online4\":";fraction(row,online4);row<<'}';
        emit(row);
    }
    void seal(const char* t,const Predictor& p){
        std::ostringstream row;head(row,t);
        row<<",\"step\":"<<previous_.step<<",\"x\":"<<previous_.pose.x<<",\"y\":"<<previous_.pose.y
           <<",\"dir\":"<<previous_.view.dir<<",\"hand\":"<<previous_.view.holding
           <<",\"supersedes_unconsumed_commit\":"<<pending_<<",\"predictor\":";hex(row,p);row<<'}';
        emit(row);pending_=0;
    }
public:
    LearningRecorder(std::ostream& actual,std::ostream& forecasts):actual_(actual),out_(forecasts){}
    void init(const gnle21::PaidBody& p){
        need(phase_==Phase::Blank,"duplicate learning recorder");
        actual_.init(p);
        previous_=gnle22a2::record_detail::snap(p);owner_=p.body().owner();world_=p.body().world();
        phase_=Phase::Scout;commit(p);
    }
    void receipt(const gnle21::Paid& p,const gnle21::PaidBody& body,const char* context){
        using namespace gnle22a2::record_detail;
        need((phase_==Phase::Scout||phase_==Phase::Guide)&&pending_&&context&&
             std::string(context)==phase()&&owner_==p.commit.owner&&world_==p.commit.world&&
             p.commit.step==previous_.step,"uncommitted, foreign or wrong-phase learning receipt");
        // A2 independently records/verifies the received authority's effects.
        actual_.receipt(p,body,context);
        auto next=snap(body);const auto n=novelty(previous_,next);
        int gain=0;for(int x:n)gain+=x!=0;
        const bool moving=p.result.accepted&&p.result.moved&&p.commit.action==gnle::Action::Forward;
        std::ostringstream before_hex;hex(before_hex,live_);
        const auto& g=pre_bound_;
        if(moving){
            need(g.valid,"actual moving Forward lacked prospective public geometry");
            live_.observe(g.lower,g.upper,gain,g.unknown_blockers>0);
        }else need(!gain,"non-moving action has information gain");
        ++receipts_;
        std::ostringstream row;head(row,"outcome");
        row<<",\"commit\":"<<pending_<<",\"pre_step\":"<<previous_.step<<",\"step\":"<<next.step
           <<",\"action\":"<<int(p.commit.action)<<",\"accepted\":"<<int(p.result.accepted)
           <<",\"moved\":"<<int(p.result.moved)<<",\"gain\":"<<gain
           <<",\"ambiguous_sample\":"<<int(moving&&g.upper>g.lower)
           <<",\"before\":";row<<before_hex.str();row<<",\"after\":";hex(row,live_);row<<'}';
        emit(row);previous_=next;pending_=0;commit(body);
    }
    void freeze_exploration(const gnle21::PaidBody& p){
        need(phase_==Phase::Scout,"wrong exploration freeze");match(p);
        scout_frozen_=live_;seal("freeze_exploration",scout_frozen_);
        phase_=Phase::Guide;commit(p);
    }
    void freeze_guide(const gnle21::PaidBody& p){
        need(phase_==Phase::Guide,"wrong guide freeze");match(p);
        seal("freeze_guide",live_);phase_=Phase::Sealed;
    }
    const Predictor& full()const{need(phase_==Phase::Sealed,"full predictor not yet frozen");return live_;}
    const Predictor& scout()const{need(phase_==Phase::Guide||phase_==Phase::Sealed,"scout predictor not yet frozen");return scout_frozen_;}
};
} // namespace gnle22b
