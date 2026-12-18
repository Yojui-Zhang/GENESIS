#pragma once
#include "components.hpp"

namespace outfit {
// Each accessory belongs to an item and follows one or more registered links.
// Its geometry is generated in the rest frame, independent of the camera.
Pieces accessory(const JsonV& rig,const Pieces& existing,const JsonV& item,JsonV& placement);
void textile(Part& p,const JsonV& item,const string& baseColor);
} // namespace outfit
