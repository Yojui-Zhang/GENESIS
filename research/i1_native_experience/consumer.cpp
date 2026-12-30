// NC05-02: one streaming offline reader/consumer boundary; no world or
// physics imports. Independent evidence and historical expectations are
// evaluator inputs ONLY, not inputs to Lifecycle::observe.
#include "../i1_native_individual/lifecycle.hpp"
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <string>
#include <string_view>

namespace {
using namespace genesis_nc;

struct Tokens {
    std::istringstream s;
    bool ok{true};
    explicit Tokens(const std::string& line) : s(line), ok(line.size() <= 4096) {
        s.imbue(std::locale::classic());
    }
    std::int64_t integer(std::int64_t lo, std::int64_t hi) {
        std::int64_t x{};
        if (!(s >> x) || x < lo || x > hi) { ok=false; return 0; }
        return x;
    }
    double distance() {
        double x{};
        if (!(s >> x) || !std::isfinite(x) || x < 0 || x > 1) {
            ok=false; return 0;
        }
        return x;
    }
    bool done() { s >> std::ws; return ok && s.eof(); }
};

constexpr auto max_tick=std::numeric_limits<Tick>::max();

bool parse_own(const std::string& line, Observation& p, bool& is_decision) {
    Tokens t(line);
    p.owner=static_cast<OwnerId>(t.integer(1,3));
    p.tick=static_cast<Tick>(t.integer(0,max_tick));
    is_decision=t.integer(0,1)!=0;
    p.alive=t.integer(0,1)!=0;
    p.velocity=static_cast<Direction>(t.integer(0,4));
    p.reserve=static_cast<std::uint8_t>(t.integer(0,capacity));
    p.cap=static_cast<std::uint8_t>(t.integer(capacity,capacity));
    p.due_in=static_cast<std::uint8_t>(t.integer(1,cadence));
    p.previous=static_cast<Action>(t.integer(0,7));
    p.maintenance=static_cast<Maintenance>(t.integer(0,3));
    p.grant=static_cast<Grant>(t.integer(0,6));
    p.continuation=static_cast<Continuation>(t.integer(0,2));
    for (auto& ch:p.channels) {
        for (auto& ray:ch.rays) {
            ray.distance=t.distance();
            ray.hit=ray.distance!=0;
        }
        ch.status=static_cast<ResourceStatus>(t.integer(0,2));
        ch.stock=static_cast<std::int16_t>(t.integer(-1,std::numeric_limits<std::int16_t>::max()));
        ch.peer=t.integer(0,1)!=0;
    }
    return t.done() && (!is_decision || p.alive);
}

struct Expected { OwnerId owner{}; Tick tick{}; Choice choice{}; };
bool parse_expected(const std::string& line, Expected& out) {
    Tokens t(line);
    out.owner=static_cast<OwnerId>(t.integer(1,3));
    out.tick=static_cast<Tick>(t.integer(0,max_tick));
    out.choice.action=static_cast<Action>(t.integer(0,6));
    out.choice.direction=static_cast<Direction>(t.integer(0,4));
    out.choice.reason=static_cast<Reason>(t.integer(0,8));
    return t.done();
}

struct ExecutionRow {
    OwnerId owner{}; Tick tick{}; bool verified{};
    std::optional<ExecutionConfirmation> confirmation{};
};
bool parse_execution(const std::string& line, ExecutionRow& out) {
    Tokens t(line);
    out.owner=static_cast<OwnerId>(t.integer(1,3));
    out.tick=static_cast<Tick>(t.integer(0,max_tick));
    out.verified=t.integer(0,1)!=0;
    const auto a=t.integer(-1,6), d=t.integer(-1,4), r=t.integer(-1,8);
    if (!t.done()) return false;
    if (!out.verified) return a==-1 && d==-1 && r==-1;
    if (a<0) return false;
    ExecutionConfirmation c{out.owner,out.tick,static_cast<Action>(a),std::nullopt,std::nullopt};
    if (d>=0) c.confirmed_direction=static_cast<Direction>(d);
    if (r>=0) c.confirmed_reason=static_cast<Reason>(r);
    out.confirmation=c;
    return true;
}

template<class E> unsigned code(E e) { return static_cast<unsigned>(e); }
const char* boolean(bool b) { return b ? "true" : "false"; }
const char* phase_name(LifecyclePhase p) {
    switch(p) {
    case LifecyclePhase::waiting_observation:return "waiting_observation";
    case LifecyclePhase::awaiting_world:return "awaiting_world";
    case LifecyclePhase::stopped_rejected:return "stopped_rejected";
    case LifecyclePhase::stopped_unknown:return "stopped_unknown";
    case LifecyclePhase::stopped_missing_receipt:return "stopped_missing_receipt";
    case LifecyclePhase::terminal:return "terminal";
    }
    return "invalid";
}
const char* status_name(ExperienceStatus s) {
    switch(s) {
    case ExperienceStatus::unknown:return "unknown";
    case ExperienceStatus::pending:return "pending";
    case ExperienceStatus::rejected:return "rejected";
    case ExperienceStatus::confirmed:return "confirmed";
    }
    return "invalid";
}
void choice(std::ostream& s,const Choice& x) {
    s<<'['<<code(x.action)<<','<<code(x.direction)<<','<<code(x.reason)<<']';
}
template<class E> void optional_enum(std::ostream& s,const std::optional<E>& x) {
    if (x) s<<code(*x); else s<<"null";
}
void confirmation(std::ostream& s,const ExecutionConfirmation& c) {
    s<<"{\"owner\":"<<c.owner<<",\"source_tick\":"<<c.source_tick
     <<",\"actual\":"<<code(c.actual)<<",\"confirmed_direction\":";
    optional_enum(s,c.confirmed_direction);
    s<<",\"confirmed_reason\":";optional_enum(s,c.confirmed_reason);s<<'}';
}
void state(std::ostream& s,const IndividualState& a) {
    s<<"{\"phase\":"<<code(a.phase)<<",\"owner\":"<<a.owner<<",\"tick\":"<<a.tick
     <<",\"previous_close\":"<<code(a.previous_close)<<",\"latch\":"<<code(a.latch)
     <<",\"last_action\":"<<code(a.last_action)<<'}';
}
void record(std::ostream& s,const ExperienceRecord& r) {
    s<<"{\"source_tick\":"<<r.source_tick<<",\"action\":"<<code(r.action)
     <<",\"source_due_in\":"<<code(r.source_due_in)<<",\"source_reserve\":"<<code(r.source_reserve)
     <<",\"status\":\""<<status_name(r.status)<<"\",\"receipt\":";
    if (r.receipt) {
        const auto& q=*r.receipt;
        s<<"{\"tick\":"<<q.tick<<",\"previous\":"<<code(q.previous)
         <<",\"maintenance\":"<<code(q.maintenance)<<",\"grant\":"<<code(q.grant)
         <<",\"continuation\":"<<code(q.continuation)<<",\"due_in\":"<<code(q.due_in)
         <<",\"reserve\":"<<code(q.reserve)<<",\"alive\":"<<boolean(q.alive)<<'}';
    } else s<<"null";
    s<<'}';
}
std::string snapshot(const Lifecycle& l) {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s<<"{\"phase\":\""<<phase_name(l.phase())<<"\",\"accepted\":";
    if(l.accepted()) {
        const auto& a=*l.accepted();
        s<<"{\"owner\":"<<a.owner<<",\"tick\":"<<a.tick<<",\"alive\":"<<boolean(a.alive)<<'}';
    } else s<<"null";
    s<<",\"proposal\":";
    if(l.proposal()) {
        const auto& p=*l.proposal();
        s<<"{\"owner\":"<<p.owner<<",\"tick\":"<<p.source_tick<<",\"choice\":";
        choice(s,p.choice);s<<'}';
    } else s<<"null";
    s<<",\"intent\":";
    if(l.intent()) choice(s,*l.intent());else s<<"null";
    s<<",\"confirmed_state\":";state(s,l.confirmed_state());
    s<<",\"candidate_state\":";
    if(auto a=l.candidate_state()) state(s,*a);else s<<"null";
    const auto& exp=l.experience();
    s<<",\"record\":";
    if(exp.record()) record(s,*exp.record());else s<<"null";
    s<<",\"detail\":";
    if(exp.detail()) {
        s<<"{\"intent\":";choice(s,exp.detail()->intent);
        s<<",\"confirmation\":";confirmation(s,exp.detail()->confirmation);s<<'}';
    } else s<<"null";
    s<<",\"closed\":"<<boolean(exp.closed())<<'}';
    return s.str();
}

enum Disposition : unsigned {
    confirmed, unverified, mismatch, confirmation_rejected, observe_rejected,
    stopped_unconsumed, not_decision_terminal, not_decision_cap, stopped_nondecision,
    dispositions
};
constexpr std::array<const char*,dispositions> names{
    "confirmed","unverified","mismatch","confirmation_rejected","observe_rejected",
    "stopped_unconsumed","not_decision_terminal","not_decision_cap","stopped_nondecision"};
struct Count {
    unsigned own{},decisions{},observed{},matches{},mismatches{},verified_execution{},unverified_execution{};
    std::array<unsigned,dispositions> statuses{};
    void row(bool decision,bool seen,Disposition d,const char* match,
             const std::optional<ExecutionRow>& e) {
        ++own; if(decision)++decisions;if(seen)++observed;
        const std::string_view m(match);
        if(m=="match")++matches;else if(m=="mismatch")++mismatches;
        if(e) { if(e->verified)++verified_execution;else ++unverified_execution; }
        ++statuses[d];
    }
};
struct Track {
    Lifecycle* life{};
    bool seen{},stopped{},finished{};
    Tick last_tick{};
    const char* stop_reason{};
    Count count{};
};
void counts(std::ostream& s,const Count& c) {
    s<<"{\"own\":"<<c.own<<",\"decisions\":"<<c.decisions<<",\"observed\":"<<c.observed
     <<",\"matches\":"<<c.matches<<",\"mismatches\":"<<c.mismatches
     <<",\"verified_execution\":"<<c.verified_execution
     <<",\"unverified_execution\":"<<c.unverified_execution<<",\"statuses\":{";
    for(unsigned i=0;i<dispositions;++i) {if(i)s<<',';s<<'"'<<names[i]<<"\":"<<c.statuses[i];}
    s<<"}}";
}
int fail(const char* why) {
    std::cerr<<"NC05_INTEGRITY_ERROR "<<why<<'\n'; return 1;
}
bool end_only(std::istream& s) { std::string extra;return !std::getline(s,extra) && s.eof() && !s.bad(); }
} // namespace

int main(int argc,char** argv) {
    if(argc!=4) return fail("expected observations.tsv execution.tsv expected.tsv");
    std::ifstream observations(argv[1]), execution_rows(argv[2]), expected_rows(argv[3]);
    if(!observations || !execution_rows || !expected_rows) return fail("input unavailable");
    std::cout.imbue(std::locale::classic());
    Lifecycle first(1),second(2),third(3);
    std::array<Track,3> owners{};
    owners[0].life=&first;owners[1].life=&second;owners[2].life=&third;
    Count total;
    std::string line,e_line,x_line;
    Tick global_tick{};
    while(std::getline(observations,line)) {
        if(total.own>=44)return fail("excess Own row");
        Observation own; bool is_decision{};
        if(!parse_own(line,own,is_decision))return fail("malformed Own row");
        auto& track=owners[own.owner-1];
        auto& life=*track.life;
        if((total.own && own.tick<global_tick) || track.finished)return fail("source chronology");
        global_tick=own.tick;
        if(!track.seen) {
            // Authenticated birth is reader responsibility. Only an alive
            // source INIT is permitted to introduce a new local stream.
            if(!own.alive || own.previous!=Action::init || !is_decision ||
               ((own.owner<=2)!=(own.tick==0)))return fail("invalid source INIT");
            track.seen=true;
        } else if(track.last_tick==max_tick || own.tick!=track.last_tick+1 ||
                  own.previous==Action::init) return fail("duplicate/gapped source or repeated INIT");
        track.last_tick=own.tick;
        if(!is_decision) track.finished=true;

        const bool already_stopped=track.stopped;
        // The actor receives only the current Own, before expectation or
        // execution rows are even parsed. Nothing is replayed in the world.
        const bool observed=!already_stopped && life.observe(own);
        const char* observe=already_stopped?"skipped_stopped":observed?"accepted":"rejected";
        const std::string after_observe=snapshot(life); // previous receipt before overwrite
        const char* match="not_evaluated";
        std::optional<Expected> expected;
        std::optional<ExecutionRow> e;
        if(is_decision) {
            if(total.decisions>=41)return fail("excess decision row");
            Expected x; ExecutionRow er;
            if(!std::getline(expected_rows,x_line) || !parse_expected(x_line,x) ||
               !std::getline(execution_rows,e_line) || !parse_execution(e_line,er))
                return fail("missing or malformed evaluator row");
            if(x.owner!=own.owner || x.tick!=own.tick || er.owner!=own.owner || er.tick!=own.tick)
                return fail("evaluator/source key mismatch");
            expected=x;e=er;
        }

        Disposition disposition{};
        if(already_stopped) {
            disposition=is_decision?stopped_unconsumed:stopped_nondecision;
        } else if(!observed) {
            disposition=observe_rejected;
            track.stopped=true;track.stop_reason=names[disposition];
        } else if(!is_decision) {
            // Final/cap candidate may exist but never becomes an actual
            // action; an accepted terminal receipt yields no candidate.
            if(!own.alive) {
                if(life.phase()!=LifecyclePhase::terminal || life.proposal() ||
                   life.candidate_state() || !life.experience().closed())
                    return fail("terminal scope contradiction");
                disposition=not_decision_terminal;
            } else disposition=not_decision_cap;
        } else if(!life.proposal() || !(life.proposal()->choice==expected->choice)) {
            match="mismatch";disposition=mismatch;
            if(life.phase()==LifecyclePhase::awaiting_world && !life.reject(own.owner,own.tick))
                return fail("mismatch stop refused");
            track.stopped=true;track.stop_reason=names[disposition];
        } else {
            match="match";
            if(!e->verified) {
                disposition=unverified;
                if(!life.unknown(own.owner,own.tick))return fail("unknown stop refused");
                track.stopped=true;track.stop_reason=names[disposition];
            } else if(!e->confirmation || !life.confirm(*e->confirmation)) {
                // Verified evidence may be incompatible with exact native
                // intent (no fallback). Keep prior experience and stop.
                disposition=confirmation_rejected;
                if(!life.reject(own.owner,own.tick))return fail("confirmation stop refused");
                track.stopped=true;track.stop_reason=names[disposition];
            } else disposition=confirmed;
        }
        total.row(is_decision,observed,disposition,match,e);
        track.count.row(is_decision,observed,disposition,match,e);
        std::cout<<"{\"kind\":\"own\",\"owner\":"<<own.owner<<",\"tick\":"<<own.tick
                 <<",\"is_decision\":"<<boolean(is_decision)<<",\"alive\":"<<boolean(own.alive)
                 <<",\"observe\":\""<<observe<<"\",\"decision_status\":\""<<names[disposition]
                 <<"\",\"match\":\""<<match<<"\",\"expected\":";
        if(expected)choice(std::cout,expected->choice);else std::cout<<"null";
        std::cout<<",\"execution\":";
        if(e) {
            std::cout<<"{\"verified\":"<<boolean(e->verified)<<",\"actual\":";
            if(e->confirmation)std::cout<<code(e->confirmation->actual);else std::cout<<"null";
            std::cout<<",\"confirmed_direction\":";
            if(e->confirmation)optional_enum(std::cout,e->confirmation->confirmed_direction);else std::cout<<"null";
            std::cout<<",\"confirmed_reason\":";
            if(e->confirmation)optional_enum(std::cout,e->confirmation->confirmed_reason);else std::cout<<"null";
            std::cout<<'}';
        } else std::cout<<"null";
        std::cout<<",\"stopped\":"<<boolean(track.stopped)<<",\"stop_reason\":";
        if(track.stop_reason)std::cout<<'"'<<track.stop_reason<<'"';else std::cout<<"null";
        std::cout<<",\"after_observe\":"<<after_observe<<",\"after_decision\":"<<snapshot(life)<<"}\n";
        if(!std::cout)return fail("output failure");
    }
    if(observations.bad() || !observations.eof() || total.own!=44 || total.decisions!=41 ||
       !end_only(execution_rows) || !end_only(expected_rows))return fail("denominator or extra evaluator row");
    for(const auto& t:owners)if(!t.seen || !t.finished)return fail("owner source incomplete");
    std::cout<<"{\"kind\":\"summary\",\"result\":\"NC05_ARCHIVED_INDIVIDUAL_EXPERIENCE_INTEGRATION\",\"total\":";
    counts(std::cout,total);std::cout<<",\"owners\":[";
    for(unsigned i=0;i<owners.size();++i) {
        if(i)std::cout<<',';
        const auto& t=owners[i];
        std::cout<<"{\"owner\":"<<i+1<<",\"count\":";counts(std::cout,t.count);
        std::cout<<",\"stopped\":"<<boolean(t.stopped)<<",\"stop_reason\":";
        if(t.stop_reason)std::cout<<'"'<<t.stop_reason<<'"';else std::cout<<"null";
        std::cout<<'}';
    }
    std::cout<<"]}\n";
    return !std::cout?1:0;
}
