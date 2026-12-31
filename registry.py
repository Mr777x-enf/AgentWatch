"""Build or check source inventory and local Markdown links."""

import ast
import re
import sys
from pathlib import Path

target = Path(".local/registry.md")
files = sorted(
    p
    for p in Path(".").rglob("*")
    if not any(
        x.startswith(".") or x in ("node_modules", "__pycache__", "dist", "build")
        for x in p.parts
    )
    and p.is_file()
)
sources = [
    p
    for p in files
    if p.suffix
    in (
        ".py",
        ".sql",
        ".html",
        ".css",
        ".toml",
        ".txt",
        ".js",
        ".yaml",
        ".ts",
        ".mjs",
        ".json",
    )
]
rows = []
symbols = []
for path in sources:
    source = path.read_text(encoding="utf-8-sig")
    tree = (
        ast.parse(source)
        if path.suffix == ".py"
        else ast.Module(body=[], type_ignores=[])
    )
    imports = sorted(
        {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    )
    names = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
            signature = (
                node.name
                if isinstance(node, ast.ClassDef)
                else node.name + "(" + ast.unparse(node.args) + ")"
            )
            calls = sorted(
                {ast.unparse(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)}
            )
            symbols.append(
                (
                    signature,
                    path.as_posix(),
                    node.lineno,
                    ast.get_docstring(node) or node.name.replace("_", " "),
                    calls,
                )
            )
    rows.append(
        f"| [{path.as_posix()}](../../{path.as_posix()}) | {ast.get_docstring(tree) or path.stem} | {', '.join(names)} | {', '.join(imports)} | Present |"
    )
rows.extend(
    [
        "",
        "Function / Class | Exact File Path | Line | Purpose | Called By (possible) | Calls | Status",
        "---|---|---|---|---|---|---",
    ]
)
for sig, file, line, purpose, outgoing in symbols:
    incoming = [
        name.split("(")[0]
        for name, _, _, _, calls in symbols
        if any(c.split(".")[-1] == sig.split("(")[0] for c in calls)
    ]
    rows.append(
        f"| {sig} | {file} | {line} | {purpose} | {', '.join(incoming)} | {', '.join(outgoing)} | Present |".replace(
            " | None", " / None"
        )
    )
result = (
    "# Source inventory\n\nFile Path | Responsibility | Main Exports | Dependencies | Status\n---|---|---|---|---\n"
    + "\n".join(rows)
    + "\n"
)
if "--check" in sys.argv:
    if not sources or not symbols:
        raise SystemExit("Empty source inventory")
else:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(result, encoding="utf8")
for path in files:
    if path.name == "README.md":
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8-sig")):
            if "://" in link:
                continue
            destination = path.parent / link.split("#")[0]
            if (
                destination.suffix == ".md" and destination.name != "README.md"
            ) or not destination.exists():
                raise SystemExit(f"{path}: missing {link}")
print(f"{len(sources)} source files, {len(symbols)} symbols; links checked")
