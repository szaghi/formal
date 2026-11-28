"""Core API documentation generator.

Parses Fortran sources via FORD and generates VitePress-compatible Markdown files.
"""

import json
import posixpath
import re
from pathlib import Path
from typing import Any, Optional


def load_project(project_file: Path):
    """Parse Fortran sources using FORD's project file and return a correlated Project.

    Args:
        project_file: Path to a FORD project file (.md format with metadata header).

    Returns:
        A FORD Project object with all modules parsed and cross-referenced.
    """
    from ford.settings import load_markdown_settings
    import ford.fortran_project

    project_text = project_file.read_text(encoding="utf-8")
    directory = str(project_file.parent)

    settings, _ = load_markdown_settings(directory, project_text, str(project_file))
    settings.normalise_paths(directory)

    project = ford.fortran_project.Project(settings)
    project.correlate()
    return project


def load_project_body(project_file: Path) -> str:
    """The Markdown body of a FORD project file: the text after its metadata header, stripped (may be empty)."""
    from ford.settings import load_markdown_settings

    _, body = load_markdown_settings(str(project_file.parent), project_file.read_text(encoding="utf-8"), str(project_file))
    return (body or "").strip()


def format_index(sidebar: list, intro: str = "", link_index: Optional[dict] = None) -> str:
    """The API index page: the project's introduction (the FORD project file's body), then the modules by group.

    FORD ``[[name]]`` links in the introduction are resolved with *link_index*.
    """
    lines = ["---", "title: API Reference", "---", "", "# API Reference", ""]
    if intro:
        lines.append(resolve_links(intro, link_index) if link_index is not None else intro)
        lines.append("")
    lines.append("Auto-generated from Fortran source doc comments using [FORMAL](https://github.com/szaghi/formal).")
    lines.append("")
    for group in sidebar:
        lines.append(f"## {group['text']}\n")
        lines.extend(_index_items(group["items"]))
        lines.append("")
    return "\n".join(lines)


def _index_items(items: list, depth: int = 0) -> list:
    """The index page's list lines of sidebar *items*, a nested item (a submodule) indented under its parent."""
    lines = []
    for item in items:
        lines.append(f"{'  ' * depth}- [{item['text']}]({item['link']})")
        lines.extend(_index_items(item.get("items") or [], depth + 1))
    return lines


# ---------------------------------------------------------------------------
# Text formatting helpers
# ---------------------------------------------------------------------------

_LINK_RE = re.compile(
    r"\[\[(\w+(?:\.\w+)?)(?:\((\w+)\))?(?::(\w+)(?:\((\w+)\))?)?\]\]"
)
_TYPE_PAREN_RE = re.compile(r"\b(type|class)\((\w+)\)", re.IGNORECASE)
_KIND_EQ_RE = re.compile(r"\bkind=(\w+)", re.IGNORECASE)


_SLUG_SPECIAL_RE = re.compile(r"[\s~`!@#$%^&*()\-_+=\[\]{}|\\;:\"'\u201c\u201d\u2018\u2019<>,.?/]+")


def slugify(name: str) -> str:
    """Convert an entity name to a VitePress-compatible anchor slug.

    VitePress (via @mdit-vue/shared) lowercases heading text and replaces
    runs of whitespace and punctuation (underscores, hyphens, ``%``, ``.``,
    parentheses, ...) with a single hyphen, so ``strf_r8p`` becomes
    ``strf-r8p`` and ``stepper%initialize`` becomes ``stepper-initialize``
    in the rendered HTML anchor.
    """
    return _SLUG_SPECIAL_RE.sub("-", name.lower()).strip("-")


def _module_rel_url(module, src_root: Optional[str] = None, mirror_sources: bool = False) -> str:
    """Return the URL path for a module relative to the api prefix.

    With ``mirror_sources=False`` (default) returns just the module name (e.g. ``'penf'``).
    With ``mirror_sources=True`` returns the source subdirectory prepended
    (e.g. ``'src/lib/penf'``).
    """
    if not mirror_sources:
        return module.name
    src_path = get_source_path(module, src_root)
    src_dir = str(Path(src_path).parent)
    if src_dir and src_dir != ".":
        return f"{src_dir}/{module.name}"
    return module.name


def build_entity_index(
    project,
    api_prefix: str = "/api/",
    src_root: Optional[str] = None,
    mirror_sources: bool = False,
) -> dict[str, str]:
    """Build a lowercase name→URL mapping from the FORD project's entity graph.

    Supports bare name lookup (``foo``) and compound ``parent:child`` lookup.
    Variables are not indexed (they have no heading anchors).

    Modules are indexed first, then submodules, each sorted by name, so the
    mapping does not depend on FORD's (run-dependent) order of program units.
    A module's bare names overwrite each other (the alphabetically last module
    wins a collision); a submodule's bare names never overwrite an existing
    key (a separate module procedure's body has its interface's name, which
    stays the ancestor's), while its qualified ``submodule:name`` keys always
    point into its own page.

    Args:
        project: A correlated FORD Project object.
        api_prefix: URL prefix for API pages (default: '/api/').
        src_root: Optional root path for relative source path computation.
        mirror_sources: If True, include the source subdirectory in URLs so
            that links match the mirrored output layout (e.g. ``/api/src/lib/penf``).

    Returns:
        A dict mapping lowercased entity names to their VitePress URL strings.
    """
    prefix = api_prefix.rstrip("/")
    index: dict[str, str] = {}

    for module in sorted(project.modules, key=lambda m: m.name.lower()):
        _index_unit(index, module, f"{prefix}/{_module_rel_url(module, src_root, mirror_sources)}", overwrite=True)
    for submodule in sorted(getattr(project, "submodules", None) or [], key=lambda m: m.name.lower()):
        url = f"{prefix}/{_module_rel_url(submodule, src_root, mirror_sources)}"
        _index_unit(index, submodule, url, overwrite=False)
        for body in module_procedures(submodule):
            index[f"{submodule.name.lower()}:{body.name.lower()}"] = f"{url}#{slugify(body.name)}"
            index.setdefault(body.name.lower(), f"{url}#{slugify(body.name)}")

    return index


def _index_unit(index: dict, unit, unit_url: str, overwrite: bool) -> None:
    """Add a module's (or submodule's) page and entities to *index*.

    Qualified ``unit:name`` keys are always set; bare keys only when *overwrite*
    or when the key is not yet in *index*.
    """
    unit_key = unit.name.lower()

    def put(key: str, url: str) -> None:
        if overwrite:
            index[key] = url
        else:
            index.setdefault(key, url)

    put(unit_key, unit_url)

    for dtype in unit.types:
        url = f"{unit_url}#{slugify(dtype.name)}"
        put(dtype.name.lower(), url)
        index[f"{unit_key}:{dtype.name.lower()}"] = url
        for bp in getattr(dtype, "boundprocs", None) or []:
            if _bound_implementation(bp, dtype) is not None:
                key = f"{dtype.name}%{bp.name}"
                put(key.lower(), f"{unit_url}#{slugify(key)}")

    for proc in list(unit.subroutines) + list(unit.functions):
        url = f"{unit_url}#{slugify(proc.name)}"
        put(proc.name.lower(), url)
        index[f"{unit_key}:{proc.name.lower()}"] = url

    for iface in unit.interfaces:
        url = f"{unit_url}#{slugify(iface.name)}"
        put(iface.name.lower(), url)
        index[f"{unit_key}:{iface.name.lower()}"] = url

    for var in unit.variables:
        # variables are rows of the module's Variables table, which has no per-row anchor
        put(var.name.lower(), f"{unit_url}#variables")


def module_procedures(submodule) -> list:
    """A submodule's separate module procedure bodies: ``module subroutine``, ``module function``, ``module procedure``.

    FORD filters them by ``display`` like any other entity (a body is private unless made public).
    """
    return [
        *(getattr(submodule, "modsubroutines", None) or []),
        *(getattr(submodule, "modfunctions", None) or []),
        *(getattr(submodule, "modprocedures", None) or []),
    ]


def resolve_links(text: str, index: dict[str, str]) -> str:
    """Replace FORD ``[[name]]`` cross-references with VitePress Markdown links.

    If the referenced entity is found in *index* the marker becomes
    ``[display](url)``; otherwise just the display name is used (no broken link).

    Args:
        text: Raw documentation text that may contain ``[[...]]`` markers.
        index: Name→URL mapping built by :func:`build_entity_index`.

    Returns:
        Text with all ``[[...]]`` markers resolved.
    """
    def _replace(m: re.Match) -> str:
        parent = m.group(1)
        child = m.group(3)

        if child:
            display = child
            key = f"{parent.lower()}:{child.lower()}"
            fallback_key = child.lower()
        else:
            display = parent
            key = parent.lower()
            fallback_key = None

        url = index.get(key)
        if url is None and fallback_key is not None:
            url = index.get(fallback_key)

        if url:
            return f"[{display}]({url})"
        return display

    return _LINK_RE.sub(_replace, text)


def linkify_type_str(text: str, index: dict[str, str]) -> str:
    """Insert Markdown links into a plain Fortran type string.

    Recognises ``type(name)`` / ``class(name)`` and ``kind=name`` patterns.
    If the name is present in *index* the name is replaced with a Markdown
    link; otherwise the text is left unchanged.

    Args:
        text: A plain (HTML-stripped) Fortran type string.
        index: Name→URL mapping built by :func:`build_entity_index`.

    Returns:
        The type string with known names turned into Markdown links.
    """
    def _replace_type(m: re.Match) -> str:
        keyword = m.group(1)
        name = m.group(2)
        url = index.get(name.lower())
        if url:
            return f"{keyword}([{name}]({url}))"
        return m.group(0)

    def _replace_kind(m: re.Match) -> str:
        name = m.group(1)
        url = index.get(name.lower())
        if url:
            return f"kind=[{name}]({url})"
        return m.group(0)

    text = _TYPE_PAREN_RE.sub(_replace_type, text)
    text = _KIND_EQ_RE.sub(_replace_kind, text)
    return text


def strip_html(text: str) -> str:
    """Strip HTML tags from text (FORD adds <a href=...> links after correlate)."""
    return re.sub(r"<[^>]+>", "", text)


def escape_pipe(text: str) -> str:
    """Escape pipe characters for Markdown tables."""
    return text.replace("|", "\\|")


def format_doc(doc_list: list, link_index: Optional[dict] = None) -> str:
    """Join raw doc_list lines into a Markdown string."""
    if not doc_list:
        return ""
    text = "\n".join(doc_list).strip()
    if link_index is not None and text:
        text = resolve_links(text, link_index)
    return text


_BLOCK_START_RE = re.compile(r"([-+*]|\d+[.)])\s|```|\|")


def inline_doc(doc_list: list, link_index: Optional[dict] = None) -> str:
    """Format doc_list as a single-line table cell: its first paragraph.

    A doc comment wrapped over several lines is joined into one line, up to
    the first blank line, list item, table row or code fence, so a sentence
    is never cut at the source's line break.
    """
    if not doc_list:
        return ""
    para: list[str] = []
    for line in doc_list:
        stripped = line.strip()
        if not stripped:
            if para:
                break
            continue
        if para and _BLOCK_START_RE.match(stripped):
            break
        para.append(stripped)
    if not para:
        return ""
    text = " ".join(para)
    if link_index is not None:
        text = resolve_links(text, link_index)
    return escape_pipe(strip_html(text))


def format_type_str(var, link_index: Optional[dict] = None) -> str:
    """Get a display string for a variable's Fortran type."""
    try:
        ft = var.full_type
        if ft:
            s = strip_html(str(ft))
            if link_index:
                s = linkify_type_str(s, link_index)
            return escape_pipe(s)
    except Exception:
        pass
    if not hasattr(var, "vartype"):  # a dummy procedure declared by an interface block: FORD gives the procedure
        return "procedure"
    s = str(var.vartype) if var.vartype else ""
    if hasattr(var, "kind") and var.kind:
        s += f"({var.kind})"
    s = strip_html(s)
    if link_index:
        s = linkify_type_str(s, link_index)
    return escape_pipe(s)


def format_attribs(var) -> str:
    """Format variable attributes as a comma-separated string."""
    parts = []
    if hasattr(var, "attribs") and var.attribs:
        parts.extend(str(a) for a in var.attribs)
    if hasattr(var, "optional") and var.optional:
        parts.append("optional")
    if hasattr(var, "parameter") and var.parameter:
        parts.append("parameter")
    return escape_pipe(", ".join(parts))


# ---------------------------------------------------------------------------
# Source path extraction
# ---------------------------------------------------------------------------

def get_source_path(module, src_root: Optional[str] = None) -> str:
    """Get the relative source file path for a module.

    Args:
        module: A FORD FortranModule object.
        src_root: Optional prefix to strip (e.g. '/home/user/myproject/').
                  If None, tries to find 'src/' in the path.

    Returns:
        A relative path string like 'src/lib/common/foo.F90'.
    """
    if hasattr(module, "parent") and hasattr(module.parent, "path"):
        full = str(module.parent.path)
        if src_root:
            src_root_str = str(src_root).rstrip("/")
            if full.startswith(src_root_str):
                return full[len(src_root_str):].lstrip("/")
        # Fallback: find 'src/' in path
        idx = full.find("/src/")
        if idx >= 0:
            return full[idx + 1:]
        return full
    return getattr(module, "filename", "")


# ---------------------------------------------------------------------------
# Entity formatters
# ---------------------------------------------------------------------------

def format_variable_table(
    variables: list,
    show_intent: bool = False,
    link_index: Optional[dict] = None,
) -> str:
    """Generate a Markdown table for a list of variables."""
    if not variables:
        return ""

    if show_intent:
        lines = [
            "| Name | Type | Intent | Attributes | Description |",
            "|------|------|--------|------------|-------------|",
        ]
    else:
        lines = [
            "| Name | Type | Attributes | Description |",
            "|------|------|------------|-------------|",
        ]

    for var in variables:
        name = f"`{var.name}`" if hasattr(var, "name") else str(var)
        vtype = format_type_str(var, link_index)
        attribs = format_attribs(var)
        doc = inline_doc(var.doc_list, link_index) if hasattr(var, "doc_list") else ""

        if show_intent:
            intent = var.intent if hasattr(var, "intent") and var.intent else ""
            lines.append(f"| {name} | {vtype} | {intent} | {attribs} | {doc} |")
        else:
            lines.append(f"| {name} | {vtype} | {attribs} | {doc} |")

    return "\n".join(lines)


def format_procedure(
    proc,
    link_index: Optional[dict] = None,
    called_by_index: Optional[dict] = None,
    show_diagrams: bool = False,
    heading: Optional[str] = None,
    level: int = 3,
    page_url: Optional[str] = None,
    doc_list: Optional[list] = None,
) -> str:
    """Format a subroutine or function section.

    *heading* replaces the procedure's name as the section title (a bound
    procedure is titled ``type%binding``), at Markdown heading *level*.
    *page_url* is the URL of the page the section is on: with it and
    *link_index*, the call graph's nodes link to their sections.
    *doc_list*, when given, replaces the procedure's own doc comment.
    """
    lines = []

    lines.append(f"{'#' * level} {heading or proc.name}\n")

    doc = format_doc(proc.doc_list if doc_list is None else doc_list, link_index)
    if doc:
        lines.append(doc)
        lines.append("")

    if hasattr(proc, "attribs") and proc.attribs:
        attr_str = ", ".join(str(a) for a in proc.attribs)
        lines.append(f"**Attributes**: {attr_str}\n")

    arg_names = []
    for arg in proc.args:
        if hasattr(arg, "name"):
            arg_names.append(arg.name)
        else:
            arg_names.append(str(arg))

    proc_kind = proc.proctype.lower() if hasattr(proc, "proctype") else "subroutine"
    sig = f"{proc_kind} {proc.name}({', '.join(arg_names)})"

    if hasattr(proc, "retvar") and proc.retvar:
        retvar = proc.retvar
        ret_type = format_type_str(retvar, link_index)
        if retvar.name != proc.name:
            sig += f" result({retvar.name})"
        if link_index and "[" in ret_type:
            lines.append(f"**Returns**: {ret_type}\n")
        else:
            lines.append(f"**Returns**: `{ret_type}`\n")

    lines.append(f"```fortran\n{sig}\n```\n")

    real_args = [a for a in proc.args if hasattr(a, "name")]
    if real_args:
        lines.append("**Arguments**\n")
        lines.append(format_variable_table(real_args, show_intent=True, link_index=link_index))
        lines.append("")

    if show_diagrams and called_by_index is not None:
        diagram = format_call_diagram(proc, called_by_index, link_index=link_index, page_url=page_url)
        if diagram:
            lines.append("**Call graph**\n")
            lines.append(diagram)
            lines.append("")

    return "\n".join(lines)


def _is_procedure(obj) -> bool:
    """True for a FORD procedure object (a subroutine or function with arguments)."""
    return hasattr(obj, "args") and hasattr(obj, "proctype") and hasattr(obj, "name")


def _target_procedure(target):
    """The procedure a binding's target declares: the target itself, or an unnamed interface block's procedure.

    FORD binds a type-bound procedure to a separate module procedure through the interface that declares it (a
    ``FortranModuleProcedureInterface``, whose ``procedure`` holds the signature). None for anything else (an
    unresolved binding is a string).
    """
    if _is_procedure(target):
        return target
    proc = getattr(target, "procedure", None)
    return proc if _is_procedure(proc) else None


def _target_doc_list(target) -> list:
    """The doc comment of a procedure, or of an unnamed interface block's procedure: the block's, then its own.

    A separate module procedure's interface without any doc comment takes its body's (in a submodule): the interface
    is the contract and its doc comes first, the body's describes the implementation and shows on the submodule page.
    """
    proc = getattr(target, "procedure", None)
    if not _is_procedure(target) and _is_procedure(proc):
        doc = _joined_docs(getattr(target, "doc_list", None), getattr(proc, "doc_list", None))
        body = _separate_body(proc)
        if not doc and body is not None:
            doc = list(getattr(body, "doc_list", None) or [])
        return doc
    return list(getattr(target, "doc_list", None) or [])


def _separate_body(proc):
    """The body (in a submodule) of a separate module procedure's interface procedure, or None.

    FORD's ``correlate()`` sets the interface procedure's ``module`` to the body (a ``module function|subroutine`` or a
    ``module procedure``); for any other procedure ``module`` is a flag.
    """
    body = getattr(proc, "module", None)
    if body is proc or not _is_procedure(body):
        return None
    return body


def _separate_interface(body):
    """The interface (in the ancestor) a separate module procedure's body implements, or None."""
    iface = getattr(body, "module", None)
    return iface if _is_procedure(getattr(iface, "procedure", None)) else None


def _unit_link(unit, link_index: Optional[dict], fragment: str = "") -> str:
    """A module's or submodule's name, linked to its page (``fragment`` appended) when it has one."""
    url = link_index.get(unit.name.lower()) if link_index else None
    return f"[{unit.name}]({url}{fragment})" if url else unit.name


def _implemented_in(proc, link_index: Optional[dict]) -> str:
    """``**Implemented in**: [submodule](url#name)`` for a separate module procedure's interface procedure, else "".

    The anchor is the body's section, present unless FORD's ``display`` filtered the body out (then the page).
    """
    body = _separate_body(proc)
    unit = getattr(body, "parent", None)
    if body is None or not hasattr(unit, "name"):
        return ""
    anchor = link_index.get(f"{unit.name.lower()}:{body.name.lower()}") if link_index else None
    if anchor:
        return f"**Implemented in**: [{unit.name}]({anchor})\n"
    return f"**Implemented in**: {_unit_link(unit, link_index)}\n"


def _interface_of(body, link_index: Optional[dict]) -> str:
    """``**Interface**: [`name`](url#name)`` for a separate module procedure's body, else "".

    The anchor is the interface's section in its module, present unless FORD's ``display`` filtered it out (then the
    module's page).
    """
    iface = _separate_interface(body)
    unit = getattr(iface, "parent", None)
    if iface is None or not hasattr(unit, "name"):
        return ""
    url = None
    if link_index:
        url = link_index.get(f"{unit.name.lower()}:{iface.name.lower()}") or link_index.get(unit.name.lower())
    return f"**Interface**: [`{iface.name}`]({url})\n" if url else f"**Interface**: `{iface.name}`\n"


def _with_line(section: str, line: str) -> str:
    """*section* followed by the paragraph *line* (nothing when *line* is empty)."""
    return f"{section}\n{line}" if line else section


def _single_target(bp):
    """The one object a specific binding is bound to, or None (a generic binding, several or no bindings)."""
    if getattr(bp, "generic", False):
        return None
    bindings = list(getattr(bp, "bindings", None) or [])
    return bindings[0] if len(bindings) == 1 else None


def _bound_implementation(bp, dtype=None):
    """Return the procedure a specific (non-generic) binding resolves to, or None.

    None for a generic binding, an unresolved binding (FORD keeps a string) and
    a binding whose implementation is a public procedure of the type's own
    module, or an interface the module page displays, which the module page
    already renders in its own section.
    """
    target = _single_target(bp)
    impl = _target_procedure(target)
    if impl is None:
        return None
    module = getattr(dtype, "parent", None)
    if module is not None:
        shown = [
            *(getattr(module, "subroutines", None) or []),
            *(getattr(module, "functions", None) or []),
            *(getattr(module, "interfaces", None) or []),
        ]
        if any(p is target for p in shown):
            return None
    return impl


def _binding_target(bp, dtype, link_index: Optional[dict]) -> Optional[str]:
    """The URL a binding's name links to: its section under the type, or its implementation's own section."""
    if _bound_implementation(bp, dtype) is not None:
        return f"#{slugify(f'{dtype.name}%{bp.name}')}"
    bindings = list(getattr(bp, "bindings", None) or [])
    if link_index and len(bindings) == 1 and _target_procedure(bindings[0]) is not None:
        return _proc_url(bindings[0], link_index)
    return None


def _proc_url(proc, link_index: dict) -> Optional[str]:
    """A procedure's URL, by its module-qualified key first: a bare name may belong to several modules.

    The procedure an unnamed interface block declares has that interface as parent: it is qualified by the
    interface's module.
    """
    module = getattr(proc, "parent", None)
    if module is not None and getattr(module, "procedure", None) is proc:
        module = getattr(module, "parent", None)
    if module is not None and hasattr(module, "name"):
        url = link_index.get(f"{module.name.lower()}:{proc.name.lower()}")
        if url:
            return url
    return link_index.get(proc.name.lower())


def format_bound_proc_table(boundprocs: list, link_index: Optional[dict] = None, dtype=None) -> str:
    """Generate a Markdown table for type-bound procedures.

    With *dtype* (the type the bindings belong to), each name links to the
    binding's section, a binding without a doc comment takes its
    implementation's first doc line, and a generic binding lists its specifics.
    """
    if not boundprocs:
        return ""

    lines = [
        "| Name | Attributes | Description |",
        "|------|------------|-------------|",
    ]

    for bp in boundprocs:
        target = _binding_target(bp, dtype, link_index) if dtype is not None else None
        name = f"[`{bp.name}`]({target})" if target else f"`{bp.name}`"
        attribs = escape_pipe(", ".join(str(a) for a in bp.attribs)) if bp.attribs else ""
        doc = inline_doc(bp.doc_list, link_index) if hasattr(bp, "doc_list") else ""
        bindings = list(getattr(bp, "bindings", None) or [])
        if not doc and len(bindings) == 1 and _target_procedure(bindings[0]) is not None:
            doc = inline_doc(_target_doc_list(bindings[0]), link_index)
        if getattr(bp, "generic", False) and bindings and dtype is not None:
            specifics = []
            for b in bindings:
                bname = getattr(b, "name", str(b))
                btarget = _binding_target(b, dtype, link_index) if hasattr(b, "bindings") else None
                specifics.append(f"[`{bname}`]({btarget})" if btarget else f"`{bname}`")
            generic = "Generic: " + ", ".join(specifics)
            doc = f"{doc} {generic}" if doc else generic
        lines.append(f"| {name} | {attribs} | {doc} |")

    return "\n".join(lines)


def format_type(
    dtype,
    link_index: Optional[dict] = None,
    type_children_index: Optional[dict] = None,
    show_diagrams: bool = False,
    called_by_index: Optional[dict] = None,
    page_url: Optional[str] = None,
) -> str:
    """Format a derived type section.

    The components and the binding table are labelled paragraphs; each specific
    binding's implementation follows as a ``#### type%binding`` section
    (signature, arguments, doc), also when the implementation is private and
    so absent from the module's own procedure sections.
    """
    lines = []

    lines.append(f"### {dtype.name}\n")

    doc = format_doc(dtype.doc_list, link_index)
    if doc:
        lines.append(doc)
        lines.append("")

    if show_diagrams and type_children_index is not None:
        diagram = format_inheritance_diagram(dtype, type_children_index, link_index=link_index, page_url=page_url)
        if diagram:
            lines.append("**Inheritance**\n")
            lines.append(diagram)
            lines.append("")

    if dtype.extends:
        extends_name = dtype.extends.name if hasattr(dtype.extends, "name") else str(dtype.extends)
        if link_index:
            url = link_index.get(extends_name.lower())
            if url:
                lines.append(f"**Extends**: [`{extends_name}`]({url})\n")
            else:
                lines.append(f"**Extends**: `{extends_name}`\n")
        else:
            lines.append(f"**Extends**: `{extends_name}`\n")

    if hasattr(dtype, "attribs") and dtype.attribs:
        lines.append(f"**Attributes**: {', '.join(str(a) for a in dtype.attribs)}\n")

    if dtype.variables:
        lines.append("**Components**\n")
        lines.append(format_variable_table(dtype.variables, link_index=link_index))
        lines.append("")

    if dtype.boundprocs:
        lines.append("**Type-Bound Procedures**\n")
        lines.append(format_bound_proc_table(dtype.boundprocs, link_index, dtype=dtype))
        lines.append("")
        for bp in dtype.boundprocs:
            impl = _bound_implementation(bp, dtype)
            if impl is None:
                continue
            lines.append(_with_line(format_procedure(
                impl, link_index,
                called_by_index=called_by_index,
                show_diagrams=show_diagrams,
                heading=f"{dtype.name}%{bp.name}",
                level=4,
                page_url=page_url,
                doc_list=_target_doc_list(_single_target(bp)),
            ), _implemented_in(impl, link_index)))

    return "\n".join(lines)


def _joined_docs(*doc_lists) -> list:
    """The non-empty doc lists, in order, separated by a blank line (one paragraph each)."""
    joined: list = []
    for doc_list in doc_lists:
        if not doc_list:
            continue
        if joined:
            joined.append("")
        joined.extend(doc_list)
    return joined


def format_interface(iface, link_index: Optional[dict] = None) -> str:
    """Format an interface section.

    An unnamed interface block declares one procedure per section (FORD splits
    it into one interface per procedure, each with a ``procedure``): the
    section is the procedure's, titled by the interface's name, with the
    block's doc comment and then the procedure's own. A separate module
    procedure's section ends with a link to its body in the submodule.
    """
    proc = getattr(iface, "procedure", None)
    if _is_procedure(proc):
        section = format_procedure(proc, link_index, heading=iface.name, doc_list=_target_doc_list(iface))
        return _with_line(section, _implemented_in(proc, link_index))

    lines = []
    lines.append(f"### {iface.name}\n")

    doc = format_doc(iface.doc_list, link_index)
    if doc:
        lines.append(doc)
        lines.append("")

    subs = list(iface.subroutines) if hasattr(iface, "subroutines") else []
    funcs = list(iface.functions) if hasattr(iface, "functions") else []
    if not subs and not funcs and hasattr(iface, "routines"):
        procs = list(iface.routines)
    else:
        procs = subs + funcs
    if procs:
        for proc in procs:
            lines.append(format_procedure(proc, link_index))
    elif hasattr(iface, "modprocs") and iface.modprocs:
        names = [str(mp.name) if hasattr(mp, "name") else str(mp) for mp in iface.modprocs]
        if link_index:
            linked = []
            for n in names:
                url = link_index.get(n.lower())
                if url:
                    linked.append(f"[`{n}`]({url})")
                else:
                    linked.append(f"`{n}`")
            lines.append(f"**Module procedures**: {', '.join(linked)}\n")
        else:
            lines.append(f"**Module procedures**: {', '.join(f'`{n}`' for n in names)}\n")

    return "\n".join(lines)


_ENTITY_KINDS = {
    "FortranType": "type",
    "FortranFunction": "function",
    "FortranSubroutine": "subroutine",
    "FortranInterface": "interface",
    "GenericSource": "interface",
}


def _entity_kind(obj) -> str:
    """A short kind label for a FORD entity: type, function, subroutine, interface, parameter, variable."""
    name = type(obj).__name__
    if name in _ENTITY_KINDS:
        return _ENTITY_KINDS[name]
    if hasattr(obj, "vartype"):
        return "parameter" if getattr(obj, "parameter", False) else "variable"
    if hasattr(obj, "boundprocs"):
        return "type"
    if hasattr(obj, "proctype"):
        return str(obj.proctype).lower()
    return ""


_USE_ONLY_RE = re.compile(
    r"^\s*use\b(?:\s*,\s*(?:non_)?intrinsic)?\s*(?:::)?\s*(\w+)\s*,\s*only\s*:\s*(.*)$", re.IGNORECASE
)


def _use_only_names(module) -> dict:
    """Map each name a module imports through ``use m, only: ...`` (lowercase) to (spelling, m), from its raw source."""
    raw = getattr(getattr(module, "parent", None), "raw_src", None) or ""
    text = re.sub(r"&\s*\n\s*&?", " ", raw)  # join continuation lines
    names: dict = {}
    for line in text.splitlines():
        line = line.split("!", 1)[0]
        m = _USE_ONLY_RE.match(line)
        if not m:
            continue
        used, only = m.group(1), m.group(2)
        for item in only.split(","):
            local = item.split("=>", 1)[0].strip()
            if re.fullmatch(r"\w+", local):
                names.setdefault(local.lower(), (local, used))
    return names


def _unresolved_origin(module, key: str, link_index: Optional[dict]) -> tuple:
    """The spelling and the module cell of a public name FORD could not resolve (an external module's entity).

    The module is the one the name is imported from by a ``use ..., only:`` of this module, else a used project
    module that makes the name public (a re-export chain); else ``(external)``.
    """
    spelling, owner = _use_only_names(module).get(key, (key, None))
    if owner is None:
        for used in getattr(module, "uses", None) or []:
            if key in [str(n).lower() for n in (getattr(used, "public_list", None) or [])]:
                owner = used.name
                spelling = _use_only_names(used).get(key, (spelling, None))[0]
                break
    if owner is None:
        return spelling, "(external)"
    url = link_index.get(owner.lower()) if link_index else None
    return spelling, f"[{owner}]({url})" if url else owner


def format_reexports(module, link_index: Optional[dict] = None) -> str:
    """A table of the public entities a module takes from other modules (a facade's ``use``/``public``).

    One row per name of the module's public list that is not defined in the module itself, in the order of the
    public list: the name (linked to its definition), its kind, the module defining it and its first doc paragraph.
    A name FORD cannot resolve (an external module's) is listed as external. Empty when nothing is re-exported.
    """
    public = [str(n).lower() for n in (getattr(module, "public_list", None) or [])]
    if not public:
        return ""
    found: dict = {}
    for attr in ("pub_types", "pub_procs", "pub_absints", "pub_vars"):
        for key, obj in (getattr(module, attr, None) or {}).items():
            found.setdefault(str(key).lower(), obj)
    rows = []
    seen = set()
    for key in public:
        if key in seen:
            continue
        seen.add(key)
        obj = found.get(key)
        if obj is None:
            origin = _unresolved_origin(module, key, link_index)
            rows.append(f"| `{origin[0]}` |  | {origin[1]} |  |")
            continue
        owner = getattr(obj, "parent", None)
        owner_name = getattr(owner, "name", "")
        if owner is module or owner_name.lower() == module.name.lower():
            continue
        name = getattr(obj, "name", key)
        url = None
        if link_index:
            url = link_index.get(f"{owner_name.lower()}:{name.lower()}") or link_index.get(name.lower())
        cell = f"[`{name}`]({url})" if url else f"`{name}`"
        owner_url = link_index.get(owner_name.lower()) if link_index and owner_name else None
        owner_cell = f"[{owner_name}]({owner_url})" if owner_url else owner_name
        doc = inline_doc(getattr(obj, "doc_list", None) or [], link_index)
        rows.append(f"| {cell} | {_entity_kind(obj)} | {owner_cell} | {doc} |")
    if not rows:
        return ""
    return "\n".join(["| Name | Kind | Module | Description |", "|------|------|--------|-------------|", *rows])


def format_module(
    module,
    src_root: Optional[str] = None,
    link_index: Optional[dict] = None,
    called_by_index: Optional[dict] = None,
    type_children_index: Optional[dict] = None,
    show_diagrams: bool = False,
    submodules: Optional[list] = None,
) -> str:
    """Generate a full Markdown page for a module or a submodule.

    A submodule's page also lists its separate module procedure bodies, under
    ``## Module Procedures``, each linked to its interface, and links its
    ancestor module and parent submodule. A page lists the submodules whose
    parent it is, among *submodules* (the project's).

    Args:
        module: A FORD FortranModule (or FortranSubmodule) object.
        src_root: Optional root path to strip for relative source paths.
        link_index: Optional name→URL mapping from :func:`build_entity_index`
                    used to resolve ``[[name]]`` cross-references.
        called_by_index: Optional project-wide callee→callers mapping from
                         :func:`build_called_by_index`, used for call diagrams.
        type_children_index: Optional project-wide parent→children mapping from
                             :func:`build_type_children_index`, used for
                             inheritance diagrams.
        show_diagrams: Emit Mermaid diagram blocks when True.
        submodules: Optional list of the project's FORD FortranSubmodule
                    objects, for the ``**Submodules**`` line.

    Returns:
        A string containing the complete Markdown page content.
    """
    lines = []

    lines.append("---")
    lines.append(f"title: {module.name}")
    # the right-hand outline: sections, entities and the types' bound procedures
    lines.append("outline: [2, 4]")
    lines.append("---")
    lines.append("")

    lines.append(f"# {module.name}\n")

    doc = format_doc(module.doc_list, link_index)
    if doc:
        lines.append(f"> {doc}\n")

    src_path = get_source_path(module, src_root)
    if src_path:
        lines.append(f"**Source**: `{src_path}`\n")

    ancestor = getattr(module, "ancestor_module", None)
    if hasattr(ancestor, "name"):
        lines.append(f"**Submodule of**: {_unit_link(ancestor, link_index)}\n")
    parent_submodule = getattr(module, "parent_submodule", None)
    if hasattr(parent_submodule, "name"):
        lines.append(f"**Parent submodule**: {_unit_link(parent_submodule, link_index)}\n")
    children = sorted(
        (sub for sub in (submodules or []) if _parent_unit(sub) is module), key=lambda m: m.name.lower()
    )
    if children:
        lines.append(f"**Submodules**: {', '.join(_unit_link(sub, link_index) for sub in children)}\n")

    page_url = link_index.get(module.name.lower()) if link_index else None

    if show_diagrams:
        dep_diagram = format_dependency_diagram(module, link_index=link_index, page_url=page_url)
        if dep_diagram:
            lines.append("**Dependencies**\n")
            lines.append(dep_diagram)
            lines.append("")

    reexports = format_reexports(module, link_index)
    if reexports:
        lines.append("## Re-exports\n")
        lines.append(reexports)
        lines.append("")

    bodies = module_procedures(module)
    toc_items = [f"- [{body.name}](#{slugify(body.name)})" for body in bodies]
    for dtype in module.types:
        toc_items.append(f"- [{dtype.name}](#{slugify(dtype.name)})")
    for iface in module.interfaces:
        toc_items.append(f"- [{iface.name}](#{slugify(iface.name)})")
    for sub in (module.subroutines or []):
        toc_items.append(f"- [{sub.name}](#{slugify(sub.name)})")
    for func in (module.functions or []):
        toc_items.append(f"- [{func.name}](#{slugify(func.name)})")
    if toc_items:
        lines.append("## Contents\n")
        lines.extend(toc_items)
        lines.append("")

    if bodies:
        lines.append("## Module Procedures\n")
        for body in bodies:
            lines.append(_with_line(format_procedure(
                body, link_index,
                called_by_index=called_by_index,
                show_diagrams=show_diagrams,
                page_url=page_url,
            ), _interface_of(body, link_index)))

    if module.variables:
        lines.append("## Variables\n")
        lines.append(format_variable_table(module.variables, link_index=link_index))
        lines.append("")

    if module.types:
        lines.append("## Derived Types\n")
        for dtype in module.types:
            lines.append(format_type(
                dtype, link_index,
                type_children_index=type_children_index,
                show_diagrams=show_diagrams,
                called_by_index=called_by_index,
                page_url=page_url,
            ))

    if module.interfaces:
        lines.append("## Interfaces\n")
        for iface in module.interfaces:
            lines.append(format_interface(iface, link_index))

    subs = list(module.subroutines) if module.subroutines else []
    if subs:
        lines.append("## Subroutines\n")
        for sub in subs:
            lines.append(format_procedure(
                sub, link_index,
                called_by_index=called_by_index,
                show_diagrams=show_diagrams,
                page_url=page_url,
            ))

    funcs = list(module.functions) if module.functions else []
    if funcs:
        lines.append("## Functions\n")
        for func in funcs:
            lines.append(format_procedure(
                func, link_index,
                called_by_index=called_by_index,
                show_diagrams=show_diagrams,
                page_url=page_url,
            ))

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Mermaid diagram generation
# ---------------------------------------------------------------------------

def _mid(name: str) -> str:
    """Return a Mermaid node declaration with a quoted label: id["label"]."""
    return f'{name}["{name}"]'


def relative_href(url: str, page_url: str) -> str:
    """The href of *url* (an absolute site path, e.g. ``/api/src/lib/m#x``) from the page at *page_url*.

    A link inside a Mermaid SVG is not rewritten by VitePress, so an absolute ``/api/...`` path would miss the
    site's base (``/<repo>/`` on GitHub Pages). A page-relative href works under any base: ``#x`` on the same page,
    else the relative path with ``.html`` (the file VitePress writes, served with or without clean URLs).
    """
    path, _, frag = url.partition("#")
    page = page_url.partition("#")[0]
    anchor = f"#{frag}" if frag else ""
    if path == page:
        return anchor or "#"
    rel = posixpath.relpath(path, posixpath.dirname(page) or "/")
    return f"{rel}.html{anchor}"


def _click_lines(targets: dict, page_url: Optional[str]) -> list:
    """Mermaid ``click`` lines making nodes links: *targets* maps a node id to its absolute URL (or None)."""
    if not page_url:
        return []
    lines = []
    for node, url in targets.items():
        if url:
            lines.append(f'  click {node} href "{relative_href(url, page_url)}" "{node}"')
    return lines


def build_called_by_index(project) -> dict[str, list[str]]:
    """Build a project-wide mapping: callee name (lower) → list of caller names.

    Inverts all ``proc.calls`` relationships so that each procedure knows
    which other procedures call it, those of submodules included.
    """
    index: dict[str, list[str]] = {}
    units = sorted(project.modules, key=lambda m: m.name.lower())
    units += sorted(getattr(project, "submodules", None) or [], key=lambda m: m.name.lower())
    for module in units:
        procs = list(module.subroutines or []) + list(module.functions or []) + module_procedures(module)
        for proc in procs:
            for called in getattr(proc, "calls", None) or []:
                if hasattr(called, "name"):
                    callee = called.name.lower()
                elif isinstance(called, str):
                    # Unresolved call chain: take the last dotted component
                    callee = called.lower().split("%")[-1]
                else:
                    continue
                index.setdefault(callee, []).append(proc.name)
    return index


def build_type_children_index(project) -> dict[str, list[str]]:
    """Build a project-wide mapping: parent type name (lower) → child type names."""
    index: dict[str, list[str]] = {}
    for module in project.modules:
        for dtype in module.types:
            if dtype.extends and hasattr(dtype.extends, "name"):
                index.setdefault(dtype.extends.name.lower(), []).append(dtype.name)
    return index


def format_dependency_diagram(module, link_index: Optional[dict] = None, page_url: Optional[str] = None) -> str:
    """Return a Mermaid graph block showing which modules this module uses.

    With *link_index* and *page_url* (the page the diagram is on), each used
    module that has a page is a link to it.
    Returns an empty string if the module has no USE dependencies.
    """
    uses = getattr(module, "uses", None)
    if not uses:
        return ""
    deps = sorted(u.name for u in uses if hasattr(u, "name"))
    if not deps:
        return ""
    lines = ["```mermaid", "graph LR"]
    for dep in deps:
        lines.append(f"  {_mid(module.name)} --> {_mid(dep)}")
    if link_index:
        lines.extend(_click_lines({dep: link_index.get(dep.lower()) for dep in deps}, page_url))
    lines.append("```")
    return "\n".join(lines)


def format_inheritance_diagram(
    dtype, type_children_index: dict, link_index: Optional[dict] = None, page_url: Optional[str] = None
) -> str:
    """Return a Mermaid class diagram showing direct inheritance around a type.

    With *link_index* and *page_url*, the parent and child types are links.

    Shows the parent type (if any) and all known child types.
    Returns an empty string when the type has neither.
    """
    has_parent = bool(dtype.extends and hasattr(dtype.extends, "name"))
    children = type_children_index.get(dtype.name.lower(), [])
    if not has_parent and not children:
        return ""
    lines = ["```mermaid", "classDiagram"]
    if has_parent:
        lines.append(f"  {dtype.extends.name} <|-- {dtype.name}")
    for child in sorted(children):
        lines.append(f"  {dtype.name} <|-- {child}")
    if link_index:
        others = ([dtype.extends.name] if has_parent else []) + sorted(children)
        lines.extend(_click_lines({n: link_index.get(n.lower()) for n in others}, page_url))
    lines.append("```")
    return "\n".join(lines)


def format_call_diagram(
    proc, called_by_index: dict, link_index: Optional[dict] = None, page_url: Optional[str] = None
) -> str:
    """Return a Mermaid flowchart showing calls to and from a procedure.

    Callers of *proc* flow into the central node; callees flow out.
    Returns an empty string when no call relationships are found.

    The graph runs left to right: callers, procedure, callees are at most three
    columns, so its width stays bounded however many callers or callees there
    are (top-down, they would sit side by side and a wide fan would be shrunk to
    the page width until its labels are unreadable).

    The procedure is marked with the class ``focus`` (``classDef focus``): a
    thicker border and a bold label, no colours, so the node keeps the text
    contrast of whatever Mermaid theme renders it. A site colours it in its own
    stylesheet, e.g. ``.mermaid .node.focus rect { fill: ... !important }``.

    With *link_index* and *page_url* (the page the diagram is on), every other
    node that has a section is a link to it.
    """
    calls = [c for c in (getattr(proc, "calls", None) or []) if hasattr(c, "name")]
    callers = called_by_index.get(proc.name.lower(), [])
    if not calls and not callers:
        return ""
    lines = ["```mermaid", "flowchart LR"]
    for caller in sorted(callers):
        lines.append(f"  {_mid(caller)} --> {_mid(proc.name)}")
    for called in sorted(calls, key=lambda c: c.name):
        lines.append(f"  {_mid(proc.name)} --> {_mid(called.name)}")
    lines.append("  classDef focus stroke-width:3px,font-weight:bold")
    lines.append(f"  class {proc.name} focus")
    if link_index:
        targets = {c: link_index.get(c.lower()) for c in sorted(callers) if c != proc.name}
        targets.update({c.name: _proc_url(c, link_index) for c in calls if c.name != proc.name})
        lines.extend(_click_lines(targets, page_url))
    lines.append("```")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Sidebar generation
# ---------------------------------------------------------------------------

def generate_sidebar(
    modules: list,
    src_root: Optional[str] = None,
    api_prefix: str = "/api/",
    mirror_sources: bool = False,
    submodules: Optional[list] = None,
) -> list:
    """Generate VitePress sidebar items grouped by source directory structure.

    With ``mirror_sources=False`` modules are grouped by the human-readable
    classification from :func:`_classify_module` (e.g. 'Library / penf').
    With ``mirror_sources=True`` the group name is the actual source directory
    path (e.g. 'src/lib', 'src/tests'), mirroring the output layout.

    Args:
        modules: List of FORD FortranModule objects.
        src_root: Optional root path for relative path computation.
        api_prefix: URL prefix for sidebar links (default: '/api/').
        mirror_sources: If True, group by real source directory path and
            include it in link paths to match the mirrored output layout.
        submodules: FORD FortranSubmodule objects: each is nested under its
            parent's item (its parent submodule, else its ancestor module),
            collapsed, so a group's top level lists the modules a user can
            ``use``. A submodule whose parent is not in the sidebar is a
            top-level item of its own group.

    Returns:
        A list of sidebar group dicts suitable for VitePress config.
    """
    prefix = api_prefix.rstrip("/")
    groups: dict[str, list] = {}
    nodes: dict[str, dict] = {}

    def item(unit) -> dict:
        return {"text": unit.name, "link": f"{prefix}/{_module_rel_url(unit, src_root, mirror_sources)}"}

    def group_of(unit) -> str:
        path = get_source_path(unit, src_root)
        return str(Path(path).parent) if mirror_sources else _classify_module(path)

    for module in modules:
        node = item(module)
        nodes[module.name.lower()] = node
        groups.setdefault(group_of(module), []).append(node)

    submodules = sorted(submodules or [], key=lambda m: m.name.lower())
    for submodule in submodules:
        nodes[submodule.name.lower()] = item(submodule)
    for submodule in submodules:
        node = nodes[submodule.name.lower()]
        parent = _parent_unit(submodule)
        parent_node = nodes.get(parent.name.lower()) if parent is not None else None
        if parent_node is None:
            groups.setdefault(group_of(submodule), []).append(node)
        else:
            parent_node.setdefault("items", []).append(node)
            parent_node["collapsed"] = True

    def sort_items(items: list) -> list:
        for node in items:
            if "items" in node:
                node["items"] = sort_items(node["items"])
        return sorted(items, key=lambda n: n["text"])

    sidebar_items = []
    for group_name in sorted(groups.keys()):
        sidebar_items.append({
            "text": group_name,
            "collapsed": True,
            "items": sort_items(groups[group_name]),
        })

    return sidebar_items


def _parent_unit(submodule):
    """A submodule's parent program unit: its parent submodule, else its ancestor module (None if unresolved)."""
    for attr in ("parent_submodule", "ancestor_module"):
        parent = getattr(submodule, attr, None)
        if parent is not None and hasattr(parent, "name"):
            return parent
    return None


def _classify_module(path: str) -> str:
    """Classify a module into a sidebar group based on its source path.

    Recognizes common Fortran project layouts:
      - src/app/<name>/...  -> 'Applications / NAME'
      - src/lib/<name>/...  -> 'Library / name'
      - src/<name>/...      -> 'name'
      - anything else       -> 'Other'
    """
    parts = Path(path).parts

    # Find 'src' in path and work from there
    try:
        src_idx = list(parts).index("src")
        after_src = parts[src_idx + 1:]
    except ValueError:
        # No 'src' directory -- use first two components
        after_src = parts[:2] if len(parts) >= 2 else parts

    if len(after_src) >= 2:
        category = after_src[0].lower()
        name = after_src[1]
        if category == "app":
            return f"Applications / {name.upper()}"
        elif category == "lib":
            return f"Library / {name}"
        else:
            return f"{category} / {name}"
    elif len(after_src) == 1:
        return after_src[0]

    return "Other"


# ---------------------------------------------------------------------------
# Main generation entry point
# ---------------------------------------------------------------------------

MANIFEST_NAME = ".formal-manifest.json"


def prune_stale(output_dir: Path, written: list) -> list:
    """Remove the files a previous run wrote into *output_dir* that this run did not, then record this run's files.

    The previous run's files are read from the manifest (``.formal-manifest.json``) it left; a file FORMAL never
    wrote is never touched, and nothing outside *output_dir* is. Directories emptied by a removal are removed. Returns
    the removed paths. Without a manifest (a first run, or an output an older FORMAL wrote) nothing is removed.
    """
    root = output_dir.resolve()
    manifest = output_dir / MANIFEST_NAME
    current = sorted({str(Path(f).resolve().relative_to(root)) for f in written})
    previous: list = []
    if manifest.is_file():
        try:
            previous = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = []
    removed = []
    for rel in previous:
        if not isinstance(rel, str) or rel in current:
            continue
        path = (root / rel).resolve()
        if root not in path.parents or not path.is_file():
            continue
        path.unlink()
        removed.append(path)
        parent = path.parent
        while parent != root and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    manifest.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return removed


def generate(
    project_file: Path,
    output_dir: Path,
    api_prefix: str = "/api/",
    src_root: Optional[str] = None,
    mirror_sources: bool = False,
    diagrams: bool = False,
    verbose: bool = True,
) -> dict[str, Any]:
    """Generate VitePress API documentation from a FORD project file.

    This is the main entry point for programmatic usage.

    Args:
        project_file: Path to FORD project file (.md with metadata header).
        output_dir: Directory to write generated .md files into.
        api_prefix: URL prefix for API links in sidebar (default: '/api/').
        src_root: Root path to strip from source file paths. If None, auto-detected.
        mirror_sources: If True, reproduce the source directory tree inside
            *output_dir* (e.g. ``api/src/lib/penf.md``) instead of placing
            all files flat at the top level.
        diagrams: If True, embed Mermaid dependency, inheritance, and call-graph
            diagrams in each module page (requires vitepress-plugin-mermaid).
        verbose: Print progress to stdout.

    Returns:
        A dict with keys: 'modules' (count), 'submodules' (count), 'files'
        (list of written paths), 'sidebar' (the sidebar data structure).
    """
    if verbose:
        print(f"Loading FORD project from {project_file}...")

    project = load_project(project_file)
    modules = sorted(project.modules, key=lambda m: m.name)
    submodules = sorted(getattr(project, "submodules", None) or [], key=lambda m: m.name)

    if verbose:
        print(f"Found {len(modules)} modules, {len(submodules)} submodules")

    link_index = build_entity_index(
        project, api_prefix, src_root=src_root, mirror_sources=mirror_sources
    )

    called_by_idx = build_called_by_index(project) if diagrams else None
    type_children_idx = build_type_children_index(project) if diagrams else None

    output_dir.mkdir(parents=True, exist_ok=True)
    written_files = []

    # Generate per-module and per-submodule pages
    for module in modules + submodules:
        md = format_module(
            module,
            src_root=src_root,
            link_index=link_index,
            called_by_index=called_by_idx,
            type_children_index=type_children_idx,
            show_diagrams=diagrams,
            submodules=submodules,
        )
        if mirror_sources:
            src_path = get_source_path(module, src_root)
            src_subdir = Path(src_path).parent
            out_subdir = output_dir / src_subdir
            out_subdir.mkdir(parents=True, exist_ok=True)
        else:
            out_subdir = output_dir
        out_file = out_subdir / f"{module.name}.md"
        out_file.write_text(md, encoding="utf-8")
        written_files.append(out_file)
        if verbose:
            print(f"  -> {out_file}")

    # Generate sidebar JSON
    sidebar = generate_sidebar(
        modules, src_root=src_root, api_prefix=api_prefix, mirror_sources=mirror_sources, submodules=submodules
    )

    sidebar_file = output_dir / "_sidebar.json"
    sidebar_file.write_text(json.dumps(sidebar, indent=2), encoding="utf-8")
    written_files.append(sidebar_file)
    if verbose:
        print(f"  -> {sidebar_file}")

    # Generate index page: the project file's body as its introduction
    index_file = output_dir / "index.md"
    index_file.write_text(format_index(sidebar, load_project_body(project_file), link_index), encoding="utf-8")
    written_files.append(index_file)
    if verbose:
        print(f"  -> {index_file}")

    removed = prune_stale(output_dir, written_files)
    if verbose:
        for path in removed:
            print(f"  removed stale {path}")
        print(f"\nDone! Generated {len(modules)} module pages, {len(submodules)} submodule pages in {output_dir}/")

    return {
        "modules": len(modules),
        "submodules": len(submodules),
        "files": written_files,
        "sidebar": sidebar,
        "removed": removed,
    }
