import subprocess
from pathlib import Path

import numpy as np
import pytest

from scripts.study_loads import score


def test_native_bounds_and_failed_update(tmp_path):
    binary = tmp_path/'inverse'
    subprocess.run(['g++', '-std=c++17', '-Inative/world', '-x', 'c++', '-', '-o', str(binary)],
                   cwd=Path(__file__).resolve().parents[1], check=True, text=True, input=r'''
#include "axial_inverse.hpp"
#include <cassert>
int main(){
    sandbox::AxialInverse m;
    assert(m.yieldMPa().low==180 && m.yieldMPa().high==310);
    assert(m.hardeningGPa().low==10 && m.hardeningGPa().high==40);
    m.observe(317,3350,10);
    assert(m.yieldMPa().width()>1);
    m.observe(260,500,10);
    auto r=m.predictUm(270);
    assert(std::abs(r.low-990)<1e-6 && std::abs(r.high-1010)<1e-6);
    assert(m.predictUm(200).high==0);
    for(double value:{-100.,5000.}){
        try { m.observe(270,value,10); assert(false); }
        catch(const std::domain_error&){}
        assert(m.predictUm(270).low==r.low && m.predictUm(270).high==r.high);
    }
    for(double load:{-1.,0.,318.,std::nan("")}){
        try { m.observe(load,0,10); assert(false); }
        catch(const std::invalid_argument&){}
    }
}
''')
    subprocess.run([str(binary)], check=True)


@pytest.mark.parametrize('loads', [(317, 260, 260), (317, 270, 290), (317, 260)])
def test_repeated_or_held_out_load_rejected(loads):
    with pytest.raises(ValueError, match='observation budget'):
        score([{'fixed': [dict(load=s) for s in loads]}], np.empty((5, 2)), 10)
