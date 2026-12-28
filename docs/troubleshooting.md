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

Put the H1 at the top of the file. Badges, HTML, comments or explanatory paragraphs belong
after the title, inside the generated branding block or under the Overview section. If the
preamble is intentional content, move it under its policy heading instead of deleting it.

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

A status label containing `verified`, `certified`, `passed` or `passing` is a positive
claim. Point it at a package-local JSON evidence file:

```toml
[tool.readme_standards.statuses.tests]
label = "passed"
url = "https://github.com/example/example/actions"
evidence_file = "docs/test-evidence.json"
```

The file must identify the package, version and policy, and include a passing status with a
nonempty `checks` value. If no such evidence exists, use a neutral label instead of
overstating the result.

## Workspace metadata and lockfile failures

A `workspace-guide-v1` root reads its member list with locked uv metadata. Typical finding:

```text
README.md:12: generated.invalid: cannot read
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
Rebuild after the final render:

```bash
uv build --wheel
readme-standards check --root path/to/package --wheel dist/example-0.1.0-py3-none-any.whl
```

The diagnostic path is the wheel, not the source README. Related wheel findings have the
same cause:

- `wheel.content-type` requires Markdown metadata (`text/markdown`).
- `wheel.license` means `License-Expression` differs from `[project].license`.
- `wheel.legal` means a declared license or notice file is absent from the wheel or differs
  from the source file.

Do not patch the wheel by hand. Fix the manifest or source file and rebuild.

## Verifying a fix

Use the same checks CI runs:

```bash
readme-standards check --root path/to/package
readme-standards check --root path/to/package --format json
readme-standards check --root path/to/package --wheel dist/*.whl
uv run pytest --readme-standards
```

The JSON report keeps `passed` false and the same diagnostic list, so a CI job can archive
it without parsing stderr.