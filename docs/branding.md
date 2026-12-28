# Branding and badge contract

The package name is the H1. Immediately below it, one `branding` managed region
contains all of the following, in order. No additional Markdown heading is introduced.

| Order | Element | Source and scope |
| --- | --- | --- |
| 1 | Linked brand artwork | Shared catalog: absolute HTTPS logo, alt text, project destination |
| 2 | Prominent package identity | Exact project.name, plain HTML text |
| 3 | One-sentence description | project.description |
| 4 | Distribution/version badges | Declared registries, ordered PyPI → crates.io → npm → GHCR |
| 5 | Source version | Explicit project.version, labelled separately from published versions |
| 6 | Runtime compatibility | project.requires-python; no untested platform claims |
| 7 | Architectural layer | Package configuration |
| 8 | Lifecycle | Active, experimental, planning, deprecated, or retired |
| 9 | License | SPDX expression and package license destination |
| 10 | Notice | Package attribution destination or explicit absence of a separate notice |
| 11 | Download/metric badges | Exact distribution identity and explicit metric/time window |
| 12 | README hits | Stable repository + package path + README identity, not a repository-wide counter |
| 13 | README standards | Declared status and evidence destination |
| 14 | Tests | Declared status; identify repository-wide versus package-scoped checks honestly |
| 15 | Certification | Not certified, not applicable, partial, or verified |
| 16 | Governance | Applicable package or shared policy record |
| 17 | Evidence | Actual verification scope and supporting destination |
| 18 | Navigation | Overview · Installation · Quick Start · Usage · API · Contributing · Governance · License |

Badge rows group 4–10 (package facts), 11–12 (metrics), and 13–17 (checks/governance).
An optional SSOT Governance badge follows the Evidence badge, and optional community
badges get their own row before navigation.
The artwork, identity, description, and navigation each have their own centered row.
Exactly one horizontal rule follows the fragment before Overview.

Source-only uv roots omit PyPI badges, download badges, and generated PyPI links.
They still show repository branding and configured checks. Published members show
their own registry badges in their package READMEs.

Published PyPI/npm packages use monthly downloads; crates.io uses total downloads.
GHCR is not assigned a fabricated download count: pull metrics display unavailable unless
an explicitly scoped custom metric is configured. Unpublished projects display unpublished,
not a broken version badge or an invented zero. PyPI/npm/crates version badges are dynamic;
GHCR shows the declared image identity without claiming a registry version lookup.

Built-in badges use a warm charcoal label (`#292421`). Terracotta (`#994525`)
marks package facts, jade green (`#08704E`) marks downloads and README hits, and plum (`#67437E`)
marks verification and governance. Active and verified states use green
(`#24654A`), deprecated and unpublished states use amber (`#805500`), and
retired or failing states use raspberry (`#A32E46`). Warm gray (`#5F584F`)
marks unavailable or inapplicable information. Every badge spells out its meaning
in text, and custom metric images retain their provider's styling.

Catalog example (shared path resolved relative to the package's pyproject.toml):

```toml
[brands.groupsum]
name = "Groupsum"
homepage = "https://github.com/groupsum/readme-standards"
logo_url = "https://raw.githubusercontent.com/groupsum/readme-standards/master/docs/assets/readme-standards.png"
logo_alt = "Groupsum README Standards"
```

Generated fragments are embedded in committed README text, not runtime include directives,
so registry renderers do not need this plugin. Static checks compare the exact fragment
against declared inputs. They do not fetch remote images, validate external service counts,
or prove a linked report's truth. Positive status labels require matching local evidence;
review remains necessary. Private repositories may need a public brand-asset host.

See [badge configuration](configuration.md#optional-community-and-ssot-governance-badges)
for community links and publishing SSOT Registry validation results.

## Brand badge colors

Add a `badge_colors` table to the selected brand in the catalog. Both workspace and
package READMEs use the selected brand. Each entry is optional. For example, to
change the label and fact backgrounds for one brand while preserving status colors:

```toml
[brands.groupsum.badge_colors]
label = "#292F34"
facts = "#008D65"
```

Use quoted six-digit hexadecimal RGB strings, with or without a leading `#`.
The renderer uses uppercase hex without the prefix. Unknown keys and invalid colors
fail configuration loading. Omitted keys keep the following defaults.

| Role | Default | Applies to |
| --- | --- | --- |
| label | 292421 | Label background for generated badges |
| facts | 994525 | Workspace, published PyPI version, source version, Python, layer, license and notice |
| metrics | 08704E | Generated download counts and README hits |
| verification | 67437E | Checks, governance, evidence, GHCR, experimental, partial and Crude |
| positive | 24654A | Active, verified and passing |
| warning | 805500 | Unpublished, deprecated, not certified and stale |
| negative | A32E46 | Retired and failing |
| neutral | 5F584F | Unavailable, not applicable and GitHub Discussions |
| planning | 245D8C | Planning lifecycle |
| crates | 725027 | Published crates.io version |
| npm | A52333 | Published npm version |
| discord | 5865F2 | Discord |

Choose colors that remain readable with white badge text. The SSOT endpoint JSON
uses the selected label and status colors. Custom metric images, GitHub workflow
images and externally hosted endpoints keep their own styling. Regenerate with
`readme-standards render --root . --all --write` and verify with
`readme-standards check --root . --all`.
