#pragma once

#include "terrain.hpp"
#include "codec.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace gnle3 {

// An independent lifetime's fixed sufficient statistics. Holding is an
// indicator 0/1, not a token label. The evaluator alone can initialize B1.
class CostModel {
public:
    explicit CostModel(int arm);
    void set_known(const Law&);
    double predict(int surface,int holding) const;
    bool known(int surface,int holding) const;
    void update(int surface,int holding,int actualCost);
    std::uint64_t fingerprint() const;
    std::size_t private_bytes() const {return sizeof(*this);}
    int samples(int surface,int holding) const;
    gnle7::Bytes export_state() const;
    static CostModel restore_state(const gnle7::Bytes&);
private:
    int arm_;
    bool initialized_=false;
    // One common resident container for all arms; unneeded slots remain zero.
    std::array<std::uint32_t,6> count_{},sum_{};
    std::array<std::uint8_t,6> value_{}; // known law OR first response, never both
};

// The runner creates a fresh map for every episode. Decisions see only public
// local observation, a read-only cost predictor, and (T1 only) actual entry
// coverage. An accepted own receipt authorizes confirm(), not a planner guess.
class Navigator {
public:
    Navigator();
    gnle::Action decide(const TerrainObs&,const CostModel&,
                        const std::array<bool,6>* training_seen=nullptr);
    void confirm(const TerrainObs& before,const TerrainObs& after,bool moved);
    gnle7::Bytes export_state() const;
    static Navigator restore_state(const gnle7::Bytes&);
    void import_state(const gnle7::Bytes&); // private decode destination inside Individual restore
    void begin_empty_world();
    std::size_t known_cells() const;
    gnle::Pos relative_pos() const {return {x_-Mid,y_-Mid};}
    std::size_t private_bytes() const {return sizeof(*this);}
private:
    static constexpr int Side=25,Mid=Side/2,N=Side*Side,P=4*N;
    static_assert(P<32767,"signed 16-bit pose/heap index");
    static constexpr int key(int x,int y) {
        return x<0||x>=Side||y<0||y>=Side?-1:y*Side+x;
    }
    int x_=Mid,y_=Mid;
    std::array<gnle::Cell,N> map_{};
    std::array<std::int8_t,N> surface_{};
    // All Dijkstra workspace is resident, counted and fixed, no heap growth.
    std::array<double,P> distance_{};
    std::array<std::uint16_t,P> serial_{},heap_{};
    std::array<std::int16_t,P> index_{};
    std::array<std::uint8_t,P> first_{};
    int heap_size_=0;
    std::uint16_t next_serial_=0;
    bool less(int a,int b) const;
    void ascend(int i,int pose);
    void put(int pose);
    int pop();
    void ingest(const TerrainObs&);
};

static_assert(sizeof(CostModel)<=8192,"learning state exceeds 8 KiB");
static_assert(sizeof(Navigator)+sizeof(CostModel)+2048<=65536,
              "actor + cost model + scalar workspace reserve exceed 64 KiB");
} // namespace gnle3
