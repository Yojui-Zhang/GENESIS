#include "proposal.hpp"
using namespace genesis_nc;
ProposalResult check_source_api(const Observation& o,const Choice& c) {
    return make_action_proposal(o,c);
}
ProposalState check_world_api(const ActionProposal& p,const Observation* o) {
    return check_current_proposal(p,o);
}
