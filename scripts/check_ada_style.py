#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Matthias Weidle
# SPDX-License-Identifier: GPL-2.0-or-later

"""Check Ada source layout without loading a GNAT project."""

import argparse
from collections import Counter
from difflib import SequenceMatcher
from itertools import groupby, pairwise
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tomllib
from typing import NamedTuple

try:
    import libadalang as lal
except ImportError as error:
    print(f"check-ada-style: cannot import Libadalang: {error}",
          file=sys.stderr)
    raise SystemExit(2) from error


SOURCE_CHARSET = "iso-8859-1"

RULES = {
    "with-layout": "Put one package per context 'with' clause "
                   "and one clause per line.",
    "profile-opening": "Start a multiline profile's '(' on the next line, "
                       "indented two columns from its header.",
    "formal-layout": "Put each formal parameter on its own line.",
    "body-is": "Put the subprogram body's 'is' on its own line.",
    "package-is": "Put the package's 'is' on the same line as its name.",
    "named-actual-layout": "Put each named argument on its own line.",
    "arrow-alignment": "Align the group's '=>' tokens in one column.",
    "colon-alignment": "Align the group's ':' tokens in one column.",
    "subprogram-separator": "Separate package-level subprogram bodies "
                            "with one line of {widths} hyphens.",
    "contract-comment": "Add an adjacent contract comment to the declaration.",
    "contract-comment-gap": "Leave a blank line after the declaration "
                            "and its contract comment.",
    "control-block-gap": "Separate consecutive multiline if and loop "
                         "blocks with a blank line.",
    "declare-block-gap": "Leave a blank line before 'declare' after a block.",
    "final-newline": "End the source file with a newline.",
}
BASE_ONLY_RULES = frozenset(("control-block-gap", "declare-block-gap"))


class Profile(NamedTuple):
    source_dirs: tuple[PurePosixPath, ...]
    rules: frozenset[str]
    package_is_allows_multiline_aspects: bool
    separator_widths: tuple[int, ...]


def load_profile(path):
    with path.open("rb") as source:
        data = tomllib.load(source)

    unknown_keys = data.keys() - set(Profile._fields)
    if unknown_keys:
        keys = ", ".join(sorted(unknown_keys))
        raise ValueError(f"{path}: unknown profile keys: {keys}")

    directories = data.get("source_dirs")
    if (not isinstance(directories, list) or not directories
            or any(not isinstance(item, str) or not item for item in directories)):
        raise ValueError(f"{path}: source_dirs must list source directories")
    source_dirs = tuple(PurePosixPath(item) for item in directories)
    if any(item.is_absolute() or ".." in item.parts for item in source_dirs):
        raise ValueError(f"{path}: source_dirs must be relative to the project")

    rules = data.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError(f"{path}: rules must list at least one rule identifier")
    for rule in rules:
        if not isinstance(rule, str) or rule not in RULES:
            raise ValueError(f"{path}: unknown rule {rule!r}")

    allows_aspects = data.get("package_is_allows_multiline_aspects", False)
    if not isinstance(allows_aspects, bool):
        raise ValueError(f"{path}: package_is_allows_multiline_aspects "
                         "must be a boolean")

    widths = data.get("separator_widths", [73])
    if (not isinstance(widths, list) or not widths
            or any(type(width) is not int or width < 3 for width in widths)):
        raise ValueError(f"{path}: separator_widths must list integers >= 3")

    return Profile(source_dirs, frozenset(rules), allows_aspects, tuple(widths))


class Finding(NamedTuple):
    rule: str
    token: lal.Token
    declaration: tuple[str, ...] = ()


def shared_line_starts(items, header_end):
    """Find items that start on a line already used by the profile or call."""
    starts = Counter(item.sloc_range.start.line for item, _ in items)
    previous_end = header_end
    for item, end in items:
        line = item.sloc_range.start.line
        if line == previous_end or starts[line] > 1:
            yield item
        previous_end = end


def alignment_issues(rule, tokens):
    """Compare column positions of separators on distinct source lines."""
    tokens = list(tokens)
    if len(tokens) < 2:
        return
    locations = [token.sloc_range.start for token in tokens]
    if len({location.line for location in locations}) != len(tokens):
        return

    column = locations[0].column
    for token, location in zip(tokens[1:], locations[1:]):
        if location.column != column:
            yield Finding(rule, token)


def layout_issues(unit, content, settings):
    root = unit.root

    # Libadalang locations are relative to the file, but unit.text may
    # exclude header comments and blank lines before the first Ada token.
    lines = content.decode(SOURCE_CHARSET).split("\n")
    check_arrows = "arrow-alignment" in settings.rules
    check_colons = "colon-alignment" in settings.rules
    yield from with_clause_issues(root)

    for profile in root.findall(lal.Params):
        opening = profile.token_start
        header_end = opening.previous.sloc_range.end.line
        is_subprogram = isinstance(profile.parent, lal.SubpSpec)
        if is_subprogram and profile.sloc_range.end.line > header_end:
            header = lines[header_end - 1].expandtabs()
            indent = len(header) - len(header.lstrip())
            location = opening.sloc_range.start
            if (location.line != header_end + 1
                    or location.column - 1 != indent + 2):
                yield Finding("profile-opening", opening)
        if is_subprogram and check_colons:
            colons = (param.f_ids[-1].token_end.next for param in profile.f_params)
            yield from alignment_issues("colon-alignment", colons)

        # A grouped declaration has one item per defining name. The last
        # name occupies the rest of the declaration, including its default.
        names = []
        for spec in profile.f_params:
            ids = list(spec.f_ids)
            names.extend((name, name.sloc_range.end.line) for name in ids[:-1])
            names.append((ids[-1], spec.sloc_range.end.line))
        if len(names) < 2:
            continue

        for name in shared_line_starts(names, header_end):
            yield Finding("formal-layout", name.token_start)

    for body in root.findall(lal.SubpBody):
        header_end = (body.f_aspects or body.f_subp_spec).token_end
        keyword = header_end.next
        # With trivia disabled, the next token is the body's 'is'.
        line = keyword.sloc_range.start.line
        if line in (header_end.sloc_range.end.line,
                    keyword.next.sloc_range.start.line):
            yield Finding("body-is", keyword)

    for call in root.findall(lal.CallExpr):
        if (not isinstance(call.f_suffix, lal.AssocList)
                or call.sloc_range.start.line == call.sloc_range.end.line):
            continue
        header_end = call.f_name.sloc_range.end.line
        arguments = [(arg, arg.sloc_range.end.line) for arg in call.f_suffix]
        for argument in shared_line_starts(arguments, header_end):
            if isinstance(argument, lal.ParamAssoc) and argument.f_designator:
                yield Finding("named-actual-layout", argument.token_start)
        if check_arrows:
            arrows = (arg.f_designator.token_end.next for arg in call.f_suffix
                      if isinstance(arg, lal.ParamAssoc) and arg.f_designator)
            yield from alignment_issues("arrow-alignment", arrows)

    if check_arrows:
        yield from aggregate_arrow_issues(root)
    if check_colons:
        yield from declaration_colon_issues(root, lines)
    gap_rules = settings.rules & BASE_ONLY_RULES
    if gap_rules:
        yield from statement_gap_issues(root, lines, gap_rules)

    yield from package_is_issues(root,
                                settings.package_is_allows_multiline_aspects)
    yield from separator_issues(root, lines, settings.separator_widths)
    yield from contract_issues(root, lines)


def aggregate_arrow_issues(root):
    for aggregate in root.findall(lal.BaseAggregate):
        if aggregate.sloc_range.start.line == aggregate.sloc_range.end.line:
            continue
        arrows = (assoc.f_designators.token_end.next
                  for assoc in aggregate.f_assocs
                  if isinstance(assoc, lal.AggregateAssoc)
                  and len(assoc.f_designators) > 0)
        yield from alignment_issues("arrow-alignment", arrows)


def declaration_colon_issues(root, lines):
    kinds = (lal.ObjectDecl, lal.ComponentDecl)
    scopes = {}
    for declaration in root.finditer(lambda node: isinstance(node, kinds)):
        siblings = declaration.parent
        if isinstance(siblings, lal.AdaNodeList):
            scopes[siblings] = None

    # Keep each direct declaration list separate, including record variants.
    for declarations in scopes:
        colons = []
        previous_end = None
        for declaration in declarations:
            has_colon = isinstance(declaration, kinds)
            start = declaration.sloc_range.start.line - 1
            if not has_colon or (previous_end is not None and any(
                    not line.strip() or line.lstrip().startswith("--")
                    for line in lines[previous_end:start])):
                yield from alignment_issues("colon-alignment", colons)
                colons = []
            if has_colon:
                colons.append(declaration.f_ids[-1].token_end.next)
                previous_end = declaration.sloc_range.end.line
            else:
                previous_end = None
        yield from alignment_issues("colon-alignment", colons)


def is_return_or_raise_guard(statement):
    return (isinstance(statement, lal.IfStmt)
            and len(statement.f_alternatives) == 0
            and statement.f_else_part is None
            and len(statement.f_then_stmts) == 1
            and isinstance(statement.f_then_stmts[0],
                           (lal.ReturnStmt, lal.RaiseStmt)))


def statement_gap_issues(root, lines, rules):
    """Check selected boundaries between statements in the same scope."""
    controls = (lal.IfStmt, lal.BaseLoopStmt)
    blocks = (*controls, lal.CaseStmt, lal.DeclBlock)
    check_controls = "control-block-gap" in rules
    check_declares = "declare-block-gap" in rules

    for statements in root.findall(lal.StmtList):
        for previous, following in pairwise(statements):
            if (check_declares and isinstance(previous, blocks)
                    and isinstance(following, lal.DeclBlock)):
                rule = "declare-block-gap"
            elif (check_controls
                  and all(isinstance(item, controls)
                          and item.sloc_range.start.line < item.sloc_range.end.line
                          for item in (previous, following))
                  and not (is_return_or_raise_guard(previous)
                           and is_return_or_raise_guard(following))):
                rule = "control-block-gap"
            else:
                continue

            end = previous.sloc_range.end.line
            start = following.sloc_range.start.line - 1
            if not any(not line.strip() or line.lstrip().startswith("--")
                       for line in lines[end:start]):
                yield Finding(rule, following.token_start)


def with_clause_issues(root):
    previous_end = 0
    for clause in root.findall(lal.WithClause):
        if clause.sloc_range.start.line == previous_end:
            yield Finding("with-layout", clause.token_start)
        for package in list(clause.f_packages)[1:]:
            yield Finding("with-layout", package.token_start)
        previous_end = clause.sloc_range.end.line


def package_is_issues(root, allow_multiline_aspects):
    for package in root.finditer(
            lambda node: isinstance(node, (lal.BasePackageDecl, lal.PackageBody))):
        name = package.f_package_name
        aspects = package.f_aspects
        if aspects and allow_multiline_aspects:
            continue
        keyword = (aspects or name).token_end.next
        if keyword.sloc_range.start.line != name.sloc_range.end.line:
            yield Finding("package-is", keyword)


def separator_issues(root, lines, widths):
    for package in root.findall(lal.PackageBody):
        for previous, current in pairwise(package.f_decls.f_decls):
            if not (isinstance(previous, lal.SubpBody)
                    and isinstance(current, lal.SubpBody)):
                continue
            gap = lines[previous.sloc_range.end.line:
                        current.sloc_range.start.line - 1]
            separators = [len(line) for line in map(str.strip, gap)
                          if len(line) > 2 and not line.strip("-")]
            if len(separators) != 1 or separators[0] not in widths:
                yield Finding("subprogram-separator", current.token_start)


def needs_contract_comment(node):
    if isinstance(node, (lal.SubpDecl, lal.AbstractSubpDecl,
                         lal.GenericSubpDecl)):
        return True
    # In a specification, these forms declare the contract and implementation
    # together. In a body they can complete an already documented declaration.
    return (isinstance(node, (lal.NullSubpDecl, lal.ExprFunction))
            and isinstance(node.parent.parent, (lal.PublicPart, lal.PrivatePart)))


def comment_text(line):
    """Return the text of an ordinary Ada comment, including empty lines."""
    line = line.strip()
    if not line.startswith("--") or line.startswith(("---", "--!", "--#")):
        return None
    text = line[2:].strip()
    return None if text.endswith("--") else text


def adjacent_comment(lines, first, step, indent, *, has_text=False):
    """Return the line indexes occupied by an adjacent prose comment."""
    index = first
    while 0 <= index < len(lines) and lines[index].startswith(indent + "--"):
        text = comment_text(lines[index][len(indent):])
        if text is None:
            break
        has_text |= any(char.isalnum() for char in text)
        index += step
    if has_text and index != first:
        last = index - step
        return range(min(first, last), max(first, last) + 1)
    return None


def contract_comment(lines, decl, used):
    first = decl.sloc_range.start.line - 1
    last = decl.sloc_range.end.line - 1
    indent = lines[first][:len(lines[first]) - len(lines[first].lstrip())]
    inline = comment_text(lines[last][decl.sloc_range.end.column - 1:])
    if inline and any(char.isalnum() for char in inline):
        continuation = adjacent_comment(lines, last + 1, 1, indent,
                                        has_text=True)
        block = range(last, continuation.stop if continuation else last + 1)
        if used.isdisjoint(block):
            return block

    for start, step in ((first - 1, -1), (last + 1, 1)):
        block = adjacent_comment(lines, start, step, indent)
        if block is not None and used.isdisjoint(block):
            return block
    return None


def contract_issues(root, lines):
    used = set()
    for decl in root.finditer(needs_contract_comment):
        block = contract_comment(lines, decl, used)
        if block is None:
            rule = "contract-comment"
        else:
            used.update(block)
            next_decl = decl.next_sibling
            while (next_decl is not None
                   and not isinstance(next_decl, lal.BasicDecl)):
                next_decl = next_decl.next_sibling
            if next_decl is None:
                continue
            after = max(decl.sloc_range.end.line, block.stop)
            if any(not line.strip()
                   for line in lines[after:next_decl.sloc_range.start.line - 1]):
                continue
            rule = "contract-comment-gap"

        # A contract is due when the declaration changes, even if its
        # previous version also lacked a comment or the required blank line.
        words = tuple(token.text.casefold()
                      if token.kind == "Identifier" or token.text.isalpha()
                      else token.text for token in decl.tokens)
        yield Finding(rule, decl.token_start, words)


def tokens_in_line_context(unit):
    """Associate each token with the code on the same line."""
    for _, tokens in groupby(unit.iter_tokens(),
                             key=lambda token: token.sloc_range.start.line):
        line = tuple((token.kind, token.text) for token in tokens)
        for lexeme in line:
            yield (line, lexeme)


def matching_tokens(before, after):
    """Yield matching token ranges as (old start, new start, length)."""
    old_tokens = list(tokens_in_line_context(before))
    new_tokens = list(tokens_in_line_context(after))
    if old_tokens == new_tokens:
        yield 0, 0, len(old_tokens)
        return

    # Prefer matches that retain their line layout. Align just the lexemes
    # inside replacements so a repeated call with different line breaks
    # cannot take precedence over a copy whose layout stayed the same.
    for tag, start, end, new_start, new_end in SequenceMatcher(
            None, old_tokens, new_tokens, autojunk=False).get_opcodes():
        if tag == "equal":
            yield start, new_start, end - start
        elif tag == "replace":
            old_lexemes = [lexeme for _, lexeme in old_tokens[start:end]]
            new_lexemes = [lexeme for _, lexeme in new_tokens[new_start:new_end]]
            edits = SequenceMatcher(
                None, old_lexemes, new_lexemes, autojunk=False).get_opcodes()
            for edit, old_first, old_last, new_first, new_last in edits:
                # The lexeme may change at an existing occurrence, for
                # example when a formal parameter is renamed.
                if (edit == "equal"
                        or (edit == "replace"
                            and [kind for kind, _
                                 in old_lexemes[old_first:old_last]]
                            == [kind for kind, _
                                in new_lexemes[new_first:new_last]])):
                    yield (start + old_first, new_start + new_first,
                           old_last - old_first)


def new_layout_issues(before, after, base_content, content, settings):
    """Keep new findings and contract findings on edited declarations."""
    current = list(layout_issues(after, content, settings))
    previous = {}
    for rule, token, declaration in layout_issues(before, base_content, settings):
        previous.setdefault(token.index, []).append((rule, declaration))
    if not current or not previous:
        return current

    existing = set()
    for old_start, new_start, length in matching_tokens(before, after):
        for offset in range(length):
            for rule, declaration in previous.get(old_start + offset, ()):
                existing.add((rule, new_start + offset, declaration))
    return [issue for issue in current
            if (issue.rule, issue.token.index, issue.declaration) not in existing]


def git(*args):
    return subprocess.check_output(["git", *args])


def tracked_sources(settings):
    paths = git("ls-files", "-z", "--", "*.ads", "*.adb")
    selected = []
    unmatched = set(settings.source_dirs)
    for name in paths.split(b"\0"):
        if not name:
            continue
        filename = os.fsdecode(name)
        directory = PurePosixPath(filename).parent
        matches = [folder for folder in settings.source_dirs
                   if directory.is_relative_to(folder)]
        if matches:
            selected.append(filename)
            unmatched.difference_update(matches)
    if unmatched:
        directories = ", ".join(sorted(map(str, unmatched)))
        raise ValueError(
            f"no Ada source files selected for source_dirs: {directories}")
    return selected


def changed_sources(base, files):
    """Yield the current path and its path in the base, if it had one."""
    selected = {os.path.relpath(path): path for path in files}
    changes = git("diff", "--relative", "--name-status", "-z",
                  "--no-ext-diff", "--find-renames", "--diff-filter=AMRT",
                  "--ignore-submodules=all", base, "--")
    fields = iter(changes.split(b"\0")[:-1])
    for status in fields:
        path = os.fsdecode(next(fields))
        old_path = path
        if status.startswith(b"R"):
            path = os.fsdecode(next(fields))
        elif status == b"A":
            old_path = None
        if path in selected:
            yield selected[path], old_path


def report_parse_errors(unit, prefix=""):
    diagnostics = unit.diagnostics
    for diagnostic in diagnostics:
        print(prefix + unit.format_gnu_diagnostic(diagnostic), file=sys.stderr)
    return bool(diagnostics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*",
                        help="Ada sources (default: tracked files)")
    parser.add_argument("--base", metavar="REV",
                        help="report new findings compared with Git revision REV")
    parser.add_argument("--profile", metavar="FILE", type=Path, required=True,
                        help="path to the project's TOML style profile")
    parser.add_argument("--summary-only", action="store_true",
                        help="Omit per-finding diagnostics")
    args = parser.parse_args()
    try:
        settings = load_profile(args.profile)
        files = args.files or tracked_sources(settings)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    widths = " or ".join(map(str, settings.separator_widths))
    if args.base is not None:
        base = git("rev-parse", "--verify", "--end-of-options",
                   f"{args.base}^{{commit}}").decode("ascii").strip()
        sources = list(changed_sources(base, files))
        base_context = lal.AnalysisContext(charset=SOURCE_CHARSET,
                                           with_trivia=False)
    else:
        settings = settings._replace(rules=settings.rules - BASE_ONLY_RULES)
        sources = [(filename, None) for filename in files]

    context = lal.AnalysisContext(charset=SOURCE_CHARSET, with_trivia=False)
    counts = Counter()
    parse_errors = 0
    for filename, old_path in sources:
        content = Path(filename).read_bytes()
        unit = context.get_from_buffer(filename, content)
        if report_parse_errors(unit):
            parse_errors += 1
            continue

        if old_path is None:
            issues = list(layout_issues(unit, content, settings))
        else:
            base_content = git("show", f"{base}:./{old_path}")
            before = base_context.get_from_buffer(old_path, base_content)
            if report_parse_errors(before, f"{args.base}:"):
                parse_errors += 1
                continue
            issues = new_layout_issues(before, unit, base_content, content,
                                       settings)

        if not content.endswith(b"\n") and (
                old_path is None or base_content.endswith(b"\n")):
            issues.append(Finding("final-newline", unit.last_token))

        for rule, token, _ in issues:
            if rule not in settings.rules:
                continue
            counts[rule] += 1
            if not args.summary_only:
                location = token.sloc_range.start
                print(f"{filename}:{location.line}:{location.column}: "
                      f"{RULES[rule].format(widths=widths)} [{rule}]")

    print(f"Checked {len(sources)} Ada files, {parse_errors} with parse errors.")
    for rule in RULES:
        if rule in settings.rules:
            print(f"{rule}: {counts[rule]}")

    if parse_errors:
        return 2
    return int(bool(counts))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"check-ada-style: {error}", file=sys.stderr)
        sys.exit(2)
