"""Compare repository Mermaid labels and graph links with rendered SVG views."""
# SPDX-License-Identifier: MIT
from collections import Counter
import html
import re
import xml.etree.ElementTree as ET


SVG = "{http://www.w3.org/2000/svg}"
FLOW_LABEL = re.compile(r'\["([^"]+)"\]|\|"([^"]+)"\|')
IDENTIFIER = r"[A-Za-z][A-Za-z0-9_]*"
FLOW_ARROW = r"<-->|-->|-\.->"
FLOW_STATEMENT = re.compile(rf"(?:end|subgraph {IDENTIFIER}|{IDENTIFIER}(?:\s*(?:{FLOW_ARROW})\s*{IDENTIFIER})*)")
FLOW_LINK = re.compile(rf"({IDENTIFIER})\s*({FLOW_ARROW})\s*(?=({IDENTIFIER}))")
LOCAL_TARGET = re.compile(r"url\(#([^)]+)\)")


def normalize_label(text):
    return " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", text)).split())


def text_with_breaks(element):
    parts = [element.text or ""]
    for child in element:
        parts.append(" " if child.tag.rsplit("}", 1)[-1] == "br" else text_with_breaks(child))
        parts.append(child.tail or "")
    return "".join(parts)


def source_content(source):
    lines = [line.strip() for line in source.splitlines() if line.strip() and not line.lstrip().startswith("%%")]
    if not lines:
        raise ValueError("empty Mermaid source")
    kind = lines[0].split()[0]
    labels = []
    links = Counter()
    if kind == "flowchart":
        for line in lines[1:]:
            labels.extend(node or edge for node, edge in FLOW_LABEL.findall(line))
            bare = FLOW_LABEL.sub("", line)
            if not FLOW_STATEMENT.fullmatch(bare):
                raise ValueError(f"unsupported Mermaid flowchart statement: {line}")
            if not any(arrow in bare for arrow in ("-->", "-.->")):
                continue
            for src, arrow, dst in FLOW_LINK.findall(bare):
                links[f"L_{src}_{dst}", arrow == "-.->", arrow == "<-->"] += 1
    elif kind == "sequenceDiagram":
        for line in lines[1:]:
            if actor := re.fullmatch(r"participant \w+ as (.+)", line):
                # Mermaid renders a participant at the top and the bottom.
                labels.extend((actor[1], actor[1]))
            elif message := re.fullmatch(r"\w+-+>>\w+\s*:\s*(.+)", line):
                labels.append(message[1])
                links["message"] += 1
            elif branch := re.fullmatch(r"(?:alt|else) (.+)", line):
                labels.append(branch[1])
            elif line != "end":
                raise ValueError(f"unsupported Mermaid sequence statement: {line}")
    elif kind == "stateDiagram-v2":
        states = set()
        for line in lines[1:]:
            transition = re.fullmatch(r"(\w+|\[\*\])\s*-->\s*(\w+|\[\*\])(?:\s*:\s*(.+))?", line)
            if not transition:
                raise ValueError(f"unsupported Mermaid state statement: {line}")
            states.update(transition.group(1, 2))
            if transition[3]:
                labels.append(transition[3])
            links["transition"] += 1
        labels.extend(sorted(states - {"[*]"}))
    else:
        raise ValueError(f"unsupported Mermaid diagram: {kind}")
    if not labels or not links:
        raise ValueError("Mermaid view has no verifiable labels or links")
    return kind, Counter(map(normalize_label, labels)), links


def rendered_content(root, kind):
    labels = Counter()
    links = Counter()
    targets = set()
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    for element in root.iter():
        classes = set(element.get("class", "").split())
        if classes & {"nodeLabel", "edgeLabel", "actor-box", "loopText", "sectionTitle", "messageText"}:
            # Mermaid wraps edge labels in groups carrying the same class. Only
            # the innermost text carrier is a visible labelled element.
            if element.tag.rsplit("}", 1)[-1] in {"span", "text"}:
                label = normalize_label(text_with_breaks(element).strip().strip("[]"))
                if label:
                    labels[label] += 1
        if kind == "flowchart" and "flowchart-link" in classes:
            edge = re.sub(r"_\d+$", "", element.get("data-id", ""))
            if not element.get("marker-end"):
                raise ValueError(f"SVG flowchart edge {edge} is missing an end marker")
            links[edge, "edge-pattern-dotted" in classes, bool(element.get("marker-start"))] += 1
        elif kind == "sequenceDiagram" and classes & {"messageLine0", "messageLine1"}:
            links["message"] += 1
        elif kind == "stateDiagram-v2" and "transition" in classes:
            links["transition"] += 1
        for attribute, value in element.attrib.items():
            targets.update(LOCAL_TARGET.findall(value))
            if attribute.rsplit("}", 1)[-1] == "href":
                if not value.startswith("#"):
                    raise ValueError(f"unexpected non-local SVG link: {value}")
                targets.add(value[1:])
    return labels, links, targets - ids


def diagram_errors(source, rendered):
    """Report differences in labels, flowchart edges and SVG fragment links."""
    try:
        kind, expected_labels, expected_links = source_content(source)
        root = ET.fromstring(rendered)
        if root.tag != f"{SVG}svg":
            raise ValueError("rendered file is not SVG")
        labels, links, broken_targets = rendered_content(root, kind)
    except (ValueError, ET.ParseError) as error:
        return [str(error)]
    errors = []
    if labels != expected_labels:
        errors.append(
            f"rendered labels differ (missing: {dict(expected_labels - labels)}; "
            f"unexpected: {dict(labels - expected_labels)})"
        )
    if links != expected_links:
        errors.append(
            f"rendered links differ (missing: {dict(expected_links - links)}; "
            f"unexpected: {dict(links - expected_links)})"
        )
    if broken_targets:
        errors.append(f"broken SVG fragment references: {', '.join(sorted(broken_targets))}")
    return errors
