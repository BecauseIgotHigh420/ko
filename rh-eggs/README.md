# Robinhood.com public easter-egg hunt

Recon of public content only (no auth/user routes, robots-Disallowed paths not crawled).

## Method
1. CT-log subdomain enumeration via crt.sh → `candidates.txt` (147 unique)
2. Infra-noise filter (first-label match) → `targets.txt` (142 kept)
3. Polite sequential probe (browser UA, 6s timeout, follow redirects, ~200ms spacing) → `results.json`, per-host `bodies/`
4. Root well-known files → `root_*`

## Key finding
`crumbs.robinhood.com` returns a 69-byte plain-text Hansel & Gretel breadcrumb quote — the egg.
See `REPORT.md` for the full write-up, leads, and robots.txt joke paths.

## Files
- `candidates.txt` / `targets.txt` — enumeration + filtered targets
- `filter.py` / `probe.py` / `analyze.py` / `report.py` — pipeline scripts
- `results.json` — probe results
- `bodies/` — captured response bodies
- `root_*` — robots.txt, security.txt, sitemap.xml, etc.
- `REPORT.md` — final report

`crtsh.json` (raw ~1MB CT dump) is regenerable and git-ignored.
