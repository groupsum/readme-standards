# Troubleshooting

`readme-standards check` prints findings as `path:line: rule: message` and exits 1.
Start with the first finding: later ones are often consequences of it. Fix the source
metadata or README prose, then rerun the check.

## Missing configuration or README

### `config: missing [tool.readme_standards]`

The package has a `pyproject.toml` but no declaration for this tool. Add a
`[tool.readme_standards]` table with the required policy, README, branding, example and
status settings. Compare against the [configuration reference](configuration.md) and the
packaged [JSON Schema](configuration.md#tool-schema).

The CLI reports this as a `config` finding against `pyproject.toml`, not as a crash.

### `readme.missing: required README does not exist; run scaffold`

Preview the generated guide:

```bash
readme-standards scaffold --root path/to/package
```

Review the diff, then create the file and replace every authoring placeholder:

```bash
readme-standards scaffold --root path/to/package --write
```

Scaffolding is not enough on its own. The inserted `AUTHOR REQUIRED` text is a deliberate
failure until you write package-specific prose.

## Heading structure and authored content

### `heading.preamble: the guide title H1 must be the first document element`

Start the file with the H1. Move your introduction under Overview and other authored
content under the relevant policy heading. For badge or logo changes, edit the package
settings or brand catalog and preview the result with `readme-standards render`.
Rendering overwrites manual edits inside the generated branding block.

### `content.missing: ... needs authored explanation or an explicit applicability statement`

The heading exists but its body is empty. Add an explanation of this package, not generic
policy text. When a section genuinely does not apply, say why in concrete terms, for
example: "This package registers no CLI commands; applications consume its Python
constructors."

Related findings:

- `content.placeholder` means `TODO`, `TBD`, `FIXME`, `AUTHOR REQUIRED` or a `{{...}}`
  template remains in an authored section.
- `content.applicability` means the body is only `N/A`, `none` or `not applicable`; explain
  the reason instead.
- `content.duplicate` means the same long explanation appears under more than one heading.
  Write section-specific content or remove the duplicate.

Run `readme-standards repair --root path/to/package` to see missing or misplaced headings
as a diff, then apply the reviewed result with `--write`. Repair does not invent prose.

## Generated regions

### `generated.stale: region ... differs from declared inputs; run render`

A managed block no longer matches the metadata, examples, branding or workspace members
that produce it. Preview the update:

```bash
readme-standards render --root path/to/package
```

Apply it after review:

```bash
readme-standards render --root path/to/package --write
```

Do not hand-edit text between these markers:

```markdown
<!-- readme-standards:begin installation.uv -->
<!-- readme-standards:end installation.uv -->
```

`render` replaces only marked content. Authored prose outside the markers is preserved.

### `generated.missing: missing managed region ...; run repair`

`repair` inserts the complete known region. `render` only updates regions that already
exist. Use repair for a missing block; use render for a block whose contents are stale.

Unknown regions, malformed markers and duplicate markers require manual correction before
repair will run. Delete only the broken marker pair, keep the authored content, and rerun
the preview.

## Missing evidence for a status claim

### `config: positive status labels require an evidence_file`

The words `verified`, `certified`, `pass`, `passed` and `passing` trigger an evidence
requirement regardless of case. The exact label `not certified` is exempt.
Point positive claims at a package-local JSON evidence file.

```toml
[tool.readme_standards.statuses.tests]
label = "passed"
url = "https://github.com/example/example/actions"
evidence_file = "docs/test-evidence.json"
```

The file must identify the package, version and policy, and include a passing status with a
nonempty `checks` value. If no such evidence exists, use a neutral label instead of
overstating the result.

## Before running project commands

`uv sync`, `uv build` and `uv run pytest` can execute project or dependency code.
Run these commands locally only for trusted checkouts and dependencies. For untrusted
contributions, use an isolated CI runner without secrets. A virtual environment alone
does not sandbox code.

## Workspace metadata and lockfile failures

A `workspace-guide-v1` root reads its member list with locked uv metadata. Typical finding:

```text
README.md:1: generated.invalid: cannot read locked uv workspace metadata: ...
```

Common causes and fixes:

- **Lockfile out of date.** Run `uv lock` after adding, removing or renaming members, then
  rerun `readme-standards check --root . --all`.
- **uv is unavailable or the cache is incomplete.** Install uv, run `uv sync`, and rerun
  from the workspace root so the configured member manifests are visible.
- **Missing workspace table.** A `workspace-guide-v1` root needs `[tool.uv.workspace]` in
  its `pyproject.toml`; otherwise the finding is
  `config: workspace-guide-v1 requires [tool.uv.workspace]`.
- **Member problem.** The message is prefixed with
  `workspace member <path>: ...`; fix that member's README or configuration first. Missing
  member files are reported as `missing member README`.

## Wheel README differs from the source README

### `wheel.readme: wheel description differs from source README`

The wheel was built before the README changed, or it embeds a different README file.
From the trusted package root, rebuild after the final render. Substitute the actual wheel filename.

```bash
uv build --wheel
readme-standards check --root . --wheel dist/example-0.1.0-py3-none-any.whl
```

The diagnostic path is the wheel, not the source README. Related wheel findings have the
same cause:

- `wheel.content-type` requires Markdown metadata (`text/markdown`).
- `wheel.license` means `License-Expression` differs from `[project].license`.
- `wheel.legal` means a declared license or notice file is absent from the wheel or differs
  from the source file. The checker treats CRLF and LF line endings as equivalent.
  All other bytes must match, including spaces and any final newline.

Do not patch the wheel by hand. Fix the manifest or source file and rebuild.

## Verifying a fix

From the package root, run the checks below with the actual wheel filename.
Run pytest only in a trusted checkout or an isolated CI runner without secrets.

```bash
readme-standards check
readme-standards check --format json
readme-standards check --wheel dist/example-0.1.0-py3-none-any.whl
uv run pytest --readme-standards
```

A successful JSON check exits 0 with `"passed": true` and an empty `diagnostics` array.
If findings remain, it exits 1 with `"passed": false` and lists them in `diagnostics`.
For exit code 2, read stderr. There is no JSON report to parse.
