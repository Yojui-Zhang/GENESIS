#pragma once
#include "../individual.hpp"
#include <array>
namespace nc21 {
constexpr std::size_t DIM=512, CLASSES=3, PARAMETERS=1539;
struct Sample {std::string phrase; fm17::Op op=fm17::Op::STATUS;};
struct Feature {std::array<float,DIM> x{}; unsigned unigram_bigram_tokens=0,distinct=0,nonzero=0,collisions=0;};
struct Model {std::array<float,PARAMETERS> w{};};
struct Fit {Model model; std::string before_sha,after_sha; double initial_loss=0,final_loss=0; unsigned updates=0,nonzero_weights=0;};
struct Prediction {std::string raw_op,candidate; std::array<double,CLASSES> scores{}; double margin=0,overlap=0; bool abstain=true;};
std::string canonical(const std::string& phrase); // UTF8 basic whitespace/punctuation stripped, no keyword mapping
Feature encode(const std::string& phrase);
std::vector<Sample> effective_samples(const fm17::IndividualSession&);
Fit train(const std::vector<Sample>&);
Prediction classify(unsigned method,const std::vector<Sample>&,const Model&,const std::string& phrase);
// Unhashed Unicode character-set Jaccard max against training (diagnostic only).
double lexical_overlap(const std::string&,const std::vector<Sample>&);
}
