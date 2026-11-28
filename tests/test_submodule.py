"""Integration tests: Fortran submodules and separate module procedures (szaghi/formal#3).

The fixture ``tests/fixtures/submodule/`` is a module ``shapes`` declaring ``area`` and ``perimeter`` in an unnamed
interface block (both bound to the type ``circle``), a submodule ``shapes_area`` implementing ``area`` with a
``module function`` body, and its child submodule ``shapes_perimeter`` implementing ``perimeter`` with
``module procedure``. FORD parses it with ``docmark: <``.
"""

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
