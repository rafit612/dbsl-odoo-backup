# CLAUDE.md

This module follows the guidance in **[AGENTS.md](AGENTS.md)** — read it first.
It covers the multi-version layout, dev/test commands, per-version API gotchas,
and the golden rules (docs stay updated, payroll untouched, additive & opt-in,
same feature in all versions).

## Quick pointers for Claude
- Roadmap & status: **[PLAN.md](PLAN.md)**
- Task board: **[TODO.md](TODO.md)**
- Missing-punch feature detail + test results: **[MISSING_PUNCH_PLAN.md](MISSING_PUNCH_PLAN.md)**
- User-facing feature list: **[README.md](README.md)**

## Working style expected here
- Update the md files above after every change (this is a hard requirement from
  the user).
- Build a feature on one version, install + runtime-test it, then port to the
  other version folders.
- New behaviour is opt-in (setting, default OFF). Never modify payroll.
- Runtime-test with `odoo shell`; don't rely on syntax checks alone.
