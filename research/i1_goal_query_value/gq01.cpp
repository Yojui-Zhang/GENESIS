// GQ01: actual native interval inference; no physical solver, database or model.
#include "axial_inverse.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <vector>

using sandbox::AxialInverse;
using Range = AxialInverse::Range;
constexpr double tolerance = 1e-8;
constexpr double error_um = 10.;
const std::vector<double> pool{205., 317.};

void check(bool ok, const char* what) {
    if (!ok) throw std::runtime_error(what);
}
void check_range(Range actual, Range exact, const char* what) {
    check(std::abs(actual.low-exact.low) <= tolerance &&
          std::abs(actual.high-exact.high) <= tolerance, what);
}

// An offline evaluator knows the declared synthetic material, not the query policy.
struct Material {const char* name; int u, y_quarters;};
constexpr Material materials[] = {{"A", 25, 720}, {"B", 100, 1131}};
constexpr double residual(Material m, int stress) {
    const int numerator = m.u*(4*stress-m.y_quarters);
    return numerator > 0 ? numerator/4. : 0.;
}
struct Goal {int stress, limit;};
constexpr Goal goals[] = {{200, 100}, {317, 3500}};

enum class Policy {Width, GoalNearest};
const char* name(Policy p) { return p == Policy::Width ? "max_width" : "goal_nearest"; }
int query(const AxialInverse& prior, Goal goal, Policy p) {
    if (p == Policy::Width) return int(prior.nextLoad(pool));
    const auto it = std::min_element(pool.begin(), pool.end(), [goal](double a,double b) {
        double da=std::abs(a-goal.stress), db=std::abs(b-goal.stress);
        return da < db || (da == db && a < b);
    });
    return int(*it);
}

enum class Finding {Accept, Infeasible, Unknown};
// Same conservative threshold rule for one supported locked section from
// axial_design.hpp, used here only on the pure interval result. No Axial.
Finding decide(Range interval, double limit) {
    if (interval.high <= limit) return Finding::Accept;
    if (interval.low > limit) return Finding::Infeasible;
    return Finding::Unknown;
}
const char* label(Finding f) {
    if (f == Finding::Accept) return "ACCEPT";
    if (f == Finding::Infeasible) return "INFEASIBLE";
    return "UNKNOWN";
}

struct Oracle {Range at200, at317;};
// Fixed independent rational-extrema oracle (derivations in preregistration).
Oracle expected(Material material, int load) {
    if (load == 317) return {{0., 68700./137.}, {3415., 3435.}};
    check(load == 205, "unexpected synthetic query");
    if (material.u == 25) return {{115., 508.}, {3415., 11835.}};
    check(material.u == 100, "unknown synthetic material");
    return {{0., 0.}, {175., 11210.}};
}
struct Outcome {int load; double reading; Range at200, at317; Finding decision;};
Outcome trial(Goal g, Material m, Policy p) {
    AxialInverse belief;
    const Range prior200=belief.predictUm(200), prior205=belief.predictUm(205), prior317=belief.predictUm(317);
    check_range(prior200, {0., 2000.}, "prior200 range mismatch");
    check_range(prior205, {0., 2500.}, "prior205 range mismatch");
    check_range(prior317, {175., 13700.}, "prior317 range mismatch");
    const int load = query(belief,g,p); // no material or response passed into this function
    check(load == ((g.stress == 200 && p == Policy::GoalNearest) ? 205 : 317), "query mismatch");
    const double reading = residual(m,load); // exactly one synthetic reading, AFTER selection
    belief.observe(load, reading, error_um);
    const Range at200=belief.predictUm(200),at317=belief.predictUm(317);
    const Oracle expected_ranges=expected(m,load);
    check_range(at200,expected_ranges.at200, "held200 range mismatch");
    check_range(at317,expected_ranges.at317, "off-target317 range mismatch");
    check(at200.low <= residual(m,200)+tolerance && at200.high >= residual(m,200)-tolerance,
          "true held200 value lost");
    check(at317.low <= residual(m,317)+tolerance && at317.high >= residual(m,317)-tolerance,
          "true317 value lost");
    const Finding verdict=decide(g.stress==200 ? at200 : at317,g.limit);
    const Finding true_verdict=residual(m,g.stress)<=g.limit ? Finding::Accept : Finding::Infeasible;
    const Finding expect=(g.stress==200 && p==Policy::Width) ? Finding::Unknown : true_verdict;
    check(verdict==expect,"goal verdict mismatch");
    const bool false_action=verdict!=Finding::Unknown && verdict!=true_verdict;
    check(!false_action,"incorrect definite verdict");
    std::cout << "{\"material\":\"" << m.name << "\",\"goal\":" << g.stress
              << ",\"limit_um\":" << g.limit << ",\"policy\":\"" << name(p) << "\",\"query\":" << load
              << ",\"read_units\":1,\"reading_um\":" << reading << ",\"error_um\":" << error_um
              << ",\"at200\":[" << at200.low << ',' << at200.high << "],\"at317\":[" << at317.low << ',' << at317.high
              << "],\"oracle200\":[" << expected_ranges.at200.low << ',' << expected_ranges.at200.high
              << "],\"oracle317\":[" << expected_ranges.at317.low << ',' << expected_ranges.at317.high
              << "],\"decision\":\"" << label(verdict) << "\",\"true_goal_um\":" << residual(m,g.stress)
              << ",\"true_decision\":\"" << label(true_verdict) << "\",\"wrong_definite\":false}\n" << std::flush;
    return {load,reading,at200,at317,verdict};
}
int main() try {
    std::cout << std::setprecision(17);
    static_assert(residual(materials[0],317)==3425. && residual(materials[1],317)==3425.);
    static_assert(residual(materials[0],205)==625. && residual(materials[1],205)==0.);
    static_assert(residual(materials[0],200)==500. && residual(materials[1],200)==0.);
    int count=0,high=0,low=0,unknown=0,correct=0;
    std::array<Outcome,2> original200{};
    for (const Goal g : goals) for (std::size_t i=0;i<2;++i) {
        const Material m=materials[i];
        const auto width=trial(g,m,Policy::Width);
        const auto nearest=trial(g,m,Policy::GoalNearest);
        for(const auto& out : {width,nearest}) {
            ++count;
            high+=(out.load==317); low+=(out.load==205);
            unknown+=(out.decision==Finding::Unknown); correct+=(out.decision!=Finding::Unknown);
        }
        if (g.stress==200) {
            original200[i]=width;
            check(width.at200.width()>nearest.at200.width(),"held goal did not narrow");
            check(width.at317.width()<nearest.at317.width(),"off-target tradeoff missing");
        } else {
            check(width.load==nearest.load && width.reading==nearest.reading &&
                  width.at200.low==nearest.at200.low && width.at200.high==nearest.at200.high &&
                  width.at317.low==nearest.at317.low && width.at317.high==nearest.at317.high &&
                  width.decision==nearest.decision,"same-query control not exact");
        }
    }
    check(original200[0].reading==original200[1].reading &&
          original200[0].at200.low==original200[1].at200.low &&
          original200[0].at200.high==original200[1].at200.high,"shared high reading should alias");
    check(count==8 && high==6 && low==2 && correct==6 && unknown==2,"full denominator mismatch");
    std::cout << "{\"summary\":{\"protocol\":\"GQ01\",\"paired_cases\":4,\"materials\":2,\"arm_evaluations\":"
              << count << ",\"synthetic_read_calls\":" << count << ",\"query317\":" << high
              << ",\"query205\":" << low << ",\"correct_definite\":" << correct << ",\"unknown\":" << unknown
              << ",\"wrong_definite\":0,\"model_object_bytes_excludes_region_heap\":" << sizeof(AxialInverse)
              << ",\"all_expected\":true}}\n";
    return 0;
} catch(const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 2;
}
