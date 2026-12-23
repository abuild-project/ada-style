# Security

## Supported version

The current state of `main` receives security fixes.

## Reporting

Report vulnerabilities through
[GitHub private vulnerability reporting](https://github.com/abuild-project/ada-style/security/advisories/new).
If private reporting is unavailable, open an issue limited to asking
for a private contact.

## Scope

The checker reads Ada source files and a TOML profile and invokes Git
in the project checkout. It does not write the source files or the
profile. Git may refresh its index metadata during a base comparison.
