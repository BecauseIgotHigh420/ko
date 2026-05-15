# International Organizations Job Scraper

A modular, production-quality Python scraper that collects job postings from
international organizations (UN, EU agencies, IFIs, and more) and outputs
consolidated CSV, JSON, and a filterable standalone HTML website.

## Features

- **35+ organizations** covered: UN system, EU institutions & agencies, IFIs, NATO, etc.
- **Multiple scraper backends**: UN Careers API, Workday ATS, EU/EPSO portal, SAP SuccessFactors, generic HTML
- **Intelligent HTML heuristics**: JSON-LD structured data, CSS selectors, keyword link extraction
- **Deduplication** via content-based MD5 hashing
- **Disk cache** to avoid re-fetching pages (configurable TTL)
- **Retry logic** with exponential back-off via `tenacity`
- **Beautiful HTML report** with dark/light mode, live filtering, pagination
- **Rich CLI** with progress bars and results summary table

## Installation

```bash
# Clone and install in editable mode (includes dev dependencies)
pip install -e ".[dev]"

# Or install runtime dependencies only
pip install -r requirements.txt
```

## Quick Start

```bash
# Scrape all sources, output CSV + JSON + HTML
job-scraper run

# Scrape only UN organizations
job-scraper run --group UN

# Scrape specific organizations
job-scraper run --organization UNICEF --organization WHO

# Custom output location
job-scraper run --output /tmp/jobs.csv --format all

# Disable cache (always fetch fresh)
job-scraper run --no-cache

# Dry-run with limit of 5 jobs per source
job-scraper run --limit 5
```

## CLI Reference

### `job-scraper run`

| Option | Default | Description |
|--------|---------|-------------|
| `--sources` | `data/sources.yaml` | Path to sources YAML |
| `--output` | `data/output/jobs.csv` | Output CSV path |
| `--format` | `all` | `csv`, `json`, `html`, `both` (csv+json), `all` (csv+json+html) |
| `--organization`, `-o` | — | Filter by organization (repeatable) |
| `--group`, `-g` | — | Filter by group (repeatable) |
| `--limit` | — | Max jobs per source |
| `--no-cache` | — | Disable HTTP response cache |
| `--delay` | `2.0` | Seconds between requests |
| `--respect-robots` | `true` | Respect robots.txt |

### `job-scraper list-sources`

List all configured sources in a table.

### `job-scraper clear-cache`

Remove all cached HTTP responses.

## Architecture

```
job-scraper/
├── data/
│   ├── sources.yaml          # Source configurations (35+ orgs)
│   └── output/               # Generated output files
│       ├── jobs.csv
│       ├── jobs.json
│       └── jobs.html
├── src/job_scraper/
│   ├── __init__.py           # Package version
│   ├── __main__.py           # CLI (Click + Rich)
│   ├── config.py             # ScraperConfig dataclass
│   ├── models.py             # JobPosting Pydantic model
│   ├── output.py             # CSV / JSON / HTML generators
│   ├── registry.py           # Scraper type → class mapping
│   ├── utils.py              # Date/country/URL utilities + DiskCache
│   └── scrapers/
│       ├── base.py           # Abstract BaseScraper
│       ├── un_careers.py     # UN Careers REST API
│       ├── eu_careers.py     # EPSO/EU Careers portal
│       ├── workday.py        # Workday ATS (many orgs)
│       ├── successfactors.py # SAP SuccessFactors
│       └── generic_html.py   # Heuristic HTML scraper
└── tests/
    ├── fixtures/
    │   └── sample_jobs_page.html
    ├── test_models.py
    ├── test_utils.py
    ├── test_output.py
    └── test_scrapers.py
```

### Data Flow

```
sources.yaml
     │
     ▼
registry.get_scraper(type)
     │
     ▼
Scraper.scrape(source)
  ├─ _get() / _post()  ←── DiskCache ←── HTTP Session
  ├─ _parse_html()
  └─ _make_job()
     │
     ▼
List[JobPosting]
     │
     ▼
deduplicate()
     │
     ▼
save_csv() / save_json() / save_html()
```

## Supported Organizations

| Organization | Group | Scraper |
|---|---|---|
| United Nations | UN | `un_careers` (REST API) |
| UNDP | UN | `generic_html` |
| UNICEF | UN | `workday` |
| UNHCR | UN | `generic_html` |
| WFP | UN | `successfactors` |
| FAO | UN Specialized Agency | `generic_html` |
| ILO | UN Specialized Agency | `workday` |
| WHO | UN Specialized Agency | `workday` |
| UNESCO | UN Specialized Agency | `workday` |
| IAEA | UN Related | `generic_html` |
| IOM | UN Related | `workday` |
| World Bank Group | IFI | `generic_html` |
| IMF | IFI | `generic_html` |
| African Development Bank | IFI | `generic_html` |
| Inter-American Development Bank | IFI | `workday` |
| OECD | International Organization | `generic_html` |
| NATO | International Organization | `generic_html` |
| ESA | International Organization | `generic_html` |
| EPO | International Organization | `workday` |
| WTO | International Organization | `generic_html` |
| ICC | International Court | `generic_html` |
| ICRC | International Organization | `workday` |
| EU Careers (EPSO) | European Union | `eu_careers` |
| EEA | EU Agency | `generic_html` |
| EMA | EU Agency | `generic_html` |
| EASA | EU Agency | `generic_html` |
| EFSA | EU Agency | `generic_html` |
| ECDC | EU Agency | `generic_html` |
| EUDA | EU Agency | `generic_html` |
| EBA | EU Agency | `generic_html` |
| ESMA | EU Agency | `generic_html` |
| EIOPA | EU Agency | `generic_html` |
| Frontex | EU Agency | `generic_html` |
| Europol | EU Agency | `generic_html` |
| Eurojust | EU Agency | `generic_html` |
| ECHA | EU Agency | `generic_html` |
| ENISA | EU Agency | `generic_html` |

## Adding a New Source

1. Add an entry to `data/sources.yaml`:
   ```yaml
   - organization: "My New Org"
     group: "International Organization"
     source_url: "https://neworg.example.com/careers"
     scraper_type: "generic_html"  # or workday, un_careers, etc.
   ```

2. If you need a custom scraper, create `src/job_scraper/scrapers/my_scraper.py`
   inheriting from `BaseScraper` and register it in `registry.py`.

## Running Tests

```bash
pytest tests/ -v
pytest tests/ -v --cov=job_scraper --cov-report=term-missing
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass: `pytest tests/ -v`
5. Run linter: `ruff check src/`
6. Submit a pull request
