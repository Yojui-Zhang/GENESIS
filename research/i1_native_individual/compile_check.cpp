#include "experience.hpp"
namespace genesis_nc {
bool check_begin_api(Experience& e,const Observation& o,Action a) {
    return e.begin(o,a);
}
bool check_receive_api(Experience& e,const Observation& o) {
    return e.receive(o);
}
bool check_missing_api(Experience& e) { return e.mark_missing(); }
}
