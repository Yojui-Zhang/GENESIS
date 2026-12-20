"""WF2 independent integral comparison for the 54 frozen E4b supports."""
import json
from pathlib import Path
import sys

import numpy as np
import trimesh


def verify(log):
    root = Path("workspace/ed/e4b")
    cases = json.loads((root/"scores.json").read_bytes())["rows"]
    rows = Path(log).read_text().splitlines()[10:]
    if len(rows)!=54:
        raise ValueError("missing native output")
    errors = []
    for row,case in zip(rows,cases,strict=True):
        name,margin,mass,*tensor = row.split()
        if name!=case["id"] or not float(margin)>0:
            raise ValueError("invalid sweep")
        mesh = trimesh.load_mesh(root/name/"support/candidate/mesh.obj",process=False)
        if not mesh.is_volume:
            raise ValueError("missing closed volume")
        mesh.density = 1000
        measured = np.asarray(tensor,float).reshape(3,3)
        inertia = mesh.moment_inertia
        errors.append([abs(float(mass)/mesh.mass-1),np.linalg.norm(measured-inertia)/np.linalg.norm(inertia)])
    print("maximum relative mass and inertia errors",np.max(errors,axis=0))
    if not np.max(errors)<=.001:
        raise ValueError("mass properties outside tolerance")


if __name__=="__main__":
    verify(sys.argv[1])
