"""Explicit commands: validation never writes; mutations require --write."""

import argparse
import json
import sys
from pathlib import Path

from .artifacts import check_wheel, run_examples
from .check import check_package
from .config import ConfigurationError, discover, load_package, schema
from .policy import POLICIES, POLICY_VERSION, outline
from .render import diff, render, repair
from .ssot import ssot_badge


def _table_cell(value: object) -> str:
    return str(value).replace("|", "\\|")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="readme-standards",
        description="Validate and maintain policy-driven README files.",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    summaries = {
        "check": "check README structure and content without writing",
        "scaffold": "preview a README scaffold; --write creates the file",
        "repair": "preview managed-region repairs; --write applies them",
        "render": "preview README regeneration; --write applies it",
        "examples": "install a trusted wheel and its dependencies, then run declared example code",
        "schema": "print the packaged configuration JSON Schema",
        "ssot-badge": "convert an SSOT validation report to Shields JSON",
        "outline": "print the heading outline for a policy",
    }
    for name in ("check", "scaffold", "repair", "render", "examples"):
        command = sub.add_parser(name, help=summaries[name], description=summaries[name])
        command.add_argument(
            "--root",
            type=Path,
            default=Path.cwd(),
            help="package or inventory root to inspect (default: current directory)",
        )
        if name in {"check", "scaffold", "repair", "render"}:
            command.add_argument(
                "--all",
                action="store_true",
                dest="all_packages",
                help="inspect every discovered package under the root",
            )
        if name in {"scaffold", "repair", "render"}:
            command.add_argument(
                "--write",
                action="store_true",
                help="apply the result; without it, print a diff only",
            )
        if name == "check":
            command.add_argument(
                "--format",
                choices=("text", "json"),
                default="text",
                help="diagnostic output format",
            )
        if name in {"check", "examples"}:
            command.add_argument(
                "--wheel",
                type=Path,
                required=name == "examples",
                help=(
                    "path to a .whl archive to inspect without installing it"
                    if name == "check"
                    else "path to a .whl archive to install in a temporary environment. "
                    "Use only trusted projects and wheels. The environment is not a sandbox."
                ),
            )
    sub.add_parser("schema", help=summaries["schema"], description=summaries["schema"])
    command = sub.add_parser(
        "ssot-badge", help=summaries["ssot-badge"], description=summaries["ssot-badge"]
    )
    command.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="package root whose metadata the badge describes (default: current directory)",
    )
    command.add_argument(
        "--report", type=Path, required=True, help="SSOT validation report to convert"
    )
    command.add_argument("--commit", required=True, help="full commit SHA expected for this badge")
    command.add_argument("--policy-version", required=True, help="expected SSOT validation policy")
    command = sub.add_parser("outline", help=summaries["outline"], description=summaries["outline"])
    command.add_argument("--package", default="<package name>", help="package name shown as the H1")
    command.add_argument(
        "--policy",
        choices=POLICIES,
        default=POLICY_VERSION,
        help="heading policy to outline",
    )
    command.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="outline output format",
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "schema":
            print(json.dumps(schema(), indent=2))
            return 0
        if args.command == "ssot-badge":
            package = load_package(args.root)
            report = json.loads(args.report.read_text("utf-8-sig"))
            print(json.dumps(ssot_badge(package, report, args.commit, args.policy_version)))
            return 0
        if args.command == "outline":
            rows = outline(args.package, policy=args.policy)
            if args.format == "json":
                print(json.dumps(rows, indent=2))
            else:
                print("| Level | Heading | Parent | Content |\n| --- | --- | --- | --- |")
                for row in rows:
                    print(
                        f"| H{row['level']} | {_table_cell(row['title'])} | "
                        f"{_table_cell(row['parent'] or 'none')} | {_table_cell(row['content'])} |"
                    )
            return 0
        if args.command == "examples":
            package = load_package(args.root)
            if package.is_workspace:
                raise ConfigurationError(
                    "wheel examples require the distribution's package-guide-v1 README root"
                )
            issues = check_package(args.root)
            if issues:
                print("\n".join(map(str, issues)), file=sys.stderr)
                return 1
            run_examples(package, args.wheel)
            print("Both declared examples passed against the installed wheel.")
            return 0
        wheel_package = None
        if args.command == "check" and args.wheel:
            if args.all_packages:
                raise ConfigurationError("--wheel checks one package; do not combine it with --all")
            wheel_package = load_package(args.root)
            if wheel_package.is_workspace:
                raise ConfigurationError(
                    "wheel checks require the distribution's package-guide-v1 README root"
                )
        roots = discover(args.root, args.all_packages)
        issues = []
        for root in roots:
            if args.command in {"scaffold", "repair", "render"}:
                package = load_package(root)
                before = package.readme.read_text("utf-8") if package.readme.exists() else ""
                if args.command == "scaffold" and before:
                    raise ConfigurationError(f"{package.readme} already exists; use repair")
                after = (
                    render(before, package) if args.command == "render" else repair(before, package)
                )
                print(diff(before, after, str(package.readme)), end="")
                if args.write and after != before:
                    package.readme.parent.mkdir(parents=True, exist_ok=True)
                    package.readme.write_text(after, encoding="utf-8", newline="\n")
                # Preview must not pretend the on-disk document has been changed.
                if not args.write:
                    continue
            issues.extend(check_package(root))
        if wheel_package:
            issues.extend(check_wheel(wheel_package, args.wheel))
        if args.command == "check" and args.format == "json":
            print(
                json.dumps(
                    {
                        "packages": len(roots),
                        "passed": not issues,
                        "diagnostics": [issue.as_dict() for issue in issues],
                    },
                    indent=2,
                )
            )
        elif issues:
            print("\n".join(map(str, issues)), file=sys.stderr)
        elif args.command == "check":
            print(f"README standards passed for {len(roots)} package(s).")
        return 1 if issues else 0
    except (ConfigurationError, OSError, ValueError) as error:
        print(f"readme-standards: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
