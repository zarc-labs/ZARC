"""Load the controlled registers that drive the public portal.

Every count and list the site publishes is read from these files at build
time. Narrative text may summarise them, but the registers remain the
authority and the generator refuses to build when they disagree.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import csv
import html
import json
from pathlib import Path
import re
import subprocess
try:
    import tomllib
except ImportError:  # tomllib is 3.11+; pyproject.toml declares a lower floor
    tomllib = None

from engineering.tooling.governance.approval_vocabulary import (
    DECISION_CLASS_VOCABULARY,
    FORMAL_APPROVAL_STATES,
)

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "docs/requirements"
ARCH = ROOT / "docs/architecture"
SITE = "https://zarc-labs.github.io/ZARC"
REPO = "https://github.com/zarc-labs/ZARC"


def _project_version_as_text(path: Path) -> str:
    """Read the authority from the ``[project]`` table without a TOML parser.

    Only used where ``tomllib`` is absent: ``pyproject.toml`` declares 3.10 as the
    floor and that interpreter ships no standard TOML reader. The read is scoped to
    the ``[project]`` table and gated on the declared distribution name, so a
    ``version`` key in another table cannot be mistaken for the authority, and it
    refuses rather than guessing when the authority is unreadable. This is the same
    derivation ``engineering.local_exchange`` uses for the same reason.
    """
    header = re.compile(r"\[([^\]]+)\]")
    entry = re.compile(r"\s*(name|version)\s*=\s*[\"']([^\"']*)[\"']\s*$")
    table = None
    name = version = None
    for line in path.read_text(encoding="utf-8").splitlines():
        found = header.fullmatch(line.strip())
        if found:
            table = found.group(1)
            continue
        if table != "project":
            continue
        found = entry.fullmatch(line)
        if found:
            name, version = (found.group(2), version) if found.group(1) == "name" else (name, found.group(2))
    if version is None:
        raise RuntimeError(f"no [project] version in {path}")
    if name != "zarc-engineering":
        raise RuntimeError(f"{path} does not declare the zarc-engineering project")
    return version


if tomllib is None:
    VERSION = _project_version_as_text(ROOT / "pyproject.toml")
else:
    with (ROOT / "pyproject.toml").open("rb") as _pyproject:
        VERSION = tomllib.load(_pyproject)["project"]["version"]
# The product release and the SRS edition are separate axes. README.md states it
# ("The software version ... is independent of the requirements revision") and
# tests/test_version_authority_reconciliation.py enforces it, with the native
# project version as the edition's authority. Composing this label from VERSION
# paired the historical commit with a tag name that never existed at it.
with (ARCH / "baseline.json").open(encoding="utf-8") as _baseline:
    _BASELINE_RECORD = json.load(_baseline)
TAG = str(_BASELINE_RECORD["requirements_baseline"]["previous_tag"])
_NATIVE_EDITION_RE = re.compile(r"project\(\s*ZarcNative\s+VERSION\s+(\d+\.\d+\.\d+)")
RELEASE_STEM_RE = re.compile(r"\d+\.\d+\.\d+")


def srs_edition(root: Path = ROOT) -> str:
    """The SRS edition named by the native project version; "" when unreadable."""
    match = _NATIVE_EDITION_RE.search(
        (root / "src" / "runtime" / "core" / "CMakeLists.txt").read_text(encoding="utf-8"))
    return match.group(1) if match else ""


SCOPES = {
    "H0": ("Local input check", "Run a synthetic, local, read-only scenario on the declared host."),
    "H1": ("Independent handoff", "Add an authorized input, an independent recipient, a controlled change, a matched comparison and a demonstrated exit."),
    "D": ("Stable specification", "Publish an independently implementable specification and test kit with versioning, governance and independent results."),
    "LAB": ("Embedded reference", "Approve exact targets, native providers, workloads and allocated limits; keep physical and simulated evidence distinct."),
    "P": ("Deployment profile", "Approve the exact application, interfaces, market, responsibilities and deciding evidence."),
    "PORT": ("Portfolio outcome", "Approve the programme scope, sampled configurations and claim criteria."),
    "R": ("Formal recognition", "Select an external route and meet its applicable rules, funding and maintenance conditions."),
}

GATES = [
    ("G0", "Approve scope, exact allocations and prerequisites before implementation or testing."),
    ("G1", "Verify bounded functional behaviour and declared reference measurements."),
    ("G2", "Verify allocated portability, tooling and lifecycle properties."),
    ("G3", "Verify the selected integration and peers using the required independence."),
    ("G4", "Complete applicable domain assurance evidence and authority review."),
    ("G5", "Approve the release evidence pack and the exact claim scope."),
]


@dataclass(frozen=True)
class Source:
    key: str
    publisher: str
    title: str
    date: str
    url: str
    scope: str


SOURCES = [
    Source("UNECE21", "UNECE", "Three landmark UN vehicle regulations enter into force", "5 February 2021",
           "https://unece.org/sustainable-development/press/three-landmark-un-vehicle-regulations-enter-force",
           "Cybersecurity and software-update obligations for vehicle type approval."),
    Source("UNECE", "UNECE", "Vehicle regulations (WP.29)", "Accessed 4 December 2026",
           "https://unece.org/transport/vehicle-regulations",
           "The international vehicle-regulation framework, including regional harmonisation."),
    Source("ISO26262", "ISO", "ISO 26262-1:2018 — Road vehicles: functional safety", "2018",
           "https://www.iso.org/standards.html",
           "Functional-safety vocabulary and lifecycle expectations cited without claiming conformity."),
    Source("ISO21434", "ISO/SAE", "ISO/SAE 21434:2021 — Road vehicles: cybersecurity engineering", "2021",
           "https://www.iso.org/standards.html",
           "Cybersecurity engineering context cited without claiming conformity."),
    Source("AIACT", "European Union", "Regulation (EU) 2024/1689 (Artificial Intelligence Act)", "2024",
           "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
           "Risk-based rules for AI systems; ZARC treats AI as advisory only."),
    Source("EC", "European Commission", "Automotive industry", "Accessed 4 December 2026",
           "https://single-market-economy.ec.europa.eu/sectors/automotive-industry_en",
           "European automotive policy context."),
    Source("VDA25", "VDA", "The future of the vehicle lies in the code", "2025",
           "https://www.vda.de/en/news/articles/2025/the-future-of-the-vehicle-lies-in-the-code",
           "German industry position on integrated software architecture and integration effort."),
    Source("SPICE", "VDA QMC", "Automotive SPICE", "Accessed 4 December 2026",
           "https://vda-qmc.de/en/automotive-spice/",
           "Process-assessment model for automotive software development."),
    Source("SDV", "Eclipse Foundation", "Eclipse SDV — open source automotive software platform", "Accessed 4 December 2026",
           "https://eclipsesdv.org/",
           "Open collaboration on software-defined vehicle building blocks."),
    Source("SCORE", "Eclipse Foundation", "Eclipse S-CORE — Safe Open Vehicle Core", "Accessed 4 December 2026",
           "https://eclipse.dev/score/",
           "Open vehicle-core project; a peer activity, not a ZARC dependency."),
    Source("SOVD", "Eclipse Foundation", "Eclipse OpenSOVD", "Accessed 4 December 2026",
           "https://projects.eclipse.org/projects/automotive.opensovd",
           "Open-source implementation of the SOVD diagnostic standard; an interop reference."),
    Source("AUTOSAR", "AUTOSAR", "AUTOSAR standards", "Accessed 4 December 2026",
           "https://autosar.org/",
           "Classic and Adaptive platform specifications; ZARC interop targets."),
    Source("COVESA", "COVESA", "Connected Vehicle Systems Alliance", "Accessed 4 December 2026",
           "https://covesa.global/",
           "Vehicle interface and signal standards, including SOME/IP and VSS."),
    Source("SOAFEE", "SOAFEE", "Scalable Open Architecture for Embedded Edge", "Accessed 4 December 2026",
           "https://soafee.io/",
           "Cloud-native software-defined vehicle architecture initiative."),
    Source("ASAM", "ASAM", "ASAM standards", "Accessed 4 December 2026",
           "https://www.asam.net/standards/",
           "Measurement, calibration, diagnostics and simulation standards."),
    Source("JAMA", "JAMA", "Japan Automobile Manufacturers Association", "Accessed 4 December 2026",
           "https://www.jama-english.jp/",
           "Regional industry starting point, not a claim about a specific programme."),
    Source("MIIT", "MIIT, China", "Ministry of Industry and Information Technology", "Accessed 4 December 2026",
           "https://www.miit.gov.cn/",
           "Regional policy starting point, not a claim about a specific programme."),
    Source("NHTSA", "NHTSA, United States", "National Highway Traffic Safety Administration", "Accessed 4 December 2026",
           "https://www.nhtsa.gov/",
           "Regional safety-authority starting point, not a claim about a specific programme."),
]

SOURCE_BY_KEY = {source.key: source for source in SOURCES}


@dataclass
class View:
    view_id: str
    slug: str
    name: str
    stakeholders: str
    concerns: str
    svg: str
    mmd: str


@dataclass
class Adr:
    adr_id: str
    title: str
    decision: str
    requirements: str
    rejected: str
    filename: str


@dataclass
class Risk:
    risk_id: str
    title: str
    probability: str
    impact: str
    mitigation: str
    trigger: str
    owner: str
    anchor: str


@dataclass
class Technology:
    group: str
    name: str
    role: str
    evidence: str
    licence: str
    verdict: str
    source: str
    status: str


@dataclass
class Site:
    checkout: str
    commit_date: str
    tag_commit: str
    approval: dict
    manifest: dict
    historical_counts: dict
    historical_baseline: str
    architecture_baseline: dict
    candidate_links_by_id: dict
    requirements: list[dict]
    clauses: list[dict]
    needs: list[dict]
    vocabulary: list[dict]
    trace: list[dict]
    capabilities: list[dict]
    components: list[dict]
    interfaces: list[dict]
    allocations: list[dict]
    mappings: list[dict]
    views: list[View]
    adrs: list[Adr]
    risks: list[Risk]
    technologies: list[Technology]
    readiness: list[dict]
    freeze: list[dict]
    adr_meta: dict
    requirement_by_id: dict = field(init=False)
    need_by_id: dict = field(init=False)
    trace_by_id: dict = field(init=False)
    allocation_by_id: dict = field(init=False)
    clauses_by_parent: dict = field(init=False)
    capability_by_id: dict = field(init=False)
    component_by_id: dict = field(init=False)
    need_requirements: dict = field(init=False)
    scope_counts: Counter = field(init=False)
    family_counts: Counter = field(init=False)
    profile_counts: Counter = field(init=False)
    method_counts: Counter = field(init=False)
    disposition_counts: Counter = field(init=False)
    merge_commit: str = ""
    merge_pr: str = ""
    source_state: str = "CLEAN"

    def __post_init__(self) -> None:
        self.requirement_by_id = _index(self.requirements, "ID", "requirements")
        self.need_by_id = _index(self.needs, "ID", "needs")
        self.trace_by_id = _index(self.trace, "Requirement_ID", "trace")
        self.allocation_by_id = _index(self.allocations, "Requirement_ID", "allocations")
        self.clauses_by_parent = defaultdict(list)
        for clause in self.clauses:
            self.clauses_by_parent[clause["Parent_ID"]].append(clause)
        self.capability_by_id = _index(self.capabilities, "Capability_ID", "capabilities")
        self.component_by_id = _index(self.components, "Component_ID", "components")
        self.need_requirements = defaultdict(list)
        for row in self.requirements:
            for need in _split(row["Stakeholder_needs"]):
                self.need_requirements[need].append(row["ID"])
        # A requirement that cites a need the catalogue does not define would
        # silently disappear from the need listings; it is a defect, not a gap.
        unknown = sorted(set(self.need_requirements) - set(self.need_by_id))
        if unknown:
            raise ValueError(f"requirements cite undefined stakeholder needs: {unknown[:5]}")
        self.scope_counts = Counter(row["Scope"] for row in self.requirements)
        self.family_counts = Counter(_family(row["ID"]) for row in self.requirements)
        self.profile_counts = Counter(row["Profile"] for row in self.requirements)
        self.method_counts = Counter(row["Verification_method"] for row in self.requirements)
        self.disposition_counts = Counter(row["Disposition"] for row in self.allocations)

    @property
    def requirements_status(self) -> str:
        return "approved" if self.approval["decision"]["status"] == "APPROVED" else "pending approval"

    @property
    def licence_url(self) -> str:
        """The licence at the published revision, not at a moving branch."""
        return f"{REPO}/blob/{self.checkout}/LICENSE"

    @property
    def maintainer_status(self) -> str:
        return self.architecture_baseline.get("maintainer_approval", {}).get("status", "NOT RECORDED")

    @property
    def maintainer_decision_class(self) -> str:
        """Which vocabulary the maintainer record speaks: a direction or a signature.

        The owner's 2026-12-08 direction and a formally signed baseline approval
        are different acts. `approval_vocabulary` keeps the two token sets apart,
        and the portal publishes them as two separate claims.
        """
        return self.architecture_baseline.get("maintainer_approval", {}).get("decision_class", "NOT RECORDED")

    @property
    def publication_metadata(self) -> dict[str, str]:
        decision = self.approval["decision"]
        return {
            "zarc-source-revision": self.checkout,
            "zarc-requirements-revision": decision["baseline"],
            "zarc-requirements-approval": decision["status"],
            "zarc-architecture-revision": self.architecture_baseline["architecture_baseline"],
            "zarc-independent-acceptance": decision["acceptance_evidence"],
            "zarc-maintainer-decision": self.maintainer_status,
            "zarc-maintainer-decision-class": self.maintainer_decision_class,
            "zarc-maintainer-reviewed-revision": self.architecture_baseline.get("maintainer_approval", {}).get("reviewed_commit", "NOT RECORDED"),
            "zarc-source-working-tree": self.source_state,
        }

    @property
    def counts(self) -> dict:
        return {
            "requirements": len(self.requirements),
            "clauses": len(self.clauses),
            "needs": len(self.needs),
            "activation": sum(1 for row in self.vocabulary if row["Kind"] == "activation"),
            "qualifiers": sum(1 for row in self.vocabulary if row["Kind"] == "qualifier"),
            "capabilities": len(self.capabilities),
            "components": len(self.components),
            "interfaces": len(self.interfaces),
            "views": len(self.views),
            "adrs": len(self.adrs),
            "risks": len(self.risks),
            "scopes": len(self.scope_counts),
            # The verification register records the verification state; the
            # requirement row duplicates it, so it is reconciled, not trusted.
            "evidence_run": sum(1 for row in self.trace if row["Evidence"] != "NOT RUN"),
            "allocated": sum(1 for row in self.requirements if row["ID"] in self.allocation_by_id),
            "trace": len(self.trace),
            "mappings": len(self.mappings),
        }


def _index(rows: list[dict], key: str, label: str) -> dict:
    """Index rows by a controlled identity; a repeated identity is a defect."""
    result = {}
    for row in rows:
        identifier = row[key]
        if identifier in result:
            raise ValueError(f"{label}: duplicate identity {identifier}")
        result[identifier] = row
    return result


def _split(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[;,]", value) if part.strip()]


def _family(identifier: str) -> str:
    parts = identifier.split("-")
    return parts[1] if len(parts) > 2 else "OTHER"


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def _historical_manifest(commit: str) -> dict:
    """Read the requirements manifest as it existed at `commit`.

    Earlier baselines lived under a version-named directory, so the manifest path
    is resolved from that commit's own tree rather than assumed from today's layout.
    """
    names = _git("ls-tree", "-r", "--name-only", commit, "--", "docs/requirements").splitlines()
    hits = [n for n in names if n.endswith("/manifest.json")]
    if len(hits) != 1:
        raise ValueError(
            f"previous baseline {commit[:12]} declares {len(hits)} requirements manifests: {hits}"
        )
    return json.loads(_git("show", f"{commit}:{hits[0]}"))


def _cells(line: str) -> list[str]:
    """Split a pipe-table row; `\\|` is content and a trailing pipe is not a cell."""
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return [cell.replace("\\|", "|").strip() for cell in re.split(r"(?<!\\)\|", text)]


def _row(header: list[str], cells: list[str], source: str) -> dict:
    """A table row; a row whose width differs from its header is a defect, not padding."""
    if len(cells) != len(header):
        raise ValueError(f"{source}: row has {len(cells)} cells, header has {len(header)}")
    return dict(zip(header, cells))


def _parse_table_after(lines: list[str], heading: str) -> list[dict]:
    """Read the first pipe table after an exact '##' heading."""
    start = None
    for index, line in enumerate(lines):
        if line.strip() == heading:
            start = index + 1
            break
    if start is None:
        return []
    rows = []
    header = None
    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith("## ") and header is not None:
            break
        if not stripped.startswith("|"):
            if header is not None:
                break
            continue
        cells = _cells(stripped)
        if header is None:
            header = cells
        elif set("".join(cells)) <= set("-: "):
            continue
        else:
            rows.append(_row(header, cells, heading))
    return rows


def _parse_all_tables(lines: list[str], first_header: str) -> list[tuple[str, list[dict]]]:
    """Read every pipe table whose header starts with first_header, with its section."""
    tables = []
    group = ""
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if line.startswith("## "):
            group = line[3:].strip()
            group = re.sub(r"^\d+\.\s*", "", group)
        if line.startswith(first_header):
            header = _cells(line)
            rows = []
            index += 1
            while index < len(lines) and lines[index].strip().startswith("|"):
                cells = _cells(lines[index].strip())
                if not set("".join(cells)) <= set("-: "):
                    rows.append(_row(header, cells, group or first_header))
                index += 1
            tables.append((group, rows))
            continue
        index += 1
    return tables


def _load_views(site: Site) -> list[View]:
    text = (ARCH / "views/README.md").read_text(encoding="utf-8").splitlines()
    views = []
    for line in text:
        if not line.startswith("| VIEW-"):
            continue
        cells = _cells(line)
        if len(cells) < 5:
            raise ValueError(f"views/README.md: view row has {len(cells)} cells")
        view_id, source, _rendered, stakeholders, concerns = cells[:5]
        slug = source.removesuffix(".mmd")
        name = slug[len(view_id) + 1:].replace("-", " ")
        name = re.sub(r"\b(ai|hpc|sil|hil|can|sovd)\b", lambda m: m.group(1).upper(), name)
        name = name[:1].upper() + name[1:]
        views.append(View(view_id, slug, name, stakeholders, concerns, slug + ".svg", source))
    return views


def _load_adrs(site: Site) -> tuple[list[Adr], dict]:
    meta = {}
    readme = (ARCH / "adr/README.md").read_text(encoding="utf-8").splitlines()
    for line in readme:
        if not line.startswith("| [ADR-"):
            continue
        cells = _cells(line)
        if len(cells) < 4:
            raise ValueError(f"adr/README.md: decision row has {len(cells)} cells")
        match = re.search(r"ADR-\d{4}", cells[0])
        if not match:
            continue
        if match.group(0) in meta:
            raise ValueError(f"adr/README.md: duplicate decision {match.group(0)}")
        meta[match.group(0)] = {"decision": cells[1], "requirements": cells[2], "rejected": cells[3]}
    adrs = []
    for path in sorted((ARCH / "adr").glob("ADR-*.md")):
        heading = path.read_text(encoding="utf-8").splitlines()[0]
        match = re.match(r"#\s+(ADR-\d{4})\s+-\s+(.+)", heading)
        if not match:
            raise ValueError(f"ADR heading malformed: {path.name}")
        adr_id, title = match.groups()
        if adr_id not in meta:
            raise ValueError(f"{path.name} has no indexed decision record in adr/README.md")
        adrs.append(Adr(adr_id, title, meta[adr_id]["decision"], meta[adr_id]["requirements"],
                        meta[adr_id]["rejected"], path.name))
    return adrs, meta


def _load_risks() -> list[Risk]:
    text = (ARCH / "23-risks.md").read_text(encoding="utf-8").splitlines()
    risks = []
    for line in text:
        if not line.startswith("| RISK-"):
            continue
        cells = _cells(line)
        if len(cells) != 8:
            raise ValueError(f"23-risks.md: risk row has {len(cells)} cells: {cells[0]}")
        risks.append(Risk(*cells))
    return risks


def _tech_url(source: str) -> str:
    first = source.split(",")[0].strip()
    if first.startswith("http"):
        return first
    if " " in first or "." not in first:
        return ""
    return "https://" + first


def _load_technology() -> list[Technology]:
    lines = (ARCH / "16-technology-evaluation.md").read_text(encoding="utf-8").splitlines()
    technologies = []
    for group, rows in _parse_all_tables(lines, "| Technology | Role |"):
        for row in rows:
            technologies.append(Technology(
                group=group,
                name=row.get("Technology", ""),
                role=row.get("Role", ""),
                evidence=row.get("Evidence", ""),
                licence=row.get("Licence", ""),
                verdict=row.get("Verdict", ""),
                source=_tech_url(row.get("Source", "")),
                status=row.get("Status", ""),
            ))
    return technologies


def _load_readiness() -> tuple[list[dict], list[dict]]:
    lines = (ARCH / "27-readiness.md").read_text(encoding="utf-8").splitlines()
    summary = _parse_table_after(lines, "## 1. Readiness summary")
    freeze = []
    for line in lines:
        if not re.match(r"\|\s*F\d+\s*\|", line):
            continue
        cells = _cells(line)
        if len(cells) != 4:
            raise ValueError(f"27-readiness.md: freeze row has {len(cells)} cells: {cells[0]}")
        freeze.append({"id": cells[0], "criterion": cells[1], "evidence": cells[2], "status": cells[3]})
    return summary, freeze


def _merge_facts() -> tuple[str, str]:
    readme = (ARCH / "README.md").read_text(encoding="utf-8")
    commit = re.search(r"merged in draft state as `([0-9a-f]{7,40})`", readme)
    pr = re.search(r"PR #(\d+)", readme)
    return (commit.group(1) if commit else ""), (pr.group(1) if pr else "")


MERMAID_LABEL = re.compile(r'"([^"]*)"')


def _label_fragments(source: str) -> list[str]:
    """Quoted Mermaid labels, split where the source declares a line break."""
    fragments = []
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("%%"):
            continue
        for match in MERMAID_LABEL.finditer(stripped):
            fragments.extend(part.strip() for part in re.split(r"<br\s*/?>", match.group(1))
                            if part.strip())
    return fragments


def _rendered_text(svg: str) -> str:
    """The visible text of an SVG, with styles, tags and entities resolved."""
    visible = re.sub(r"<style\b.*?</style\s*>", " ", svg, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", visible)).split())


def load() -> Site:
    approval = json.loads((BASELINE / "approval.json").read_text(encoding="utf-8"))
    manifest = json.loads((BASELINE / "manifest.json").read_text(encoding="utf-8"))
    architecture_baseline = json.loads((ARCH / "baseline.json").read_text(encoding="utf-8"))
    # The previous requirements baseline is addressed by the commit recorded in the
    # architecture baseline record, not by a tag: that tag namespace was retired
    # before the 1.0.0 release, so no tag exists to resolve.
    historical_commit = architecture_baseline["requirements_baseline"]["previous_tag_commit"]
    historical_manifest = _historical_manifest(historical_commit)
    candidate_register = ROOT / "docs/design/engineering-services/candidate-implementation-links.json"
    candidate_links = json.loads(candidate_register.read_text(encoding="utf-8"))
    repeated_links = sorted(
        identifier for identifier, count in Counter(link["requirement_id"] for link in candidate_links["links"]).items()
        if count > 1
    )
    if repeated_links:
        raise ValueError(f"candidate implementation links repeat {repeated_links[:5]}")
    # The published revision is only meaningful if the content that was read is
    # the content of that revision, so the loaded roots are compared with HEAD.
    changed = _git("status", "--porcelain", "--", "docs/requirements", "docs/architecture",
                   "docs/design/engineering-services", "website")
    site = Site(
        checkout=_git("rev-parse", "HEAD"),
        commit_date=_git("show", "-s", "--format=%cs", "HEAD"),
        tag_commit=historical_commit,
        approval=approval,
        manifest=manifest,
        historical_counts=historical_manifest["counts"],
        historical_baseline=historical_manifest["baseline"],
        architecture_baseline=architecture_baseline,
        candidate_links_by_id={link["requirement_id"]: link for link in candidate_links["links"]},
        requirements=_read_csv(BASELINE / "requirements.csv"),
        clauses=_read_csv(BASELINE / "clauses.csv"),
        needs=_read_csv(BASELINE / "needs.csv"),
        vocabulary=_read_csv(BASELINE / "vocabulary.csv"),
        trace=_read_csv(BASELINE / "trace.csv"),
        capabilities=_read_csv(ARCH / "capabilities.csv"),
        components=_read_csv(ARCH / "components.csv"),
        interfaces=_read_csv(ARCH / "interfaces.csv"),
        allocations=_read_csv(ARCH / "traceability/requirements-traceability.csv"),
        mappings=_read_csv(BASELINE / "requirement-id-mapping.csv"),
        views=[],
        adrs=[],
        risks=[],
        technologies=[],
        readiness=[],
        freeze=[],
        adr_meta={},
    )
    site.views = _load_views(site)
    site.adrs, site.adr_meta = _load_adrs(site)
    site.risks = _load_risks()
    site.technologies = _load_technology()
    site.readiness, site.freeze = _load_readiness()
    site.merge_commit, site.merge_pr = _merge_facts()
    site.source_state = "MODIFIED" if changed else "CLEAN"
    _check(site)
    return site


def _check(site: Site) -> None:
    decision = site.approval["decision"]
    if decision.get("status") not in {"APPROVED", "PENDING"}:
        raise ValueError("invalid requirements approval state")
    if decision.get("acceptance_evidence") != "NOT RUN":
        raise ValueError("acceptance evidence state changed; review the portal claims")
    manifest_counts = {"requirements": "requirements", "clauses": "clauses", "needs": "needs",
                       "activation_conditions": "activation", "scope_qualifiers": "qualifiers",
                       "trace_rows": "trace", "historical_mapping_rows": "mappings"}
    counts = site.counts
    if any(site.manifest["counts"][key] != counts[count] for key, count in manifest_counts.items()):
        raise ValueError("the active catalog differs from the controlled manifest")
    architecture_requirements = site.architecture_baseline["requirements_baseline"]
    if (architecture_requirements["approval_decision"] != decision["status"]
            or architecture_requirements["acceptance_evidence"] != decision["acceptance_evidence"]):
        raise ValueError("architecture and requirements baseline status records differ")
    edition = srs_edition()
    stem = RELEASE_STEM_RE.search(str(architecture_requirements["version"]))
    if not stem or stem.group(0) != edition:
        raise ValueError(
            f"architecture baseline records revision "
            f"{architecture_requirements['version']!r}, which does not name the SRS edition "
            f"{edition!r} taken from src/runtime/core/CMakeLists.txt"
        )
    owner = site.architecture_baseline.get("maintainer_approval")
    if owner is not None:
        decision_class = owner.get("decision_class")
        if (decision_class not in DECISION_CLASS_VOCABULARY
                or owner.get("status") not in DECISION_CLASS_VOCABULARY[decision_class]
                or owner.get("formal_approval") not in FORMAL_APPROVAL_STATES
                or owner.get("formal_approval") != decision["status"]
                or not re.fullmatch(r"[0-9a-f]{40}", owner.get("reviewed_commit", ""))
                or not re.fullmatch(r"[0-9a-f]{40}", owner.get("reviewed_tree", ""))
                or owner.get("requirements_manifest_sha256") != site.architecture_baseline["artifact_sha256"]["docs/requirements/manifest.json"]
                or not owner.get("statement")
                or not owner.get("scope")
                or owner.get("product_acceptance") != decision["acceptance_evidence"]):
            raise ValueError("invalid or unbound maintainer decision")
        if (decision["status"] != "APPROVED"
                and any(owner.get(act) not in (None, "NOT RECORDED", "NOT RUN")
                        for act in ("formal_requirements_signature", "independent_review", "formal_freeze"))):
            raise ValueError("the maintainer record claims a formal act the approval record does not carry")
    if "-draft." not in site.architecture_baseline["architecture_baseline"]:
        raise ValueError("architecture revision changed maturity; review the portal claims")
    if {row["Scope"] for row in site.requirements} != set(SCOPES):
        raise ValueError("the catalog and the portal scope labels differ")
    if set(site.requirement_by_id) != set(site.allocation_by_id):
        raise ValueError("architecture allocation does not cover the register exactly")
    if set(site.requirement_by_id) != set(site.trace_by_id):
        raise ValueError("the verification register does not cover the requirements exactly")
    divergent = sorted(identifier for identifier, row in site.requirement_by_id.items()
                       if row["Evidence"] != site.trace_by_id[identifier]["Evidence"])
    if divergent:
        raise ValueError(f"requirement and verification evidence states differ: {divergent[:5]}")
    inventories = {
        "view": [view.view_id for view in site.views],
        "decision": [adr.adr_id for adr in site.adrs],
        "risk": [risk.risk_id for risk in site.risks],
    }
    for kind, identities in inventories.items():
        if not identities or len(set(identities)) != len(identities):
            raise ValueError(f"{kind} register is empty or contains duplicate identities")
    # Each inventory must equal the population the repository declares for it,
    # not merely be unique and nonempty.
    sources = {path.name for path in (ARCH / "views").glob("*.mmd")}
    if sources != {view.mmd for view in site.views}:
        raise ValueError(f"views/README.md and views/*.mmd list different views: "
                         f"{sorted(sources ^ {view.mmd for view in site.views})}")
    unindexed = set(site.adr_meta) - set(inventories["decision"])
    if unindexed:
        raise ValueError(f"adr/README.md indexes decisions without a record: {sorted(unindexed)}")
    for view in site.views:
        source = ARCH / "views" / view.mmd
        rendered = ARCH / "views" / view.svg
        if not source.is_file() or not rendered.is_file():
            raise ValueError(f"view source or render missing: {view.svg}")
        visible = _rendered_text(rendered.read_text(encoding="utf-8"))
        unrendered = [fragment for fragment in _label_fragments(source.read_text(encoding="utf-8"))
                      if " ".join(fragment.split()) not in visible]
        if unrendered:
            raise ValueError(f"{view.svg} does not carry the labels of {view.mmd}: {unrendered[:3]}")
    for clause in site.clauses:
        if clause["Parent_ID"] not in site.requirement_by_id:
            raise ValueError(f"clause parent missing: {clause['Clause_ID']}")
    for row in site.vocabulary:
        if row["Kind"] not in {"activation", "qualifier"}:
            raise ValueError(f"unknown vocabulary kind: {row['Kind']}")
