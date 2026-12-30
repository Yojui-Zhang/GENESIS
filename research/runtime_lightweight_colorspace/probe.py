"""Single-role genuine import/IEEE color/box probe; no World or backend step."""
from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import sys
import sysconfig
import traceback
import warnings


ROOT = Path(__file__).resolve().parents[2]
NAMES = ("genesis_lite.world.render", "genesis_lite.world.pathtrace")


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields), sort_keys=True, allow_nan=False), flush=True)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def denied_modules():
    return sorted(name for name in sys.modules if
                  name == "genesis_lite.materials" or
                  name == "torch" or name.startswith("torch.") or
                  name == "mitsuba" or name.startswith("mitsuba."))


def expected_file(name):
    return ROOT.joinpath(*name.split(".")).with_suffix(".py")


def bootstrap(role):
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
            "expected -I -S -B")
    require(sys.flags.optimize == 0 and sys.version_info[:3] == (3, 12, 16),
            "unexpected Python version or optimization")
    purelib = Path(sysconfig.get_path("purelib")).resolve(strict=True)
    require(purelib.is_dir() and ROOT.is_dir(), "missing existing dependency path")
    require(not any(n.startswith("genesis_lite") for n in sys.modules) and
            not denied_modules(), "preloaded project or prohibited modules")
    sys.path[:0] = [str(ROOT), str(purelib)]
    try:
        torch_version = importlib.metadata.version("torch")
    except importlib.metadata.PackageNotFoundError:
        torch_version = None
    torch_spec = importlib.util.find_spec("torch")
    emit("environment", role=role, python_version=sys.version.split()[0],
         executable=sys.executable, root=str(ROOT), purelib=str(purelib),
         torch_distribution=torch_version,
         torch_spec=None if torch_spec is None else str(torch_spec.origin))
    require(torch_version is None and torch_spec is None, "runtime has torch")
    packages = []
    for name, version, dist in (("numpy", "2.3.5", "numpy"),
                                ("pydantic", "2.13.4", "pydantic"),
                                ("PIL", "13.0.0", "Pillow")):
        mod = importlib.import_module(name)
        file = Path(mod.__file__).resolve(strict=True)
        declared = importlib.metadata.version(dist)
        emit("dependency", name=name, version=mod.__version__,
             distribution_version=declared, file=str(file))
        require(mod.__version__ == declared == version and file.is_relative_to(purelib),
                "unexpected numerical dependency " + name)
        packages.append(mod)
    return packages[0]


def baseline():
    materials = expected_file("genesis_lite.materials")
    for name in NAMES:
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            frames = traceback.extract_tb(exc.__traceback__)
            rows = [{"file": frame.filename, "line": frame.lineno,
                     "function": frame.name, "text": frame.line} for frame in frames]
            matching = [f for f in frames if Path(f.filename) == materials and
                        f.line == "import torch"]
            caller = [f for f in frames if Path(f.filename) == expected_file(name)]
            emit("baseline_import", module=name, exception=type(exc).__name__,
                 missing_name=exc.name, message=str(exc), traceback=rows,
                 denied_after=denied_modules())
            require(exc.name == "torch" and len(matching) == 1 and caller and
                    not denied_modules(), "unexpected baseline import failure")
        else:
            emit("baseline_import", module=name, unexpectedly_imported=module.__file__)
            raise RuntimeError("baseline unexpectedly imported")
    emit("summary", result="EXPECTED_BASELINE_MISSING_TORCH", imports=2)


def numbers(array):
    return [float(x).hex() for x in array.flat]


def color_probe(np, name, fn, reference, threshold, dtype):
    cast = dtype
    center = cast(threshold)
    low = np.nextafter(center, cast(-np.inf))
    high = np.nextafter(center, cast(np.inf))
    a = np.array([-np.inf, -1.0, -0.1, 0.0, low, center,
                  high, 0.5, 1.0, 1.5, np.inf, np.nan], dtype=cast).reshape(3, 4)
    original = a.copy()

    def capture(func):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = func(a)
        return result, [{"category": w.category.__name__, "message": str(w.message),
                         "file": w.filename, "line": w.lineno} for w in caught]

    actual, actual_warnings = capture(fn)
    old, old_warnings = capture(reference)
    warning_keys = lambda rows: [(w["category"], w["message"]) for w in rows]
    require(np.array_equal(a, original, equal_nan=True), "input mutated")
    emit("conversion", name=name, dtype=a.dtype.str, shape=list(a.shape),
         input_hex=numbers(a), output_hex=numbers(actual), old_expression_hex=numbers(old),
         output_dtype=actual.dtype.str, old_expression_dtype=old.dtype.str,
         output_shape=list(actual.shape), old_expression_shape=list(old.shape),
         actual_warnings=actual_warnings, old_expression_warnings=old_warnings)
    require(actual.shape == old.shape == a.shape and actual.dtype == old.dtype == a.dtype,
            "shape or dtype changed")
    require(np.array_equal(actual, old, equal_nan=True), "old expression differs")
    require(warning_keys(actual_warnings) == warning_keys(old_warnings), "warning behavior changed")
    flat = actual.ravel()
    require(flat[3] == 0 and np.isnan(flat[11]), "zero or NaN behavior changed")
    tolerance = 4 * np.finfo(dtype).eps
    require(abs(float(flat[8]) - 1.0) <= tolerance, "unit endpoint wrong")
    if name == "srgb_to_linear":
        require(np.isneginf(flat[0]) and flat[1] < 0 and flat[2] < 0 and
                flat[9] > 1 and np.isposinf(flat[10]) and
                abs(float(flat[5]) - (0.04045/12.92)) <= tolerance and
                any(w["category"] == "RuntimeWarning" for w in actual_warnings),
                "unclipped sRGB behavior changed")
    else:
        require(np.array_equal(flat[:4], np.zeros(4, dtype=dtype)) and
                abs(float(flat[5]) - 0.040449936) <= tolerance and
                flat[8] == flat[9] == flat[10],
                "linear clipping or threshold behavior changed")


def candidate(np):
    render, pathtrace = [importlib.import_module(name) for name in NAMES]
    tonemap = importlib.import_module("genesis_lite.world.tonemap")
    for module in (render, pathtrace, tonemap):
        emit("candidate_import", module=module.__name__, file=module.__file__,
             denied_after=denied_modules())
        require(Path(module.__file__).resolve() == expected_file(module.__name__) and
                not denied_modules(), "source binding or lightweight import violation")
    require(render.srgb_to_linear is tonemap.srgb_to_linear and
            render.linear_to_srgb is tonemap.linear_to_srgb and
            pathtrace.linear_to_srgb is tonemap.linear_to_srgb,
            "not shared lightweight functions")
    from genesis_lite.world.contracts import Definition, Object, Part
    from genesis_lite.world.geometry import ReferenceGeometry

    obj = Object(id="box", kind="box", position=(3, 0, 0))
    definition = Definition(parts=[Part(id="shape", primitive="box", half=(1, 1, 1))])
    surface, = ReferenceGeometry().surfaces(obj, definition)
    origin = np.array([0., 0., 0.], dtype=np.float64)
    directions = np.array([[1., 0., 0.], [-1., 0., 0.], [0., 1., 0.]], dtype=np.float64)
    require(surface.primitive == "box" and
            np.array_equal(surface.center, [3., 0., 0.]) and
            np.array_equal(surface.half, [1., 1., 1.]) and
            np.array_equal(surface.rotation, np.eye(3)), "unexpected box geometry")
    t, n, uv = render.ReferenceRenderer.hit(surface, origin, directions)
    emit("actual_box_hit", center_hex=numbers(surface.center), half_hex=numbers(surface.half),
         rotation_hex=numbers(surface.rotation), origin_hex=numbers(origin),
         directions_hex=numbers(directions), distance_hex=numbers(t),
         hit_normal_hex=numbers(n[0]), hit_uv_hex=numbers(uv[0]))
    require(t.shape == (3,) and n.shape == (3, 3) and uv.shape == (3, 2) and
            np.array_equal(t, [2., np.inf, np.inf]) and
            np.array_equal(n[0], [-1., 0., 0.]) and
            np.array_equal(uv[0], [.5, .5]), "unexpected actual ray result")

    # Frozen historical expressions are mathematical comparators, not an
    # import/execution of old materials.py (unavailable in this runtime).
    def reference_srgb(a):
        return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)

    def reference_linear(a):
        a=np.clip(a,0,1);return np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)

    for dtype in (np.float32, np.float64):
        color_probe(np, "srgb_to_linear", tonemap.srgb_to_linear,
                    reference_srgb, .04045, dtype)
        color_probe(np, "linear_to_srgb", tonemap.linear_to_srgb,
                    reference_linear, .0031308, dtype)
    require(not denied_modules(), "prohibited module loaded")
    emit("summary", result="LIGHTWEIGHT_RENDER_IMPORT_PASS", imports=2,
         actual_hit_calls=1, conversions=4, denied_after=denied_modules())


def main():
    require(sys.argv[1:] in (["B"], ["C"]), "expected exactly one role B or C")
    role = sys.argv[1]
    np = bootstrap(role)
    if role == "B":
        baseline()
    else:
        candidate(np)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("failure", exception=type(exc).__name__, message=str(exc),
             traceback=traceback.format_exc())
        raise SystemExit(1)
