import subprocess
import zipfile
from unittest.mock import patch

import pytest

from readme_standards.artifacts import check_wheel
from readme_standards.cli import main


def wheel(
    package,
    tmp_path,
    *,
    description=None,
    name="example-package",
    version="0.1.0",
    notice=True,
    content_type="text/markdown",
    license_expression="Apache-2.0",
    license_text=None,
):
    path = tmp_path / "example_package-0.1.0-py3-none-any.whl"
    metadata = f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n"
    if content_type is not None:
        metadata += f"Description-Content-Type: {content_type}\n"
    metadata += (
        f"License-Expression: {license_expression}\nLicense-File: LICENSE\nLicense-File: NOTICE\n\n"
    )
    metadata += package.readme.read_text("utf-8") if description is None else description
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("example_package-0.1.0.dist-info/METADATA", metadata)
        for filename in ("LICENSE", "NOTICE"):
            if filename != "NOTICE" or notice:
                contents = package.local(filename).read_bytes()
                if filename == "LICENSE" and license_text is not None:
                    contents = license_text
                archive.writestr(f"example_package-0.1.0.dist-info/licenses/{filename}", contents)
    return path


def test_wheel_readme_and_legal_documents(package, tmp_path):
    assert check_wheel(package, wheel(package, tmp_path)) == []


@pytest.mark.parametrize(
    "options,rule",
    [
        ({"description": "stale README"}, "wheel.readme"),
        ({"notice": False}, "wheel.legal"),
        ({"name": "wrong-package"}, "wheel.name"),
        ({"version": "9.0"}, "wheel.version"),
    ],
)
def test_wheel_mismatches_fail(package, tmp_path, options, rule):
    assert rule in {d.rule for d in check_wheel(package, wheel(package, tmp_path, **options))}


def test_wheel_rejects_a_file_that_is_not_a_zip(package, tmp_path):
    path = tmp_path / "broken.whl"
    path.write_bytes(b"this is not a zip archive")
    assert {d.rule for d in check_wheel(package, path)} == {"wheel.invalid"}


@pytest.mark.parametrize(
    "entries",
    [
        [],
        ["a.dist-info/METADATA", "b.dist-info/METADATA"],
    ],
)
def test_wheel_requires_exactly_one_metadata_entry(package, tmp_path, entries):
    path = tmp_path / "metadata.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for entry in entries:
            archive.writestr(entry, "Metadata-Version: 2.4\nName: example-package\n")
    assert {d.rule for d in check_wheel(package, path)} == {"wheel.metadata"}


def test_wheel_rejects_a_mismatched_license_expression(package, tmp_path):
    issues = check_wheel(package, wheel(package, tmp_path, license_expression="MIT"))
    assert {d.rule for d in issues} == {"wheel.license"}


@pytest.mark.parametrize("filename", ["LICENSE", "NOTICE"])
@pytest.mark.parametrize("wheel_eol,source_eol", [(b"\n", b"\r\n"), (b"\r\n", b"\n")])
def test_wheel_accepts_legal_line_ending_conversion(
    package, tmp_path, filename, wheel_eol, source_eol
):
    document = package.local(filename)
    lines = [b"First line", b"Second line", b""]
    document.write_bytes(wheel_eol.join(lines))
    archive = wheel(package, tmp_path)
    document.write_bytes(source_eol.join(lines))

    assert check_wheel(package, archive) == []


@pytest.mark.parametrize("filename", ["LICENSE", "NOTICE"])
@pytest.mark.parametrize("changed", [b"Edited\r\n", b"Terms \r\n", b"Terms", b"Terms\r"])
def test_wheel_rejects_other_legal_document_changes(package, tmp_path, filename, changed):
    document = package.local(filename)
    document.write_bytes(b"Terms\n")
    archive = wheel(package, tmp_path)
    document.write_bytes(changed)

    issues = check_wheel(package, archive)
    assert [issue.rule for issue in issues] == ["wheel.legal"]
    assert filename in issues[0].message


def test_wheel_rejects_changed_license_contents(package, tmp_path):
    issues = check_wheel(package, wheel(package, tmp_path, license_text=b"different terms"))
    assert {d.rule for d in issues} == {"wheel.legal"}


@pytest.mark.parametrize("content_type", ["text/markdown", "text/markdown; charset=UTF-8"])
def test_wheel_accepts_markdown_media_types(package, tmp_path, content_type):
    assert check_wheel(package, wheel(package, tmp_path, content_type=content_type)) == []


@pytest.mark.parametrize("content_type", ["text/markdownish", "text/plain", None])
def test_wheel_rejects_other_media_types(package, tmp_path, content_type):
    issues = check_wheel(package, wheel(package, tmp_path, content_type=content_type))
    assert {d.rule for d in issues} == {"wheel.content-type"}


@pytest.mark.parametrize("timeout", [None, 7])
def test_example_timeout_reports_name_and_limit(package, tmp_path, capsys, timeout):
    if timeout is not None:
        package.settings["examples"]["quick_start"]["timeout"] = timeout
    limit = timeout or 30
    path = wheel(package, tmp_path)
    with (
        patch("readme_standards.cli.load_package", return_value=package),
        patch("readme_standards.artifacts.venv.EnvBuilder"),
        patch("readme_standards.artifacts.subprocess.run") as run,
    ):
        run.side_effect = [None, subprocess.TimeoutExpired("quick_start.py", limit)]
        status = main(["examples", "--root", str(package.root), "--wheel", str(path)])
    assert run.call_args.kwargs["timeout"] == limit
    assert status == 2
    assert (
        capsys.readouterr().err
        == f"readme-standards: quick_start exceeded its {limit}-second timeout.\n"
    )
