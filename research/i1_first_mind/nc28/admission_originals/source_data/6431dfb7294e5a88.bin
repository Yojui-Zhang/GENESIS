#pragma once
#include "experience.hpp"
#include <array>
#include <cstddef>
#include <string>
#include <string_view>
#include <vector>

namespace nc27 {
// Privileged evaluator source/task types, never supplied to Policy.
struct Catalog {std::string id,path,sha,family;unsigned width{},height{};};
struct Source {Catalog catalog;nc26::Image image;std::array<Patch,16> samples;};
struct Task {
    std::string id;
    std::size_t search{},target_source{};
    int target_cell{};
    Position start;
    std::string role,presence;
    unsigned exact_count{};
    std::array<unsigned,16> l1{};
};
std::vector<Source> read_sources(const std::string& catalog_path);
std::vector<Task> make_tasks(const std::vector<Source>&,const std::string& seed);
std::vector<std::size_t> training_indices(const std::vector<Source>&,std::string_view held_family);
std::vector<std::size_t> testing_indices(const std::vector<Source>&,std::string_view held_family);
// Exact map: result[original index] = destination index (not inverse).
std::array<int,16> shuffled_positions(const std::string& seed,std::string_view source_id);
std::string patch_sha(const Patch&);
std::string sha_text(std::string_view);
} // namespace nc27
