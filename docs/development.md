# Implementation and pytest integration

## Architecture

1. `policy.py`: immutable Section records define labels, levels, parents, order, and content ownership.
2. `schema.json` and `config.py`: validate tool configuration and load PEP 621 metadata without
   importing target-package code. Discover package manifests independently of plugin declarations.
3. `document.py`: parse CommonMark tokens and managed-region markers with source locations.
4. `render.py`: build package-scoped fragments and make conservative repairs. Preview is default.
5. `check.py`: produce structured, read-only diagnostics for structure, content, fragments,
   legal/example files, and evidence identity.
6. `artifacts.py`: verify wheel metadata/description/legal bytes and explicitly run installed examples.
7. `pytest_plugin.py`: add custom pytest Items with readable failures.
8. `cli.py`: expose check, scaffold, repair, render, outline, schema, and installed-example commands.

## How the pytest plugin is made

The distribution declares this entry point:

```toml
[project.entry-points.pytest11]
readme_standards = "readme_standards.pytest_plugin"
```

`pytest_addoption` registers --readme-standards, --readme-root, and --readme-all. With the
flag enabled, `pytest_collection_modifyitems` discovers package roots and appends a custom
ReadmeItem per package. Each item's runtest calls the same checker as the CLI. Its
repr_failure prints rule IDs and file/line diagnostics. Tests are added independently of
normal testpaths, including when there are no ordinary Python tests.

Without the flag, the installed plugin adds no README items. Install it in the development
environment and put `--readme-standards` in your existing pytest addopts or CI command.
Do not replace existing addopts when adopting it. If plugin autoload is disabled, use:

```bash
pytest -p readme_standards.pytest_plugin --readme-standards --readme-all --readme-root .
```

Pytest plugin autoload/entry points and custom Items are documented in the
[official plugin guide](https://docs.pytest.org/en/stable/how-to/writing_plugins.html) and
[non-Python test example](https://docs.pytest.org/en/stable/example/nonpython.html).

## Local verification

```bash
uv sync --group dev
uv run ruff check .
uv run ruff format --check .
uv run pytest --readme-standards
uv build
uv run twine check dist/*
uv run readme-standards check --wheel dist/readme_standards-0.2.0-py3-none-any.whl
uv run readme-standards examples --wheel dist/readme_standards-0.2.0-py3-none-any.whl
```

The final command installs the wheel and its normal dependencies in a new temporary venv,
copies both examples outside the source checkout, executes with isolated Python imports,
and compares stdout with committed fixtures. This is explicit execution of trusted code,
not a sandbox. Ordinary pytest README items only check static inputs; run this command
in the release job to establish installed behavior.

The workflow in `.github/workflows/ci.yml` runs this sequence on Linux and Windows with
read-only repository permissions. It has no publication credentials and does not publish.
Build artifacts are uploaded for inspection. Dependency versions are locked in uv.lock.

## CLI exit codes and JSON diagnostics

CI jobs should branch on the exit status, not on whether output appeared:

| Exit | Meaning |
| --- | --- |
| `0` | Success. `check` found no diagnostics, or `scaffold`, `repair` or `render` printed a preview without `--write`. |
| `1` | Validation findings. `check`, `examples`, or a written `scaffold`/`repair`/`render` reported at least one diagnostic. |
| `2` | Usage or handled operational error: invalid arguments, unreadable input, an unsupported option combination, or a configuration that prevents the command from running. |

Argparse usage failures also exit 2. A package configuration that is invalid but readable
is a validation finding, not an invocation error: `check` reports it with rule `config` and
exits 1.

### JSON report

`check --format json` writes one JSON object to stdout. A passing check:

```json
{
  "packages": 1,
  "passed": true,
  "diagnostics": []
}
```

A failing check still writes a complete report and exits 1:

```json
{
  "packages": 1,
  "passed": false,
  "diagnostics": [
    {
      "path": "/work/example-package/README.md",
      "line": 1,
      "rule": "readme.missing",
      "message": "required README does not exist; run scaffold"
    }
  ]
}
```

- `packages` is the number of package roots checked by this invocation. It is `1` for a
  plain `--root` check and the discovered count for `--all`.
- `passed` is `true` exactly when `diagnostics` is empty.
- `diagnostics` is an array, possibly empty, in finding order.
- `path` is the absolute file the finding belongs to, usually the package README.
- `line` is the 1-based source line; findings about a whole file use `1`.
- `rule` is the stable identifier to filter or suppress on, such as `heading.order`,
  `heading.missing`, `separator.count`, `config` or `readme.missing`.
- `message` is human-readable detail. Do not parse it; safe automation should use `rule`,
  `path` and `line`.

`schema` and `outline --format json` also print JSON, but the diagnostic report shape above
applies only to `check`.

### Stdout, stderr and error reports

- Passing text checks print `README standards passed for N package(s).` to stdout.
- Failing text checks print one `path:line: rule: message` line per diagnostic to stderr.
- JSON mode writes the report to stdout for both passing and failing checks; findings do
  not also go to stderr.
- Handled errors print `readme-standards: <message>` to stderr, exit 2, and produce no JSON
  report even when `--format json` was requested.
- `scaffold`, `repair` and `render` previews print a diff to stdout and exit 0; with
  `--write` they exit 1 when the resulting README still has findings.
- `examples` prints its success sentence to stdout and findings to stderr.

## Initial scope and limitations

No Cargo/npm/container manifest adapter, source-distribution content parity check, remote
badge/link liveness check, automatic prose author, semantic documentation score, external
certifier, or index publication command is implemented. Wheel and stdout checks validate
their stated scope; a test-file reference alone does not prove tests were executed. Additional
example assets/services/credential-dependent examples require an integration test adapter.
