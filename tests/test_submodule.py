"""Integration tests: Fortran submodules and separate module procedures (szaghi/formal#3).

The fixture ``tests/fixtures/submodule/`` is a module ``shapes`` declaring ``area`` and ``perimeter`` in an unnamed
interface block (both bound to the type ``circle``), a submodule ``shapes_area`` implementing ``area`` with a
``module function`` body, and its child submodule ``shapes_perimeter`` implementing ``perimeter`` with
``module procedure``. FORD parses it with ``docmark: <``.
"""

import filecmp
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "submodule"
EXPECTED_DIR = FIXTURE_DIR / "expected"
GOLDEN_FILES = ["_sidebar.json", "index.md", "shapes.md", "shapes_area.md", "shapes_perimeter.md"]

pytestmark = pytest.mark.integration


def ford_available() -> bool:
    """Check if FORD is importable."""
    try:
        import ford  # noqa: F401
        return True
    except ImportError:
        return False


def generate_fixture(root: Path, output: str = "api", **kwargs) -> tuple:
    """Copy the fixture's sources under *root*/src, write the FORD project file, run ``generate``.

    Returns the result dict and the output directory.
    """
    from formal.generator import generate
    from formal.scaffold import create_ford_project_file

    src_dir = root / "src"
    if not src_dir.is_dir():
        src_dir.mkdir(parents=True)
        for source in sorted(FIXTURE_DIR.glob("*.F90")):
            (src_dir / source.name).write_text(source.read_text())
    ford_file = root / "doc" / "formal.md"
    if not ford_file.is_file():
        create_ford_project_file(output_path=ford_file, project_name="Shapes", src_dirs=[str(src_dir)], docmark="<")
    output_dir = root / output
    result = generate(project_file=ford_file, output_dir=output_dir, verbose=False, **kwargs)
    return result, output_dir


def section(text: str, heading: str) -> str:
    """The lines from *heading* (a whole line) up to the next heading of the same or a higher level, right-stripped."""
    level = len(heading) - len(heading.lstrip("#"))
    lines = text.splitlines()
    start = lines.index(heading)
    end = len(lines)
    for i in range(start + 1, len(lines)):
        stripped = lines[i].lstrip("#")
        hashes = len(lines[i]) - len(stripped)
        if 0 < hashes <= level and stripped.startswith(" "):
            end = i
            break
    return "\n".join(lines[start:end]).rstrip()


@pytest.fixture(scope="module")
def fixture_output(tmp_path_factory) -> tuple:
    """The fixture generated once, with diagrams, flat layout."""
    return generate_fixture(tmp_path_factory.mktemp("shapes"), diagrams=True)


@pytest.mark.skipif(not ford_available(), reason="FORD not installed")
class TestSeparateModuleProcedureInterface:
    """The ancestor module's interface section of a separate module procedure is filled."""

    def test_area_section_has_signature_and_arguments(self, fixture_output):
        _, out = fixture_output
        area = section((out / "shapes.md").read_text(), "### area")
        assert "function area(self) result(a)" in area
        assert area.count("| `self` |") == 1
        assert "Area of the circle." in area

    def test_perimeter_section_has_signature_and_arguments(self, fixture_output):
        _, out = fixture_output
        perimeter = section((out / "shapes.md").read_text(), "### perimeter")
        assert "function perimeter(self) result(p)" in perimeter
        assert perimeter.count("| `self` |") == 1
        assert "Perimeter of the circle." in perimeter


@pytest.mark.skipif(not ford_available(), reason="FORD not installed")
class TestBindingToSeparateModuleProcedure:
    """The type's bindings to separate module procedures link to their interface sections."""

    def test_rows_link_interface_sections(self, fixture_output):
        _, out = fixture_output
        circle = section((out / "shapes.md").read_text(), "### circle")
        assert "| [`area`](/api/shapes#area) | pass(self) | Area of the circle. |" in circle
        assert "| [`perimeter`](/api/shapes#perimeter) | pass(self) | Perimeter of the circle. |" in circle
        assert "#### circle%" not in circle


def same_trees(left: Path, right: Path) -> bool:
    """True when the two directory trees hold the same files with the same bytes."""
    cmp = filecmp.dircmp(left, right)
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(left, right, cmp.common_files, shallow=False)
    if mismatch or errors:
        return False
    return all(same_trees(left / sub, right / sub) for sub in cmp.common_dirs)


@pytest.mark.skipif(not ford_available(), reason="FORD not installed")
class TestSubmodulePages:
    """Each submodule gets a page, an entry nested in the sidebar and in the index page."""

    def test_pages_written(self, fixture_output):
        result, out = fixture_output
        assert result["modules"] == 1
        assert result["submodules"] == 2
        assert (out / "shapes_area.md").is_file()
        assert (out / "shapes_perimeter.md").is_file()

    def test_module_procedure_bodies(self, fixture_output):
        _, out = fixture_output
        area = section((out / "shapes_area.md").read_text(), "### area")
        assert "function area(self) result(a)" in area
        assert "Pi times the square of the radius" in area
        perimeter = section((out / "shapes_perimeter.md").read_text(), "### perimeter")
        assert "function perimeter(self) result(p)" in perimeter
        assert perimeter.count("| `self` |") == 1

    def test_sidebar_nests_submodules(self, fixture_output):
        _, out = fixture_output
        sidebar = json.loads((out / "_sidebar.json").read_text())
        shapes = sidebar[0]["items"][0]
        assert shapes["text"] == "shapes"
        shapes_area = shapes["items"][0]
        assert shapes_area["text"] == "shapes_area"
        assert shapes_area["items"][0]["text"] == "shapes_perimeter"

    def test_index_lists_submodules(self, fixture_output):
        _, out = fixture_output
        index = (out / "index.md").read_text()
        assert "  - [shapes_area](/api/shapes_area)" in index
        assert "    - [shapes_perimeter](/api/shapes_perimeter)" in index

    def test_two_runs_byte_identical(self, tmp_path):
        """Two runs in fresh interpreters with different hash seeds (FORD's unit order follows the seed)."""
        generate_fixture(tmp_path, output="unused")  # writes the sources and the project file
        script = (
            "import sys; from pathlib import Path; from formal.generator import generate; "
            "generate(Path(sys.argv[1]), Path(sys.argv[2]), diagrams=True, verbose=False)"
        )
        for seed, output in (("1", "r1"), ("2", "r2")):
            env = {**os.environ, "PYTHONHASHSEED": seed}
            subprocess.run(
                [sys.executable, "-c", script, str(tmp_path / "doc" / "formal.md"), str(tmp_path / output)],
                check=True, env=env, capture_output=True,
            )
        assert same_trees(tmp_path / "r1", tmp_path / "r2")


@pytest.mark.skipif(not ford_available(), reason="FORD not installed")
class TestCrossLinks:
    """Ancestor, submodules, interfaces and bodies link each other; the doc of each side shows where it belongs."""

    def test_ancestor_lists_its_submodules(self, fixture_output):
        _, out = fixture_output
        assert "**Submodules**: [shapes_area](/api/shapes_area)\n" in (out / "shapes.md").read_text()

    def test_interface_sections_link_bodies(self, fixture_output):
        _, out = fixture_output
        page = (out / "shapes.md").read_text()
        assert section(page, "### area").endswith("**Implemented in**: [shapes_area](/api/shapes_area#area)")
        assert section(page, "### perimeter").endswith(
            "**Implemented in**: [shapes_perimeter](/api/shapes_perimeter#perimeter)"
        )

    def test_submodule_pages_link_ancestor_and_parent(self, fixture_output):
        _, out = fixture_output
        area = (out / "shapes_area.md").read_text()
        assert "**Submodule of**: [shapes](/api/shapes)\n" in area
        assert "**Submodules**: [shapes_perimeter](/api/shapes_perimeter)\n" in area
        assert "**Parent submodule**" not in area
        perimeter = (out / "shapes_perimeter.md").read_text()
        assert "**Submodule of**: [shapes](/api/shapes)\n" in perimeter
        assert "**Parent submodule**: [shapes_area](/api/shapes_area)\n" in perimeter

    def test_bodies_link_interfaces(self, fixture_output):
        _, out = fixture_output
        area = section((out / "shapes_area.md").read_text(), "### area")
        assert area.endswith("**Interface**: [`area`](/api/shapes#area)")
        perimeter = section((out / "shapes_perimeter.md").read_text(), "### perimeter")
        assert perimeter.endswith("**Interface**: [`perimeter`](/api/shapes#perimeter)")

    def test_doc_precedence(self, fixture_output):
        """D1: the interface's doc on the ancestor page, the body's on the submodule page."""
        _, out = fixture_output
        ancestor = section((out / "shapes.md").read_text(), "### area")
        body = section((out / "shapes_area.md").read_text(), "### area")
        assert "Area of the circle." in ancestor
        assert "Pi times the square" not in ancestor
        assert "Pi times the square of the radius, with [square](/api/shapes_area#square)." in body
        assert "Area of the circle." not in body

    def test_submodule_reference_in_doc_resolves(self, fixture_output):
        _, out = fixture_output
        assert "[shapes_area](/api/shapes_area)" in (out / "shapes.md").read_text().split("**Source**")[0]


def _golden_update() -> bool:
    return os.environ.get("FORMAL_UPDATE_GOLDEN") == "1"


@pytest.mark.skipif(not ford_available(), reason="FORD not installed")
class TestGolden:
    """The fixture's output, frozen byte for byte in tests/fixtures/submodule/expected/ (--diagrams, flat layout).

    ``FORMAL_UPDATE_GOLDEN=1 pytest tests/test_submodule.py`` rewrites expected/ instead of comparing: review the
    diff before committing it.
    """

    def test_same_files(self, fixture_output):
        _, out = fixture_output
        written = sorted(p.name for p in out.iterdir() if p.name != ".formal-manifest.json")
        assert written == sorted(GOLDEN_FILES)

    @pytest.mark.parametrize("name", GOLDEN_FILES)
    def test_file(self, fixture_output, name):
        _, out = fixture_output
        actual = (out / name).read_bytes()
        if _golden_update():
            EXPECTED_DIR.mkdir(exist_ok=True)
            (EXPECTED_DIR / name).write_bytes(actual)
            return
        assert actual == (EXPECTED_DIR / name).read_bytes(), f"{name} differs from its golden"
