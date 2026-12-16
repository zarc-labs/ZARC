"""Compare repository Mermaid labels and graph topology with rendered SVG views."""
# SPDX-License-Identifier: Apache-2.0
import base64
from collections import Counter
import html
import json
import re
import xml.etree.ElementTree as ET


SVG = "{http://www.w3.org/2000/svg}"
FLOW_LABEL = re.compile(r'\["([^"]+)"\]|\|"([^"]+)"\|')
IDENTIFIER = r"[A-Za-z][A-Za-z0-9_]*"
FLOW_ARROW = r"<-->|-->|-\.->"
FLOW_STATEMENT = re.compile(rf"(?:end|subgraph {IDENTIFIER}|{IDENTIFIER}(?:\s*(?:{FLOW_ARROW})\s*{IDENTIFIER})*)")
FLOW_LINK = re.compile(rf"({IDENTIFIER})\s*({FLOW_ARROW})\s*(?=({IDENTIFIER}))")
LOCAL_TARGET = re.compile(r"url\(#([^)]+)\)")
STATE_NODE = re.compile(r"(?:^|-)state-([A-Za-z0-9_]+)-\d+$")
STATE_TRANSITION = re.compile(r"(\w+|\[\*\])\s*-->\s*(\w+|\[\*\])(?:\s*:\s*(.+))?")
SEQUENCE_ACTOR = re.compile(r"participant \w+ as (.+)")
SEQUENCE_MESSAGE = re.compile(r"(\w+)-+>>(\w+)\s*:\s*(.+)")
PATH_START = re.compile(r"M\s*(-?[\d.]+)[ ,]\s*(-?[\d.]+)")
TRANSLATE = re.compile(r"translate\(\s*(-?[\d.]+)[ ,]\s*(-?[\d.]+)")
LABEL_CLASSES = {"nodeLabel", "edgeLabel", "actor-box", "loopText", "sectionTitle", "messageText"}
# A message end sits on a participant's line and a transition end on a state box;
# both tolerate the renderer's own padding but not an unattached end.
LIFELINE_TOLERANCE = 20.0
NODE_MARGIN = 3.0
NODE_REACH = 40.0


def local(element):
    return element.tag.rsplit("}", 1)[-1]


def normalize_label(text):
    return " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", text)).split())


def text_with_breaks(element):
    parts = [element.text or ""]
    for child in element:
        parts.append(" " if local(child) == "br" else text_with_breaks(child))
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
            if actor := SEQUENCE_ACTOR.fullmatch(line):
                # Mermaid renders a participant at the top and the bottom.
                labels.extend((actor[1], actor[1]))
            elif message := SEQUENCE_MESSAGE.fullmatch(line):
                label = normalize_label(message[3])
                labels.append(message[3])
                # The sender and receiver are part of the message, not decoration.
                links[message[1], message[2], label] += 1
            elif branch := re.fullmatch(r"(?:alt|else) (.+)", line):
                labels.append(branch[1])
            elif line != "end":
                raise ValueError(f"unsupported Mermaid sequence statement: {line}")
    elif kind == "stateDiagram-v2":
        states = set()
        for line in lines[1:]:
            transition = STATE_TRANSITION.fullmatch(line)
            if not transition:
                raise ValueError(f"unsupported Mermaid state statement: {line}")
            states.update(transition.group(1, 2))
            if transition[3]:
                labels.append(transition[3])
            # The source and destination states are part of the transition.
            links[transition[1], transition[2]] += 1
        labels.extend(sorted(states - {"[*]"}))
    else:
        raise ValueError(f"unsupported Mermaid diagram: {kind}")
    if not labels or not links:
        raise ValueError("Mermaid view has no verifiable labels or links")
    return kind, Counter(map(normalize_label, labels)), links


def lifeline_centres(root):
    """The x position of each participant's lifeline, keyed by participant alias."""
    centres = {}
    for group in root.iter():
        if group.get("data-et") != "participant":
            continue
        alias = group.get("data-id")
        box = next((child for child in group if local(child) == "rect"), None)
        if not alias or box is None or not box.get("width"):
            raise ValueError("SVG participant has no lifeline box")
        centres[alias] = float(box.get("x")) + float(box.get("width")) / 2
    if not centres:
        raise ValueError("SVG sequence diagram has no participants")
    return centres


def lifeline(centres, x):
    alias = min(centres, key=lambda name: abs(centres[name] - x))
    if abs(centres[alias] - x) > LIFELINE_TOLERANCE:
        raise ValueError(f"SVG message end at x={x} is not on a participant lifeline")
    return alias


def message_ends(element):
    if local(element) == "line":
        return float(element.get("x1")), float(element.get("x2"))
    # A self message is a path that starts and ends on the same lifeline.
    match = PATH_START.match(element.get("d") or "")
    if not match:
        raise ValueError("SVG self message has no start point")
    return float(match.group(1)), float(match.group(1))


def state_boxes(root):
    """Each state's name and box, keyed by element so both [*] pseudostates stay distinct."""
    boxes = {}
    for group in root.iter():
        identifier = group.get("id") or ""
        match = STATE_NODE.search(identifier)
        if not match:
            continue
        position = TRANSLATE.search(group.get("transform") or "")
        if not position:
            raise ValueError(f"SVG state {identifier} has no position")
        cx, cy = float(position.group(1)), float(position.group(2))
        half_width = half_height = 0.0
        for child in group:
            if local(child) == "rect" and child.get("width"):
                half_width = float(child.get("width")) / 2
                half_height = float(child.get("height")) / 2
            elif local(child) == "circle" and child.get("r"):
                half_width = half_height = float(child.get("r"))
        name = match.group(1)
        boxes[identifier] = ("[*]" if name in {"root_start", "root_end"} else name,
                             cx, cy, max(half_width, 8.0), max(half_height, 8.0))
    if not boxes:
        raise ValueError("SVG state diagram has no states")
    return boxes


def touched_state(boxes, point):
    """The state an edge end touches; an end away from every box is an error."""
    x, y = point
    contained = [(abs(x - cx) + abs(y - cy), identifier)
                 for identifier, (_, cx, cy, half_width, half_height) in boxes.items()
                 if abs(x - cx) <= half_width + NODE_MARGIN and abs(y - cy) <= half_height + NODE_MARGIN]
    if contained:
        return min(contained)[1]
    identifier, (_, cx, cy, half_width, half_height) = min(
        boxes.items(), key=lambda item: abs(item[1][1] - x) + abs(item[1][2] - y))
    if abs(cx - x) <= half_width + NODE_REACH and abs(cy - y) <= half_height + NODE_REACH:
        return identifier
    raise ValueError(f"SVG state edge end at {x},{y} does not touch a state")


def state_ends(element):
    encoded = element.get("data-points")
    if not encoded:
        raise ValueError("SVG state transition has no geometry")
    try:
        points = json.loads(base64.b64decode(encoded, validate=True))
        return (float(points[0]["x"]), float(points[0]["y"])), (float(points[-1]["x"]), float(points[-1]["y"]))
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError("SVG state transition geometry is unreadable") from error


def rendered_content(root, kind):
    labels = Counter()
    links = Counter()
    targets = set()
    ids = Counter(element.get("id") for element in root.iter() if element.get("id"))
    centres = lifeline_centres(root) if kind == "sequenceDiagram" else {}
    boxes = state_boxes(root) if kind == "stateDiagram-v2" else {}
    pending_message = None
    for element in root.iter():
        classes = set(element.get("class", "").split())
        if classes & LABEL_CLASSES and local(element) in {"span", "text"}:
            # Mermaid wraps edge labels in groups carrying the same class. Only
            # the innermost text carrier is a visible labelled element.
            label = normalize_label(text_with_breaks(element).strip().strip("[]"))
            if label:
                labels[label] += 1
                if "messageText" in classes:
                    if pending_message is not None:
                        raise ValueError("SVG message label has no line")
                    pending_message = label
        if kind == "flowchart" and "flowchart-link" in classes:
            edge = re.sub(r"_\d+$", "", element.get("data-id", ""))
            if not element.get("marker-end"):
                raise ValueError(f"SVG flowchart edge {edge} is missing an end marker")
            links[edge, "edge-pattern-dotted" in classes, bool(element.get("marker-start"))] += 1
        elif kind == "sequenceDiagram" and classes & {"messageLine0", "messageLine1"}:
            if pending_message is None:
                raise ValueError("SVG message line has no label")
            start, end = message_ends(element)
            links[lifeline(centres, start), lifeline(centres, end), pending_message] += 1
            pending_message = None
        elif kind == "stateDiagram-v2" and "transition" in classes:
            start, end = state_ends(element)
            links[boxes[touched_state(boxes, start)][0], boxes[touched_state(boxes, end)][0]] += 1
        for attribute, value in element.attrib.items():
            targets.update(LOCAL_TARGET.findall(value))
            if attribute.rsplit("}", 1)[-1] == "href":
                if not value.startswith("#"):
                    raise ValueError(f"unexpected non-local SVG link: {value}")
                targets.add(value[1:])
    if pending_message is not None:
        raise ValueError("SVG message label has no line")
    duplicates = {name: count for name, count in ids.items() if count > 1}
    return labels, links, targets - set(ids), duplicates


def diagram_errors(source, rendered):
    """Report differences in labels, source/destination links and SVG fragment links."""
    try:
        kind, expected_labels, expected_links = source_content(source)
        root = ET.fromstring(rendered)
        if root.tag != f"{SVG}svg":
            raise ValueError("rendered file is not SVG")
        labels, links, broken_targets, duplicates = rendered_content(root, kind)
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
    if duplicates:
        errors.append(f"duplicate SVG identifiers: {', '.join(f'{name} ({count})' for name, count in sorted(duplicates.items()))}")
    return errors
