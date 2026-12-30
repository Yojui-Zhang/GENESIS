#include "test_nc01_nc03.hpp"
#include "test_nc02.hpp"
#include "test_boundaries.hpp"
int main() {
    nc04a::Checks c{};
    nc04a::test_nc01_nc03(c);
    nc04a::test_nc02(c);
    nc04a::test_boundaries(c);
    std::cout << "SUMMARY " << c.total << ' ' << c.failures << '\n';
    return c.total==0 || c.failures!=0 ? 1 : 0;
}
