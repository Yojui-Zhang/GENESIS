#!/usr/bin/env python3
"""Materialize unchanged body authority and six exact pure learner/skill/place sources."""
import hashlib
import subprocess
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
pins={
'growth_17/learner.cpp':'01599f09fd4367d07b33aff78dc35297cd9c2032f543eda918e77f23d007855f',
'growth_17/learner.hpp':'4c7605167b68cbfc5f799401b3cdd5277c7598127d5fd9ceef60e42e1105574a',
'growth_18/skill.cpp':'d43a43e9718213b102edefa7d20ae9b263567228d23accaf8763a8efdb707ba4',
'growth_18/skill.hpp':'ef47d15b1215f40930f5933d0216dda7da065d9b6d63fa72bffe3d773feedbd1',
'growth_19/places.cpp':'51eedc77f9e78a154d308499dcdaf613197c413dfbebbbdb408fe77b2310c2f5',
'growth_19/places.hpp':'d15539845b3ce1b7ac1c354c1ab74cdae7ae88a9a7f15e9dc5d2403e5ff0f717'}
if len(sys.argv)!=2: raise ValueError('one new materialization root')
dest=Path(sys.argv[1]).resolve()
if dest.exists(): raise FileExistsError('no repeated materialization')
subprocess.run([sys.executable,'-B',str(here.parent/'growth_20/prepare_native.py'),str(dest)],check=True)
for filename,expected in pins.items():
    source=here.parent/filename
    if source.is_symlink() or not source.is_file(): raise ValueError('nonregular pinned input')
    data=source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected: raise ValueError('pure source pin mismatch '+filename)
    target=dest/'native20'/filename
    target.parent.mkdir(exist_ok=True)
    with target.open('xb') as p:p.write(data)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=expected: raise ValueError('materialized mismatch')
    print(expected,'  native20/'+filename)
