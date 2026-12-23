# Ada Style

Ada Style reports source layout findings in Ada files using Libadalang.
It accepts explicit files or checks the Git-tracked Ada sources in the
current checkout. Pass a Git base revision to report new findings in a
merge request.

## Setup

Setup is tested on Debian Trixie with Python 3.13 on AMD64 and ARM64.
Install the system packages as root.

```sh
apt-get update
apt-get install -y git python3 python3-venv
```

Clone a release and install the hash-pinned Libadalang wheel from PyPI
in a virtual environment.

```sh
git clone --branch v0.1.0 \
    https://github.com/abuild-project/ada-style.git
cd ada-style
python3 -m venv .venv
.venv/bin/python -m pip install --no-deps --only-binary=:all: \
    --require-hashes -r scripts/ada-style-requirements.txt
```

For offline installation, create the same virtual environment and use
a local wheelhouse in place of PyPI.

```sh
.venv/bin/python -m pip install --no-deps --only-binary=:all: \
    --require-hashes --no-index --find-links=/path/to/wheelhouse \
    -r scripts/ada-style-requirements.txt
```

Pin an exact release in your project, since a later one can report
additional findings for the same profile. The [changelog](CHANGELOG.md)
describes each [release](https://github.com/abuild-project/ada-style/releases).

## Check a project

Each project maintains its own profile, usually as `ada-style.toml` in
the project root. Pass its path with the required `--profile FILE` option.
`source_dirs` is relative to the current directory, so run the checker
from the project root. Both `source_dirs` and `rules` must be nonempty.

```toml
source_dirs = ["src", "tests"]
rules = [
    "with-layout",
    "profile-opening",
    "package-is",
    "arrow-alignment",
    "colon-alignment",
    "control-block-gap",
    "declare-block-gap",
    "subprogram-separator",
    "final-newline",
]
package_is_allows_multiline_aspects = false
separator_widths = [73]
```

By default, the checker selects Git-tracked `.ads` and `.adb` files in
the listed directories. Explicit file arguments override this selection.
Without explicit files, each entry in `source_dirs` must match at least
one tracked Ada file.
The summary shows counts for the rules active in the selected mode. The optional
`package_is_allows_multiline_aspects` boolean defaults to `false`.
`separator_widths` defaults to `[73]`.

```sh
ada_style_dir=/path/to/ada-style
checker="$ada_style_dir/scripts/check_ada_style.py"
ada_style_python="$ada_style_dir/.venv/bin/python"
cd /path/to/project
"$ada_style_python" "$checker" --profile ada-style.toml
"$ada_style_python" "$checker" --profile ada-style.toml src/example.ads src/example.adb
```

For a merge request, pass its base commit as `--base`. For example, a
topic targeting `origin/master` can use:

```sh
base=$(git merge-base HEAD origin/master) &&
    "$ada_style_python" "$checker" --profile ada-style.toml --base "$base"
```

The base commit must be available locally. The checker compares complete
versions of changed files with the current working tree, including
uncommitted edits. Add new Ada files to the index before comparing. The
checker follows renames detected by Git and skips deleted files. It
applies the profile from the working tree to both versions. Review the
profile's diff itself for any rules the merge request relaxes.

Findings include the source file, line, column and rule identifier.
`--summary-only` prints counts. Exit status `0` means the checked files
are clean, `1` means style findings, and `2` means a profile, source
selection, parse, file, Git or dependency error.

## Rules

- `with-layout` requires one package per context `with` clause and one
  clause per line.
  [Example](doc/rule-examples.md#with-layout)
- `profile-opening` places the opening parenthesis of a subprogram's
  parameter list on the line immediately after its header, two columns
  in from the header's indentation, when the list extends beyond the
  header line. It includes access-to-subprogram profiles. Line breaks
  confined to a function result are outside this rule.
  [Example](doc/rule-examples.md#profile-opening)
- `formal-layout` requires each formal parameter in a profile with more
  than one parameter to start on its own line. Grouped declarations count
  each name separately. The next parameter needs a new line after the
  end of the preceding parameter, including a multiline type or default.
  [Example](doc/rule-examples.md#formal-layout)
- `body-is` places the `is` of a subprogram body on its own code line.
  Expression functions, null procedures and separate stubs are outside
  this rule.
  [Example](doc/rule-examples.md#body-is)
- `package-is` places `is` on the line where the package name ends in
  package declarations and bodies, including generic package declarations.
  With `package_is_allows_multiline_aspects` enabled, packages with
  aspects can place `is` on a subsequent line.
  [Example](doc/rule-examples.md#package-is)
- `named-actual-layout` requires a separate line for each named argument
  in a multiline call. Single-line calls and aggregates are outside
  this rule.
  [Example](doc/rule-examples.md#named-actual-layout)
- `arrow-alignment` aligns `=>` in named arguments of multiline calls
  and in named associations of all multiline aggregates, including
  record, array, extension and delta aggregates. It includes
  `others =>` and compares groups of two or more arrows when each is
  on a separate line, using the first arrow as the diagnostic reference.
  A long name that shifts its arrow out of the column still produces
  a finding when `=>` ends the line and the value wraps.
  [Example](doc/rule-examples.md#arrow-alignment)
- `colon-alignment` aligns `:` within the formal parameter list of a
  subprogram, consecutive record fields and consecutive object
  declarations such as variables and typed constants. It checks groups
  of two or more colons when each is on a separate line, using the first
  colon as the diagnostic reference. Blank lines, standalone comments
  and intervening declarations separate field and object groups. A
  trailing comment stays with its declaration. Each scope and record
  variant is checked separately.
  [Example](doc/rule-examples.md#colon-alignment)
- `subprogram-separator` requires one plain hyphen line between
  consecutive subprogram bodies declared directly in a package body.
  The number of hyphens must be one of the configured `separator_widths`.
  [Example](doc/rule-examples.md#subprogram-separator)
- `contract-comment` requires adjacent prose for a covered subprogram
  declaration. Place the comment at the declaration's indentation on
  the preceding or following line, or inline after the final semicolon.
  [Example](doc/rule-examples.md#contract-comment)
- `contract-comment-gap` requires a blank line after the declaration and
  its comment before the next declaration or body.
  [Example](doc/rule-examples.md#contract-comment-gap)
- `control-block-gap` requires a blank line between consecutive
  multiline `if` and loop statements at the same nesting level. An `if`
  with no `elsif` or `else` and a single `return` or `raise` counts as a
  guard. Consecutive guards can stay together.
  [Example](doc/rule-examples.md#control-block-gap)
- `declare-block-gap` requires a blank line before a `declare` block
  immediately following an `if`, `case`, loop or `declare` block at the
  same nesting level.
  [Example](doc/rule-examples.md#declare-block-gap)
- `final-newline` requires a newline at the end of each source file.
  [Example](doc/rule-examples.md#final-newline)

The two block-gap rules run only with `--base`, so they report newly
introduced findings. A standalone comment line between the statements
also satisfies either rule.

Contract comment checks cover ordinary, abstract and generic subprogram
declarations, including local forward declarations. They also cover
null procedures and expression functions in package specifications.
Bodies that serve as their own declarations, generic formal subprograms,
and null procedures and expression functions in bodies are outside that
scope.

Comment ownership follows placement. A comment directly between a
declaration outside the contract check and a covered subprogram declaration
counts for the latter. Indent with spaces since the checker does not
support tabs.

The checker verifies comment placement and the presence of prose. The
contract's meaning is reviewed separately. The base comparison also
reports existing contract comment defects on materially changed
declarations.

## Tests

Run the suite from this repository's root using the virtual environment.
The merge-request fixtures create their own Git repositories.

```sh
.venv/bin/python scripts/tests/test_ada_style.py
```

## Contributing

The test suite must pass. Add tests and a before-and-after pair in
the [rule examples](doc/rule-examples.md) for each new or changed rule.
Describe user-visible changes under Unreleased in the
[changelog](CHANGELOG.md).
Contributions are licensed under GPL-2.0-or-later. Follow the private
reporting process in [SECURITY.md](SECURITY.md) for security issues.

## Licence

Copyright © 2026 Matthias Weidle.

Ada Style is licensed under GPL-2.0-or-later. See [COPYING](COPYING)
for the GNU General Public License version 2 text.
