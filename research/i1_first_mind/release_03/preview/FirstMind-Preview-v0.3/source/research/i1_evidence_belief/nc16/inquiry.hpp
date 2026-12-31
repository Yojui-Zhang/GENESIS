#pragma once
#include "../evidence.hpp"
namespace nc16 {
struct CatalogueEntry { std::string handle, document_scope, declared_version; unsigned acquisition_cost=1; bool available=true; };
using Catalogue=std::vector<CatalogueEntry>;
struct EvidenceNeed { std::string status, missing_version, reason; };
struct InquiryDecision { EvidenceNeed need; std::string action, handle, reason; };
// Public directory only; no values, predecessor edges or expected answers.
Catalogue catalogue();
// Explicit router only; the policy sees no route internals/content before committing.
nc15::Bundle acquire_handle(const std::string& directory,const std::string& handle,unsigned order);
InquiryDecision decide(const nc15::Actor&,const std::string& scope,const std::string& key,const Catalogue&,unsigned budget);
}
