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
    """The lines from *heading* (a whole line) up to the next heading of the same or a higher level."""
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
    return "\n".join(lines[start:end])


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
