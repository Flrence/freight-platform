"""Check Execution's import boundaries and implemented glossary terms."""

import argparse
import ast
import sys
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "freight_platform.execution"
SOURCE = ROOT / "src/freight_platform"
FORBIDDEN_CLASS_SUFFIXES = ("Manager", "Data", "Helper", "Util", "Info", "Processor")


def boundary_errors(source: str, layer: str) -> list[str]:
    allowed = {f"{PACKAGE}.domain"} if layer == "application" else set()
    errors = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = (
                resolve_name("." * node.level + (node.module or ""), PACKAGE)
                if node.level
                else node.module
            )
            names = [f"{base}.{name.name}" for name in node.names] if base else []
        else:
            continue
        for name in names:
            standard = name.split(".", 1)[0] in sys.stdlib_module_names
            permitted = any(name == module or name.startswith(module + ".") for module in allowed)
            if not (standard or permitted):
                errors.append(f"{layer}:{node.lineno}: forbidden import {name}")
    return errors


def language_errors() -> list[str]:
    classes = {
        node.name
        for path in SOURCE.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig")))
        if isinstance(node, ast.ClassDef)
    }
    errors = [
        f"Forbidden class name: {name}"
        for name in sorted(classes)
        if name.endswith(FORBIDDEN_CLASS_SUFFIXES)
    ]
    glossary = (ROOT / "docs/domain/ubiquitous-language.md").read_text(encoding="utf-8-sig")
    terms = next(
        section
        for section in glossary.split("\n\n")
        if section.startswith("| Термин | Имя в коде |")
    )
    for row in terms.splitlines()[2:]:
        _, name, _, _, status = (cell.strip() for cell in row.strip("|").split("|"))
        if not status and name not in classes:
            errors.append(f"Implemented glossary name missing: {name}")
    return errors


def sql_errors() -> list[str]:
    path = SOURCE / "execution/postgres.py"
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    statements = {
        node.targets[0].id
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }
    return [
        f"{path.name}:{node.lineno}: SQL must be a static named constant"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"execute", "executemany", "fetch", "fetchrow", "fetchval"}
        and (
            not node.args
            or not isinstance(node.args[0], ast.Name)
            or node.args[0].id not in statements
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=["boundaries", "language", "sql"])
    args = parser.parse_args()
    if args.check == "boundaries":
        errors = [
            error
            for layer in ("domain", "application")
            for error in boundary_errors(
                (SOURCE / f"execution/{layer}.py").read_text(encoding="utf-8-sig"), layer
            )
        ]
    elif args.check == "language":
        errors = language_errors()
    else:
        errors = sql_errors()
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
