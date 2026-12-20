# Ada Style

Ada Style reports source layout findings in Ada files using Libadalang.
It accepts explicit files or checks the Git-tracked Ada sources in the
current checkout. Pass a Git base revision to report new findings in a
merge request.

The checker, tests and dependency pin were imported byte-for-byte from
the Abuild Ada style checker spike, whose working tree was based on
Abuild revision `bbaa0070a`.

## Setup

Use Debian Trixie on Linux AMD64 or ARM64 with Git and Python 3.13.
Install the pinned Libadalang wheel in the environment used to run the
checker and tests. A local wheelhouse supports offline installation.

```sh
python3 -m pip install --no-index --no-deps --only-binary=:all: \
    --require-hashes --find-links=/path/to/wheelhouse \
    -r scripts/ada-style-requirements.txt
```

## Check a project

Run the checker from the root of the project being checked. The default
file selection inherited from Abuild is tracked `.ads` and `.adb` files
under `src`, `tools`, `tests` and `parser`. Pass file paths explicitly
to select a different set, including files in other directories.

```sh
checker=/path/to/ada-style/scripts/check_ada_style.py
python3 "$checker" src/example.ads src/example.adb
```

For a merge request, pass its base commit as `--base`. For example, a
topic targeting `origin/master` can use:

```sh
base=$(git merge-base HEAD origin/master) &&
    python3 "$checker" --base "$base"
```

The base commit must be available locally. The checker compares complete
versions of changed files with the current working tree, including
uncommitted edits. Add new Ada files to the index before comparing. The
checker follows renames detected by Git and skips deleted files.

Findings include the source file, line, column and rule identifier.
`--summary-only` prints counts. Exit status `0` means the checked files
are clean, `1` means style findings, and `2` means a parse, file, Git or
dependency error.

The imported rules cover context clauses, subprogram profiles, placement
of `is`, multiline named arguments, body separators, contract comments and
the final newline. The base comparison also reports existing contract
comment defects on materially changed declarations.

## Tests

Run the suite from this repository's root with the pinned dependency
installed. The merge-request fixtures create their own Git repositories.

```sh
python3 scripts/tests/test_ada_style.py
```

## Licence

The imported Abuild material is licensed under GPL-2.0-or-later.
See [COPYING](COPYING) for the GNU General Public License version 2 text.
