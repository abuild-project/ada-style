# Changelog

This document lists user-visible changes in Ada Style.

## Unreleased

## 0.1.0 - 2026-12-23

First release.

### Added

- Fourteen rules check the layout of Ada source files, including context
  clauses, profiles, alignment, separators and contract comments. The
  [README](README.md#rules) describes each rule.
- Each project selects its source directories and rules in a TOML profile
  passed with `--profile`.
- `--base` compares changed files with a Git revision and reports new
  findings. `control-block-gap` and `declare-block-gap` run only in this
  mode.
- Setup is tested on Debian Trixie with Python 3.13 on AMD64 and ARM64,
  using the hash-pinned Libadalang `27.1rc20261126`.
