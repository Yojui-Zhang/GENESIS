#pragma once
#include "individual.hpp"
#include "terrain.hpp"
#include <string>
namespace gnle7 {
// Trusted coordinator only. Actor receives no world-private fields.
struct Restored { gnle3::TerrainWorld world; Individual individual; };
inline constexpr std::size_t JointHeader=48;
void validate_pair(const gnle3::TerrainWorld&,const Individual&);
Bytes pack_joint(const gnle3::TerrainWorld&,const Individual&);
Restored unpack_joint(const Bytes&,std::uint64_t expected_owner,std::uint64_t expected_world);
Bytes read_joint_file(const std::string&);
void atomic_bytes(const std::string& path,const Bytes&);
void save_joint(const std::string&,const gnle3::TerrainWorld&,const Individual&);
} // namespace gnle7
