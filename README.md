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

## Rules

- `with-layout` requires one package per context `with` clause and one
  clause per line.
- `profile-opening` places the opening parenthesis of a multiline
  subprogram profile on the line immediately after its header, two
  columns in from the header's indentation. It includes
  access-to-subprogram profiles and profiles where only the function
  result wraps.
- `formal-layout` requires each formal parameter in a profile with more
  than one parameter to start on its own line. Grouped declarations count
  each name separately. The next parameter needs a new line after the
  end of the preceding parameter, including a multiline type or default.
- `body-is` places the `is` of a subprogram body on its own code line.
  Expression functions, null procedures and separate stubs are outside
  this rule.
- `package-is` places `is` on the line where the package name ends in
  package declarations and bodies, including generic package declarations.
- `named-actual-layout` requires a separate line for each named argument
  in a multiline call. Single-line calls and aggregates are outside
  this rule.
- `subprogram-separator` requires one plain line of 73 hyphens between
  consecutive subprogram bodies declared directly in a package body.
- `contract-comment` requires adjacent prose for a covered subprogram
  declaration. Place the comment at the declaration's indentation on
  the preceding or following line, or inline after the final semicolon.
- `contract-comment-gap` requires a blank line after the declaration and
  its comment before the next declaration or body.
- `final-newline` requires a newline at the end of each source file.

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

Run the suite from this repository's root with the pinned dependency
installed. The merge-request fixtures create their own Git repositories.

```sh
python3 scripts/tests/test_ada_style.py
```

## Licence

The imported Abuild material is licensed under GPL-2.0-or-later.
See [COPYING](COPYING) for the GNU General Public License version 2 text.
