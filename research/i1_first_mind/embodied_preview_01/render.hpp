#pragma once
#include "../growth_09/individual.hpp"
#include <string>

namespace epv {
// Settled, started preview actor; all results are read-only, with no final newline.
std::string status(const gnle7::Individual&, bool paused);
std::string look(const gnle7::Individual&);
std::string map(const gnle7::Individual&);
std::string memory(const gnle7::Individual&);
}
