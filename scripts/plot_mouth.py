"""Plot the +X meridian in pitch units for each R8 seed at the largest C pin."""
import json
from pathlib import Path
import sys

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import trimesh

from study_mouth import PITCH, digest, meridian, request


def plot(root, out):
    cases = dict(json.loads(Path("docs/results_reuse/r9_mouth.json").read_bytes())["cases"])
    fig, axes = plt.subplots(1, 3, figsize=(10, 4), sharey=True)
    for ax, seed in zip(axes, (17, 29, 43)):
        name = f"{seed}-1.31-C"
        path = root/name/"mesh.obj"
        if digest(path) != cases[name]:
            raise ValueError(name)
        mesh = trimesh.load_mesh(path, process=False)
        center = request(seed, 1.31, "C")["center"]
        lo, hi, lines = meridian(mesh.vertices/PITCH - [*center, 0], mesh.faces, 0.)
        ax.add_collection(LineCollection(lines, colors="#104969", linewidths=2))
        for height in (-1.5, 1.5):
            ax.axhline(height, color="#cd5422", linestyle="--")
        ax.set(xlim=(2.5, 4.6), ylim=(-2.15, 2.15), xlabel="Radius (grid pitches)",
               title=f"Seed {seed}    z max {hi:.3f}")
        ax.grid(alpha=.15)
    axes[0].set_ylabel("Axial position z (grid pitches)")
    fig.suptitle("R9   |   +X wall profile   /   C, pin 1.31   /   dashed lines at outer slices")
    fig.tight_layout()
    with out.open("xb") as stream:
        fig.savefig(stream, format="png", dpi=120)


if __name__ == "__main__":
    plot(*map(Path, sys.argv[1:]))
