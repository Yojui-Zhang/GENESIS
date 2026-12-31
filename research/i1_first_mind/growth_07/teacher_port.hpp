#pragma once
#include "../growth_05/terrain.hpp"
#include "../growth_06/belief.hpp"
#include <array>
#include <cstddef>
#include <string>
#include <vector>

// Offline GNLE05: one live bounded teacher exchange, not actor persistence.
namespace gnle5 {
enum class Hint { NoHint=0, Recheck=1, Continue=2 };

struct PublicPrompt {
    gnle3::TerrainObs obs;        // current, after the accepted entry
    int surface, hand;           // actually entered surface, pre-entry occupied hand (0/1)
    double predicted;            // own forecast committed BEFORE seeing the receipt
    int actual;                  // actually paid cost on that entry
    gnle4::CellBelief affected;  // own post-receipt cell
    std::array<gnle4::CellBelief,6> known; // same instant; [3*hand+surface]
    bool terminal;               // public own receipt; no privileged completion data
};

class TeacherBoard {
public:
    TeacherBoard()=default;
    TeacherBoard(const TeacherBoard&)=delete;
    TeacherBoard& operator=(const TeacherBoard&)=delete;
    int add(const PublicPrompt&);
    void publish(const std::string& public_path) const;
    bool await(const std::string& response_path,int max_wait_s=600);
    Hint hint(int id) const;
    std::size_t unique() const { return payloads_.size(); }
    double wait_seconds() const { return wait_s_; }
private:
    std::vector<std::string> payloads_;
    std::array<Hint,24> hints_{};
    mutable bool publish_attempted_=false, published_=false;
    bool attempted_=false;
    double wait_s_=0;
};

Hint reverse(Hint);
} // namespace gnle5
