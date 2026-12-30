#include "individual.hpp"
extern "C" {
unsigned char observation_bytes[sizeof(genesis_nc::Observation)];
unsigned char choice_bytes[sizeof(genesis_nc::Choice)];
unsigned char individual_state_bytes[sizeof(genesis_nc::IndividualState)];
unsigned char individual_bytes[sizeof(genesis_nc::Individual)];
}
