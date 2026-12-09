"""Build offline SVG/HTML import maps from the project's current Python AST.

Run from any directory. Only files beside this documentation tool are written;
no project modules are imported and no dataset or tracking jobs are executed.
"""

import ast
import html
import importlib.util
import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).resolve().parent
FOLDERS = (
    "src/data",
    "src/tracking",
    "src/analysis",
    "src/datasets",
    "src/evaluation",
    "scripts/data",
    "scripts/tracking",
)


def module_name(path):
    """Resolve module names, including package initializers."""
    parts = list(path.with_suffix("").parts)
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def inspect_imports():
    """Extract file-to-file imports, including imports inside functions."""
    paths = sorted(
        p.relative_to(ROOT)
        for folder in FOLDERS
        for p in (ROOT / folder).glob("*.py")
    )
    modules = {module_name(p): p.as_posix() for p in paths}
    edges = set()
    for path in paths:
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8-sig"))
        package = (
            module_name(path)
            if path.stem == "__init__"
            else module_name(path).rsplit(".", 1)[0]
        )
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = importlib.util.resolve_name(
                        "." * node.level + base, package
                    )
                for alias in node.names:
                    child = base + "." + alias.name
                    names.append(child if child in modules else base)
            for name in names:
                target = modules.get(name)
                if target and target != path.as_posix():
                    edges.add((path.as_posix(), target))
    return [p.as_posix() for p in paths], sorted(edges)


def describe_files(files):
    """Combine curated file roles with function/class names from the AST."""
    roles = json.loads(
        (OUTPUT / "file_roles.json").read_text(encoding="utf-8")
    )
    missing = set(files) - set(roles)
    missing = {p for p in missing if not p.endswith("/__init__.py")}
    if missing:
        for name in sorted(missing):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))
            description = ast.get_docstring(tree) or "Project module."
            roles[name] = dict(summary=description.splitlines()[0], description=description)
    result = {}
    for path in files:
        role = roles.get(
            path,
            dict(
                summary="Khởi tạo Python package",
                description="Đánh dấu thư mục là Python package; "
                "không có bước xử lý pipeline riêng trong file hiện tại.",
            ),
        )
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8-sig"))
        definitions = []
        for node in tree.body:
            if not isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            items = [(node.name, node)]
            if isinstance(node, ast.ClassDef):
                items.extend(
                    (f"{node.name}.{method.name}", method)
                    for method in node.body
                    if isinstance(
                        method, (ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                )
            for name, item in items:
                doc = ast.get_docstring(item) or ""
                definitions.append(
                    dict(
                        name=name,
                        kind=(
                            "class"
                            if isinstance(item, ast.ClassDef)
                            else "function"
                        ),
                        line=item.lineno,
                        doc=doc.splitlines()[0] if doc else "",
                    )
                )
        result[path] = dict(**role, definitions=definitions)
    return result


def assign_group(path, tracking):
    """Lay out files by their documented role rather than graph centrality."""
    name = Path(path).name
    if not tracking:
        if path.startswith("scripts/"):
            return "Data scripts"
        if name in {
            "parse_detrac.py",
            "canonical.py",
            "split.py",
            "validate.py",
        }:
            return "Parse / canonical / checks"
        if name in {
            "export_mot.py",
            "export_yolo.py",
            "statistics.py",
            "utils.py",
        }:
            return "Exports / metadata / utilities"
        return "Shared policy / package"
    if path.startswith("scripts/"):
        if name in {
            "propose_camera_homographies.py",
            "propose_physical_homographies.py",
            "prepare_test_cameras.py",
        }:
            return "Camera proposal scripts"
        if name in {
            "tracking_pipeline.py",
            "setup_ucmc.py",
            "warm_tracking_cache.py",
            "prepare_tracking_cmc_cache.py",
            "inspect_tracking_geometry.py",
        }:
            return "Entry points / QC / cache"
        if name in {
            "refine_tracking.py",
            "revalidate_tracking.py",
            "run_tracking_test.py",
            "compare_tracking_cmc.py",
            "finalize_reviewed_tracking.py",
        }:
            return "Experiment orchestration"
        if name in {
            "analyze_tracking_test.py",
            "audit_tracking_errors.py",
            "audit_tracking_detections.py",
        }:
            return "Evaluation / error analysis"
        return "Delivery / packages"
    if name in {"calibration.py", "physical.py", "geometry.py", "review.py"}:
        return "Camera / geometry modules"
    if name in {
        "runner.py",
        "detections.py",
        "gmc.py",
        "lifecycle.py",
        "trace.py",
        "common.py",
        "stabilize.py",
    }:
        return "Tracking runtime"
    if name in {
        "evaluation.py",
        "subsets.py",
        "detection_audit.py",
        "tracking_cases.py",
        "ignore_regions.py",
    }:
        return "Evaluation / error analysis"
    if name == "tuning.py":
        return "Experiment orchestration"
    return "Delivery / packages"


def render_map(title, files, edges, metadata, tracking=False):
    """Render a portable vector map; arrows mean caller imports dependency."""
    groups = (
        [
            "Camera proposal scripts",
            "Camera / geometry modules",
            "Entry points / QC / cache",
            "Tracking runtime",
            "Experiment orchestration",
            "Evaluation / error analysis",
            "Delivery / packages",
        ]
        if tracking
        else [
            "Data scripts",
            "Parse / canonical / checks",
            "Exports / metadata / utilities",
            "Shared policy / package",
        ]
    )
    buckets = {
        g: sorted(p for p in files if assign_group(p, tracking) == g)
        for g in groups
    }
    gap, card_width, card_height, step = 336, 312, 102, 124
    width = len(groups) * gap + 32
    height = 170 + max(map(len, buckets.values())) * step
    prefix = "tracking" if tracking else "data"
    marker = prefix + "-arrow"
    ids = {path: f"{prefix}-n{i}" for i, path in enumerate(files)}
    boxes = {}
    for column, group in enumerate(groups):
        for row, path in enumerate(buckets[group]):
            boxes[path] = (24 + column * gap, 130 + row * step)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
        f'<defs><marker id="{marker}" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7" fill="#64748b"/></marker></defs>',
        "<style>text{font-family:Segoe UI,Arial,sans-serif}.edge{fill:none;stroke:#94a3b8;stroke-width:1;opacity:.23}.node rect{stroke-width:1.3}.node{cursor:pointer}.node:focus rect{stroke:#111827;stroke-width:3}</style>",
        f'<rect width="{width}" height="{height}" fill="#f8fafc"/>',
        f'<text x="24" y="35" font-size="23" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
        '<text x="24" y="61" font-size="13" fill="#475569">Arrows = direct Python imports, NOT execution order. Blue = script; green = module; gray = package.</text>',
    ]
    for column, group in enumerate(groups):
        x = 24 + column * gap
        out.append(
            f'<text x="{x}" y="104" font-size="14" font-weight="700" fill="#334155">{html.escape(group)}</text>'
        )
    visible_edges = [(a, b) for a, b in edges if a in boxes and b in boxes]
    for source, target in visible_edges:
        sx, sy = boxes[source]
        tx, ty = boxes[target]
        if sx == tx:
            a, b = (sx + card_width, sy + card_height / 2), (
                tx + card_width,
                ty + card_height / 2,
            )
            bend = sx + card_width + 17
            curve = (
                f"M{a[0]} {a[1]} C{bend} {a[1]} {bend} {b[1]} {b[0]} {b[1]}"
            )
        else:
            a = (sx + card_width if sx < tx else sx, sy + card_height / 2)
            b = (tx if sx < tx else tx + card_width, ty + card_height / 2)
            middle = (a[0] + b[0]) / 2
            curve = f"M{a[0]} {a[1]} C{middle} {a[1]} {middle} {b[1]} {b[0]} {b[1]}"
        out.append(
            f'<path class="edge" data-from="{ids[source]}" data-to="{ids[target]}" d="{curve}" marker-end="url(#{marker})"><title>{html.escape(source + " imports " + target)}</title></path>'
        )
    for path, (x, y) in boxes.items():
        script = path.startswith("scripts/")
        package = path.endswith("__init__.py")
        fill, stroke = (
            ("#f1f5f9", "#94a3b8")
            if package
            else (("#eff6ff", "#60a5fa") if script else ("#ecfdf5", "#34d399"))
        )
        name = Path(path).name
        info = metadata[path]
        search = " ".join(
            [path, info["summary"], info["description"]]
            + [d["name"] for d in info["definitions"]]
        )
        tooltip = html.escape(path + "\n" + info["description"])
        out += [
            f'<g class="node" id="{ids[path]}" data-path="{path}" data-search="{html.escape(search)}" tabindex="0">',
            f"<title>{tooltip}</title>",
            f'<rect x="{x}" y="{y}" width="{card_width}" height="{card_height}" rx="8" fill="{fill}" stroke="{stroke}"/>',
            f'<text x="{x+12}" y="{y+23}" font-size="12.7" font-weight="600" fill="#0f172a">{html.escape(name)}</text>',
            f'<text x="{x+12}" y="{y+42}" font-size="11" fill="#475569">{html.escape(str(Path(path).parent).replace(chr(92), "/"))}</text>',
        ]
        for line, label in enumerate(textwrap.wrap(info["summary"], width=44)):
            out.append(
                f'<text class="file-summary" x="{x+12}" y="{y+65+line*16}" font-size="12" fill="#334155">{html.escape(label)}</text>'
            )
        out.append("</g>")
    out += ["</svg>"]
    return "\n".join(out)


def main():
    """Export both complete file maps and a local-only interactive explorer."""
    files, edges = inspect_imports()
    metadata = describe_files(files)
    data = [p for p in files if p.startswith(("scripts/data/", "src/data/"))]
    tracking = [
        p
        for p in files
        if p.startswith(
            ("scripts/tracking/", "src/tracking/", "src/analysis/", "src/datasets/", "src/evaluation/")
        )
    ]
    tracking += ["src/data/ignore_regions.py"]
    assert set(data) | set(tracking) == set(
        files
    ), "File map coverage is incomplete"
    assert len(data) == len(set(data)) and len(tracking) == len(set(tracking))
    maps = [
        render_map("DATA / complete file import map", data, edges, metadata),
        render_map(
            "TRACKING / complete file import map",
            tracking,
            edges,
            metadata,
            True,
        ),
    ]
    for name, content in zip(
        ["data_file_map.svg", "tracking_file_map.svg"], maps
    ):
        (OUTPUT / name).write_text(content + "\n", encoding="utf-8")
    snapshot = dict(
        scope=list(FOLDERS),
        files=files,
        imports=[dict(caller=a, dependency=b) for a, b in edges],
        data_files=len(data),
        tracking_files=len(tracking),
        file_details=metadata,
        limitations=[
            "Static imports only; dynamic upstream imports are described in the Markdown diagrams",
            "File grouping is editorial; arrows are AST-extracted",
            "src/README.md is documentation, listed in the guides rather than a Python node",
        ],
    )
    (OUTPUT / "pipeline_file_inventory.json").write_text(
        json.dumps(snapshot, indent=2) + "\n", encoding="utf-8"
    )
    page = (OUTPUT / "pipeline_explorer.template.html").read_text(
        encoding="utf-8"
    )
    page = page.replace("DATA_SVG", maps[0]).replace("TRACKING_SVG", maps[1])
    # Keep embedded metadata inert, including docstrings containing HTML tags.
    payload = json.dumps(metadata, ensure_ascii=False).replace("<", "\\u003c")
    page = page.replace("FILE_METADATA_JSON", payload)
    (OUTPUT / "pipeline_explorer.html").write_text(
        page.rstrip() + "\n", encoding="utf-8"
    )
    print(
        f"Covered {len(files)} Python files; data={len(data)}, tracking={len(tracking)} (includes shared ignore policy); {len(edges)} direct imports."
    )


if __name__ == "__main__":
    main()
