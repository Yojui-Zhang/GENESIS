#include "inquiry.hpp"
#include <algorithm>
#include <array>
#include <map>
#include <set>
#include <stdexcept>
#include <string_view>

namespace nc16 {
namespace {
struct PublicPin {
    const char* handle;
    const char* scope;
    const char* version;
};
constexpr std::array<PublicPin,5> public_pins{{
    {"H01","architecture","AL-1.2"},
    {"H02","architecture","AL-1.3"},
    {"H03","architecture","AL-1.3"},
    {"H04","architecture","AL-1.4"},
    {"H05","research_plan","2026-12-23"}
}};
InquiryDecision result(const char* status,const std::string& missing,const char* need_reason,
                       const char* action,const std::string& handle,const char* decision_reason) {
    return {{status,missing,need_reason},action,handle,decision_reason};
}
struct Node {
    std::string value,predecessor;
    bool inconsistent=false;
};
}
Catalogue catalogue() {
    Catalogue menu;
    menu.reserve(public_pins.size());
    for(const auto& pin:public_pins)
        menu.push_back({pin.handle,pin.scope,pin.version,1,true});
    return menu;
}
nc15::Bundle acquire_handle(const std::string& directory,const std::string& handle,unsigned order) {
    // Trusted source router, separated from the decision rule. Mapping is
    // transport identity only; no source read occurs before this call.
    constexpr std::array<const char*,5> routes{{"AL12","AL13","AL13C","AL14","PLAN14"}};
    for(std::size_t i=0;i<public_pins.size();++i)
        if(handle==public_pins[i].handle)return nc15::acquire(directory,routes[i],order);
    throw std::runtime_error("unknown catalogue handle");
}
InquiryDecision decide(const nc15::Actor& actor,const std::string& scope,const std::string& key,
                       const Catalogue& menu,unsigned budget) {
    const auto belief=actor.believe(scope,key);
    if(belief.status=="supported") {
        return result("SATISFIED","","observed scoped authority already supports a value",
                      "ANSWER","","no acquisition needed");
    }
    if(belief.status!="conflict") {
        return result("UNKNOWN","","no observed scoped conflict with a traceable missing relation",
                      "ABSTAIN","","do not infer a need from unobserved content");
    }

    // Build a provisional dependency graph from actually acquired,
    // eligible records for this claim only. No numeric version ordering.
    std::map<std::string,Node> observed;
    for(const auto& record:actor.history(scope,key)) {
        if(!record.eligible)continue;
        auto inserted=observed.emplace(record.version,Node{record.claim_value,record.supersedes_version,false});
        auto& node=inserted.first->second;
        if(!inserted.second&&(node.value!=record.claim_value||node.predecessor!=record.supersedes_version))
            node.inconsistent=true;
    }
    // Branches whose active claims conflict may not be ordered by an
    // observed dependency. A missing *declared* predecessor is a possible
    // question, not an assumption about the missing source's value.
    std::set<std::string> gaps;
    for(const auto& support:belief.support) {
        if(!support.eligible||support.effective_scope!=scope||support.claim_key!=key)
            return result("CONFLICT","","no certifiable scoped support for a dependency query",
                          "ABSTAIN","","formal conflict remains unresolved");
        std::set<std::string> visited;
        std::string at=support.version;
        while(!at.empty()) {
            if(!visited.insert(at).second)
                return result("CONFLICT","","cyclic observed dependency",
                              "ABSTAIN","","more acquisition is not a demonstrated remedy");
            const auto node=observed.find(at);
            if(node==observed.end()) {
                gaps.insert(at); // reached only through an observed explicit predecessor
                break;
            }
            if(node->second.inconsistent)
                return result("CONFLICT","","inconsistent observed value or authority at one version",
                              "ABSTAIN","","no unobserved value resolves this by fiat");
            at=node->second.predecessor;
        }
    }

    // Restrict to entries actually declaring the requested scope and the
    // explicitly missing version. Catalogue alone never supplies an edge,
    // a claim value, or a conclusion about whether acquisition will resolve it.
    std::set<std::string> handles;
    std::vector<const CatalogueEntry*> candidates;
    for(const auto& entry:menu) {
        if(entry.handle.empty()||entry.document_scope.empty()||entry.declared_version.empty()||
           entry.acquisition_cost==0||!handles.insert(entry.handle).second)
            return result("UNKNOWN","","malformed public catalogue",
                          "ABSTAIN","","do not execute an ambiguous route");
        if(entry.document_scope==scope&&gaps.count(entry.declared_version))
            candidates.push_back(&entry);
    }
    if(candidates.empty()) {
        return result("CONFLICT","","no catalogued explicit missing predecessor for this conflict",
                      "ABSTAIN","","do not manufacture an authority chain");
    }
    const auto cheaper=[](const CatalogueEntry* a,const CatalogueEntry* b) {
        if(a->acquisition_cost!=b->acquisition_cost)return a->acquisition_cost<b->acquisition_cost;
        return a->handle<b->handle;
    };
    std::sort(candidates.begin(),candidates.end(),cheaper);
    const auto available=std::find_if(candidates.begin(),candidates.end(),[](const CatalogueEntry* entry) {
        return entry->available;
    });
    if(available==candidates.end()) {
        return result("UNAVAILABLE",candidates.front()->declared_version,
                      "explicit missing predecessor is catalogued but no matching source is available",
                      "ABSTAIN","","no alternative scope or unsupported claim");
    }
    const auto& choice=**available;
    if(choice.acquisition_cost>budget) {
        return result("BUDGET_EXHAUSTED",choice.declared_version,
                      "explicit missing predecessor has an available but unaffordable source",
                      "STOP","","preserve unresolved belief without acquiring");
    }
    return result("MISSING_LINK",choice.declared_version,
                  "observed explicit predecessor is absent; matching scope/version is catalogued",
                  "ACQUIRE",choice.handle,"least cost available source; stable opaque handle tie-break");
}
}
