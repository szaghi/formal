"""Unit tests for submodules in the entity index, the sidebar and the index page (szaghi/formal#3)."""

from formal.generator import build_entity_index, format_index, format_interface, format_module, generate_sidebar
from mocks import MockModule, MockModuleProcedureInterface, MockParent, MockProcedure, MockProject, MockSubmodule


def _units():
    """A module ``shapes`` with ``area``, its submodule ``shapes_area`` (body ``area``, helper ``square``) and the
    child submodule ``shapes_perimeter``, all under ``src/lib``."""
    shapes = MockModule(
        name="shapes",
        functions=[MockProcedure(name="area", proctype="Function")],
        parent=MockParent(path="/p/src/lib/shapes.F90"),
    )
    shapes_area = MockSubmodule(
        name="shapes_area",
        ancestor_module=shapes,
        modfunctions=[MockProcedure(name="area", proctype="Function")],
        functions=[MockProcedure(name="square", proctype="Function")],
        parent=MockParent(path="/p/src/lib/shapes_area.F90"),
    )
    shapes_perimeter = MockSubmodule(
        name="shapes_perimeter",
        ancestor_module=shapes,
        parent_submodule=shapes_area,
        parent=MockParent(path="/p/src/lib/shapes_perimeter.F90"),
    )
    return shapes, shapes_area, shapes_perimeter


class TestEntityIndexSubmodules:
    def test_submodule_page_and_qualified_keys(self):
        shapes, shapes_area, shapes_perimeter = _units()
        project = MockProject(modules=[shapes])
        project.submodules = [shapes_perimeter, shapes_area]
        index = build_entity_index(project)
        assert index["shapes_area"] == "/api/shapes_area"
        assert index["shapes_perimeter"] == "/api/shapes_perimeter"
        assert index["shapes_area:area"] == "/api/shapes_area#area"
        assert index["shapes_area:square"] == "/api/shapes_area#square"
        assert index["square"] == "/api/shapes_area#square"

    def test_submodule_never_overwrites_a_module_bare_name(self):
        shapes, shapes_area, _ = _units()
        project = MockProject(modules=[shapes])
        project.submodules = [shapes_area]
        assert build_entity_index(project)["area"] == "/api/shapes#area"

    def test_independent_of_unit_order(self):
        one = MockModule(name="one", functions=[MockProcedure(name="push")])
        two = MockModule(name="two", functions=[MockProcedure(name="push")])
        forward = build_entity_index(MockProject(modules=[one, two]))
        backward = build_entity_index(MockProject(modules=[two, one]))
        assert forward == backward
        assert forward["push"] == "/api/two#push"


class TestSidebarSubmodules:
    def test_nested_under_ancestor_and_parent(self):
        shapes, shapes_area, shapes_perimeter = _units()
        sidebar = generate_sidebar([shapes], mirror_sources=True, submodules=[shapes_perimeter, shapes_area])
        assert sidebar == [{
            "text": "src/lib",
            "collapsed": True,
            "items": [{
                "text": "shapes",
                "link": "/api/src/lib/shapes",
                "items": [{
                    "text": "shapes_area",
                    "link": "/api/src/lib/shapes_area",
                    "items": [{"text": "shapes_perimeter", "link": "/api/src/lib/shapes_perimeter"}],
                    "collapsed": True,
                }],
                "collapsed": True,
            }],
        }]

    def test_unresolved_ancestor_listed_at_top_level(self):
        orphan = MockSubmodule(name="orphan", ancestor_module="missing", parent=MockParent(path="/p/src/lib/o.F90"))
        sidebar = generate_sidebar([], mirror_sources=True, submodules=[orphan])
        assert sidebar[0]["items"] == [{"text": "orphan", "link": "/api/src/lib/orphan"}]

    def test_index_page_indents_nested_items(self):
        shapes, shapes_area, shapes_perimeter = _units()
        sidebar = generate_sidebar([shapes], submodules=[shapes_area, shapes_perimeter])
        page = format_index(sidebar)
        assert "- [shapes](/api/shapes)\n  - [shapes_area](/api/shapes_area)\n" \
            "    - [shapes_perimeter](/api/shapes_perimeter)" in page


class TestSubmodulePage:
    def test_module_procedures_section(self):
        _, shapes_area, _ = _units()
        page = format_module(shapes_area)
        assert "# shapes_area" in page
        assert "## Contents\n\n- [area](#area)\n- [square](#square)" in page
        assert page.index("## Module Procedures\n\n### area") < page.index("## Functions\n\n### square")


def _separate(interface_doc: list, body_doc: list, body_displayed: bool = True):
    """A separate module procedure ``f``: its interface in ``m``, its body in the submodule ``m_impl``."""
    module = MockModule(name="m")
    submodule = MockSubmodule(name="m_impl", ancestor_module=module)
    proc = MockProcedure(name="f", proctype="Function", doc_list=interface_doc)
    iface = MockModuleProcedureInterface(name="f", procedure=proc, parent=module)
    proc.parent = iface
    body = MockProcedure(name="f", proctype="Function", doc_list=body_doc, parent=submodule)
    proc.module = body  # what FORD's correlate() links
    body.module = iface
    module.interfaces = [iface]
    submodule.modfunctions = [body] if body_displayed else []
    project = MockProject(modules=[module])
    project.submodules = [submodule]
    return iface, body, submodule, build_entity_index(project)


class TestSeparateModuleProcedureDocs:
    def test_interface_doc_wins_on_the_ancestor_page(self):
        iface, _, _, index = _separate(["The contract."], ["The implementation."])
        result = format_interface(iface, index)
        assert "The contract." in result
        assert "The implementation." not in result

    def test_body_doc_is_the_fallback(self):
        iface, _, _, index = _separate([], ["The implementation."])
        assert "The implementation." in format_interface(iface, index)

    def test_body_section_shows_body_doc_and_interface_link(self):
        _, _, submodule, index = _separate(["The contract."], ["The implementation."])
        page = format_module(submodule, link_index=index)
        assert "The implementation." in page
        assert "The contract." not in page
        assert "**Interface**: [`f`](/api/m#f)" in page

    def test_implemented_in_without_anchor_when_body_filtered(self):
        """D4: the body's section is absent (display), the link goes to the submodule's page."""
        iface, _, _, index = _separate(["The contract."], [], body_displayed=False)
        assert format_interface(iface, index).endswith("**Implemented in**: [m_impl](/api/m_impl)\n")

    def test_implemented_in_with_anchor(self):
        iface, _, _, index = _separate(["The contract."], [])
        assert format_interface(iface, index).endswith("**Implemented in**: [m_impl](/api/m_impl#f)\n")
