"""Output functions for saving job data to CSV, JSON, and HTML."""

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import List

from .models import JobPosting


def deduplicate(jobs: List[JobPosting]) -> List[JobPosting]:
    """Remove duplicate job postings using dedup_key."""
    seen = {}
    for job in jobs:
        key = job.dedup_key
        if key not in seen:
            seen[key] = job
    return list(seen.values())


def to_dict(job: JobPosting) -> dict:
    """Convert a JobPosting to a JSON-serializable dict."""
    d = job.model_dump()
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


def save_csv(jobs: List[JobPosting], path: Path) -> None:
    """Save jobs to a CSV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [to_dict(j) for j in jobs]
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def save_json(jobs: List[JobPosting], path: Path) -> None:
    """Save jobs to a JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([to_dict(j) for j in jobs], f, ensure_ascii=False, indent=2)


def save_html(jobs: List[JobPosting], path: Path) -> None:
    """Generate a filterable HTML website for job postings."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    jobs_data = json.dumps([to_dict(j) for j in jobs], ensure_ascii=False)
    organizations = sorted(set(j.organization for j in jobs))
    groups = sorted(set(j.organization_group for j in jobs))
    countries = sorted(set(j.country for j in jobs if j.country))
    contract_types = sorted(set(j.contract_type for j in jobs if j.contract_type))

    html = generate_html(jobs_data, organizations, groups, countries, contract_types)
    path.write_text(html, encoding="utf-8")


def generate_html(
    jobs_data: str,
    organizations: List[str],
    groups: List[str],
    countries: List[str],
    contract_types: List[str] = None,
) -> str:
    """Generate a beautiful standalone filterable HTML page."""
    if contract_types is None:
        contract_types = []

    def opts(values):
        return "\n".join(f'<option value="{v}">{v}</option>' for v in values)

    org_options = opts(organizations)
    group_options = opts(groups)
    country_options = opts(countries)
    contract_options = opts(contract_types)

    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>International Organizations Jobs</title>
<style>
  :root {{
    --bg: #f0f4f8;
    --bg-card: #ffffff;
    --bg-header: #1a3a5c;
    --bg-filter: #ffffff;
    --text: #2d3748;
    --text-muted: #718096;
    --text-header: #ffffff;
    --border: #e2e8f0;
    --accent: #2b6cb0;
    --accent-hover: #2c5282;
    --badge-bg: #ebf8ff;
    --badge-text: #2b6cb0;
    --btn-bg: #2b6cb0;
    --btn-text: #ffffff;
    --btn-hover: #2c5282;
    --shadow: 0 2px 8px rgba(0,0,0,0.08);
    --shadow-hover: 0 4px 16px rgba(0,0,0,0.14);
    --radius: 10px;
    --radius-sm: 6px;
    --tag-bg: #edf2f7;
    --tag-text: #4a5568;
    --no-results-bg: #fff5f5;
    --no-results-text: #c53030;
    --input-bg: #f7fafc;
    --input-border: #cbd5e0;
    --input-focus: #3182ce;
    --pagination-active: #2b6cb0;
    --pagination-hover: #ebf8ff;
  }}
  [data-theme="dark"] {{
    --bg: #1a202c;
    --bg-card: #2d3748;
    --bg-header: #0d1f35;
    --bg-filter: #2d3748;
    --text: #e2e8f0;
    --text-muted: #a0aec0;
    --text-header: #e2e8f0;
    --border: #4a5568;
    --accent: #63b3ed;
    --accent-hover: #90cdf4;
    --badge-bg: #2a4365;
    --badge-text: #90cdf4;
    --btn-bg: #3182ce;
    --btn-text: #ffffff;
    --btn-hover: #2b6cb0;
    --shadow: 0 2px 8px rgba(0,0,0,0.3);
    --shadow-hover: 0 4px 16px rgba(0,0,0,0.4);
    --tag-bg: #4a5568;
    --tag-text: #e2e8f0;
    --no-results-bg: #3d1a1a;
    --no-results-text: #fc8181;
    --input-bg: #1a202c;
    --input-border: #4a5568;
    --input-focus: #63b3ed;
    --pagination-active: #3182ce;
    --pagination-hover: #2d3748;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
    transition: background 0.3s, color 0.3s;
  }}
  header {{
    background: var(--bg-header);
    color: var(--text-header);
    padding: 24px 0 0;
    box-shadow: 0 2px 12px rgba(0,0,0,0.15);
  }}
  .header-inner {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 0 24px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }}
  .header-title h1 {{
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: -0.5px;
  }}
  .header-title p {{
    font-size: 0.9rem;
    opacity: 0.8;
    margin-top: 4px;
  }}
  .header-meta {{
    text-align: right;
    font-size: 0.82rem;
    opacity: 0.75;
  }}
  .theme-toggle {{
    background: rgba(255,255,255,0.15);
    border: 1px solid rgba(255,255,255,0.3);
    color: white;
    padding: 8px 16px;
    border-radius: var(--radius-sm);
    cursor: pointer;
    font-size: 0.85rem;
    transition: background 0.2s;
  }}
  .theme-toggle:hover {{ background: rgba(255,255,255,0.25); }}
  .filter-bar {{
    background: var(--bg-filter);
    border-bottom: 1px solid var(--border);
    padding: 16px 0;
    position: sticky;
    top: 0;
    z-index: 100;
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
  }}
  .filter-inner {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 0 24px;
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
  }}
  .search-box {{
    flex: 1;
    min-width: 200px;
    position: relative;
  }}
  .search-box input {{
    width: 100%;
    padding: 10px 40px 10px 14px;
    border: 1.5px solid var(--input-border);
    border-radius: var(--radius-sm);
    font-size: 0.95rem;
    background: var(--input-bg);
    color: var(--text);
    transition: border-color 0.2s, box-shadow 0.2s;
    outline: none;
  }}
  .search-box input:focus {{
    border-color: var(--input-focus);
    box-shadow: 0 0 0 3px rgba(49,130,206,0.15);
  }}
  .search-icon {{
    position: absolute;
    right: 12px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--text-muted);
    pointer-events: none;
    font-size: 1rem;
  }}
  .filter-select {{
    padding: 10px 14px;
    border: 1.5px solid var(--input-border);
    border-radius: var(--radius-sm);
    font-size: 0.9rem;
    background: var(--input-bg);
    color: var(--text);
    cursor: pointer;
    outline: none;
    transition: border-color 0.2s;
    min-width: 140px;
  }}
  .filter-select:focus {{ border-color: var(--input-focus); }}
  .filter-clear {{
    padding: 10px 18px;
    background: transparent;
    border: 1.5px solid var(--input-border);
    border-radius: var(--radius-sm);
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.88rem;
    transition: all 0.2s;
    white-space: nowrap;
  }}
  .filter-clear:hover {{
    background: var(--accent);
    color: white;
    border-color: var(--accent);
  }}
  main {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 24px;
  }}
  .stats-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 20px;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .job-count {{
    font-size: 0.92rem;
    color: var(--text-muted);
    font-weight: 500;
  }}
  .job-count strong {{
    color: var(--accent);
    font-size: 1.1rem;
  }}
  .sort-controls {{
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 0.88rem;
    color: var(--text-muted);
  }}
  .sort-controls select {{
    padding: 6px 10px;
    border: 1px solid var(--input-border);
    border-radius: var(--radius-sm);
    background: var(--input-bg);
    color: var(--text);
    font-size: 0.88rem;
    cursor: pointer;
  }}
  .jobs-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
    gap: 20px;
  }}
  .job-card {{
    background: var(--bg-card);
    border-radius: var(--radius);
    padding: 22px;
    box-shadow: var(--shadow);
    border: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 12px;
    transition: box-shadow 0.2s, transform 0.2s;
    animation: fadeIn 0.3s ease;
  }}
  .job-card:hover {{
    box-shadow: var(--shadow-hover);
    transform: translateY(-2px);
  }}
  @keyframes fadeIn {{
    from {{ opacity: 0; transform: translateY(8px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}
  .card-header {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
  }}
  .org-badge {{
    display: inline-flex;
    align-items: center;
    background: var(--badge-bg);
    color: var(--badge-text);
    font-size: 0.75rem;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 20px;
    white-space: nowrap;
    max-width: 160px;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .status-badge {{
    font-size: 0.7rem;
    padding: 3px 8px;
    border-radius: 20px;
    font-weight: 600;
    white-space: nowrap;
  }}
  .status-active {{
    background: #c6f6d5;
    color: #276749;
  }}
  .status-partial {{
    background: #fefcbf;
    color: #744210;
  }}
  [data-theme="dark"] .status-active {{ background: #22543d; color: #9ae6b4; }}
  [data-theme="dark"] .status-partial {{ background: #44337a; color: #faf089; }}
  .job-title {{
    font-size: 1.02rem;
    font-weight: 600;
    color: var(--text);
    line-height: 1.4;
  }}
  .job-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .meta-tag {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: var(--tag-bg);
    color: var(--tag-text);
    font-size: 0.8rem;
    padding: 4px 10px;
    border-radius: var(--radius-sm);
  }}
  .meta-tag svg {{
    flex-shrink: 0;
  }}
  .card-footer {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: auto;
    padding-top: 12px;
    border-top: 1px solid var(--border);
    gap: 8px;
  }}
  .deadline-info {{
    font-size: 0.8rem;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    gap: 4px;
  }}
  .deadline-urgent {{
    color: #e53e3e;
    font-weight: 600;
  }}
  [data-theme="dark"] .deadline-urgent {{ color: #fc8181; }}
  .apply-btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--btn-bg);
    color: var(--btn-text);
    text-decoration: none;
    padding: 8px 18px;
    border-radius: var(--radius-sm);
    font-size: 0.85rem;
    font-weight: 600;
    transition: background 0.2s, transform 0.1s;
    white-space: nowrap;
  }}
  .apply-btn:hover {{
    background: var(--btn-hover);
    transform: translateY(-1px);
  }}
  .no-results {{
    grid-column: 1 / -1;
    text-align: center;
    padding: 60px 24px;
    background: var(--no-results-bg);
    border-radius: var(--radius);
    border: 1px solid var(--border);
  }}
  .no-results h3 {{
    font-size: 1.3rem;
    color: var(--no-results-text);
    margin-bottom: 8px;
  }}
  .no-results p {{
    color: var(--text-muted);
    font-size: 0.95rem;
  }}
  .no-results .reset-link {{
    display: inline-block;
    margin-top: 16px;
    color: var(--accent);
    cursor: pointer;
    text-decoration: underline;
    font-size: 0.9rem;
  }}
  .pagination {{
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 6px;
    margin-top: 32px;
    flex-wrap: wrap;
  }}
  .page-btn {{
    min-width: 38px;
    height: 38px;
    display: flex;
    align-items: center;
    justify-content: center;
    border: 1.5px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--bg-card);
    color: var(--text);
    cursor: pointer;
    font-size: 0.88rem;
    transition: all 0.15s;
    user-select: none;
    padding: 0 10px;
  }}
  .page-btn:hover {{
    background: var(--pagination-hover);
    border-color: var(--accent);
    color: var(--accent);
  }}
  .page-btn.active {{
    background: var(--pagination-active);
    color: white;
    border-color: var(--pagination-active);
    font-weight: 700;
  }}
  .page-btn:disabled, .page-btn[disabled] {{
    opacity: 0.4;
    cursor: not-allowed;
    pointer-events: none;
  }}
  .page-info {{
    color: var(--text-muted);
    font-size: 0.85rem;
    padding: 0 8px;
  }}
  footer {{
    text-align: center;
    padding: 32px 24px;
    color: var(--text-muted);
    font-size: 0.82rem;
    border-top: 1px solid var(--border);
    margin-top: 40px;
  }}
  @media (max-width: 768px) {{
    .header-inner {{ flex-direction: column; align-items: flex-start; }}
    .filter-inner {{ flex-direction: column; }}
    .search-box {{ width: 100%; }}
    .filter-select {{ width: 100%; }}
    .jobs-grid {{ grid-template-columns: 1fr; }}
    .stats-bar {{ flex-direction: column; align-items: flex-start; }}
  }}
</style>
</head>
<body>
<header>
  <div class="header-inner">
    <div class="header-title">
      <h1>&#127758; International Organizations Jobs</h1>
      <p>Job postings from UN agencies, EU institutions, IFIs &amp; more</p>
    </div>
    <div style="display:flex; gap:12px; align-items:center;">
      <div class="header-meta">
        Last updated: {now_str}
      </div>
      <button class="theme-toggle" onclick="toggleTheme()">&#9680; Theme</button>
    </div>
  </div>
</header>

<div class="filter-bar">
  <div class="filter-inner">
    <div class="search-box">
      <input type="text" id="searchInput" placeholder="Search job titles, organizations, locations..." oninput="onFilterChange()">
      <span class="search-icon">&#128269;</span>
    </div>
    <select class="filter-select" id="groupFilter" onchange="onFilterChange()">
      <option value="">All Groups</option>
      {group_options}
    </select>
    <select class="filter-select" id="orgFilter" onchange="onFilterChange()">
      <option value="">All Organizations</option>
      {org_options}
    </select>
    <select class="filter-select" id="countryFilter" onchange="onFilterChange()">
      <option value="">All Countries</option>
      {country_options}
    </select>
    <select class="filter-select" id="contractFilter" onchange="onFilterChange()">
      <option value="">All Contract Types</option>
      {contract_options}
    </select>
    <button class="filter-clear" onclick="clearFilters()">&#10005; Clear</button>
  </div>
</div>

<main>
  <div class="stats-bar">
    <div class="job-count">
      Showing <strong id="shownCount">0</strong> of <strong id="totalCount">0</strong> jobs
    </div>
    <div class="sort-controls">
      Sort by:
      <select id="sortSelect" onchange="onFilterChange()">
        <option value="deadline">Deadline</option>
        <option value="pub_date">Posted Date</option>
        <option value="org">Organization</option>
        <option value="title">Title</option>
      </select>
    </div>
  </div>

  <div class="jobs-grid" id="jobsGrid"></div>
  <div class="pagination" id="pagination"></div>
</main>

<footer>
  Generated by International Organizations Job Scraper &bull;
  Data collected from public sources &bull; {now_str}
</footer>

<script>
const ALL_JOBS = {jobs_data};
const PAGE_SIZE = 50;
let currentPage = 1;
let filteredJobs = [];

function esc(s) {{
  if (!s) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}}

function toggleTheme() {{
  const html = document.documentElement;
  html.dataset.theme = html.dataset.theme === 'dark' ? '' : 'dark';
  localStorage.setItem('theme', html.dataset.theme);
}}

(function initTheme() {{
  const saved = localStorage.getItem('theme');
  if (saved) document.documentElement.dataset.theme = saved;
  else if (window.matchMedia('(prefers-color-scheme: dark)').matches) {{
    document.documentElement.dataset.theme = 'dark';
  }}
}})();

function isUrgent(deadlineStr) {{
  if (!deadlineStr) return false;
  const d = new Date(deadlineStr);
  const now = new Date();
  const diff = (d - now) / (1000 * 86400);
  return diff >= 0 && diff <= 14;
}}

function formatDate(s) {{
  if (!s) return null;
  const d = new Date(s);
  if (isNaN(d)) return s;
  return d.toLocaleDateString('en-GB', {{ day: 'numeric', month: 'short', year: 'numeric' }});
}}

function renderCard(job) {{
  const deadline = job.deadline_date ? formatDate(job.deadline_date) : null;
  const urgent = job.deadline_date && isUrgent(job.deadline_date);
  const pub = job.publication_date ? formatDate(job.publication_date) : null;
  const statusClass = job.status === 'active' ? 'status-active' : 'status-partial';
  const statusLabel = job.status === 'active' ? 'Active' : 'Partial';

  let metaTags = '';
  if (job.location) {{
    metaTags += `<span class="meta-tag">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z"/></svg>
      ${{esc(job.location)}}
    </span>`;
  }}
  if (job.contract_type) {{
    metaTags += `<span class="meta-tag">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>
      ${{esc(job.contract_type)}}
    </span>`;
  }}
  if (job.grade_or_level) {{
    metaTags += `<span class="meta-tag">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="6"/><path d="M15.477 12.89L17 22l-5-3-5 3 1.523-9.11"/></svg>
      ${{esc(job.grade_or_level)}}
    </span>`;
  }}
  if (job.department) {{
    metaTags += `<span class="meta-tag">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>
      ${{esc(job.department)}}
    </span>`;
  }}
  if (pub) {{
    metaTags += `<span class="meta-tag">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
      Posted: ${{pub}}
    </span>`;
  }}

  const deadlineHtml = deadline
    ? `<span class="deadline-info ${{urgent ? 'deadline-urgent' : ''}}">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
        ${{urgent ? '&#9888; ' : ''}}Deadline: ${{deadline}}
      </span>`
    : `<span class="deadline-info">No deadline listed</span>`;

  return `<div class="job-card">
    <div class="card-header">
      <span class="org-badge" title="${{esc(job.organization)}}">${{esc(job.organization)}}</span>
      <span class="status-badge ${{statusClass}}">${{statusLabel}}</span>
    </div>
    <div class="job-title">${{esc(job.job_title)}}</div>
    <div class="job-meta">${{metaTags || '<span class="meta-tag" style="color:var(--text-muted)">No details available</span>'}}</div>
    <div class="card-footer">
      ${{deadlineHtml}}
      <a href="${{esc(job.job_url)}}" target="_blank" rel="noopener noreferrer" class="apply-btn">
        Apply
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>
      </a>
    </div>
  </div>`;
}}

function applyFilters() {{
  const search = document.getElementById('searchInput').value.toLowerCase().trim();
  const group = document.getElementById('groupFilter').value;
  const org = document.getElementById('orgFilter').value;
  const country = document.getElementById('countryFilter').value;
  const contract = document.getElementById('contractFilter').value;
  const sort = document.getElementById('sortSelect').value;

  filteredJobs = ALL_JOBS.filter(j => {{
    if (group && j.organization_group !== group) return false;
    if (org && j.organization !== org) return false;
    if (country && j.country !== country) return false;
    if (contract && j.contract_type !== contract) return false;
    if (search) {{
      const haystack = [
        j.job_title, j.organization, j.location, j.country,
        j.department, j.contract_type, j.raw_description_short
      ].filter(Boolean).join(' ').toLowerCase();
      if (!haystack.includes(search)) return false;
    }}
    return true;
  }});

  // Sort
  filteredJobs.sort((a, b) => {{
    if (sort === 'deadline') {{
      const da = a.deadline_date ? new Date(a.deadline_date) : new Date('9999');
      const db = b.deadline_date ? new Date(b.deadline_date) : new Date('9999');
      return da - db;
    }} else if (sort === 'pub_date') {{
      const da = a.publication_date ? new Date(a.publication_date) : new Date(0);
      const db = b.publication_date ? new Date(b.publication_date) : new Date(0);
      return db - da;
    }} else if (sort === 'org') {{
      return a.organization.localeCompare(b.organization);
    }} else {{
      return a.job_title.localeCompare(b.job_title);
    }}
  }});
}}

function renderPage() {{
  const grid = document.getElementById('jobsGrid');
  const total = filteredJobs.length;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (currentPage > totalPages) currentPage = totalPages;

  document.getElementById('totalCount').textContent = total;

  const start = (currentPage - 1) * PAGE_SIZE;
  const end = Math.min(start + PAGE_SIZE, total);
  const pageJobs = filteredJobs.slice(start, end);

  document.getElementById('shownCount').textContent =
    total === 0 ? 0 : `${{start + 1}}-${{end}}`;

  if (pageJobs.length === 0) {{
    grid.innerHTML = `<div class="no-results">
      <h3>&#128269; No jobs found</h3>
      <p>Try adjusting your search or filters.</p>
      <span class="reset-link" onclick="clearFilters()">Clear all filters</span>
    </div>`;
  }} else {{
    grid.innerHTML = pageJobs.map(renderCard).join('');
  }}

  renderPagination(totalPages);
}}

function renderPagination(totalPages) {{
  const p = document.getElementById('pagination');
  if (totalPages <= 1) {{ p.innerHTML = ''; return; }}

  let html = '';

  // Prev button
  html += `<button class="page-btn" ${{currentPage === 1 ? 'disabled' : ''}} onclick="goPage(${{currentPage - 1}})">&#8592; Prev</button>`;

  // Page numbers with ellipsis
  const pages = [];
  const window_size = 2;
  for (let i = 1; i <= totalPages; i++) {{
    if (i === 1 || i === totalPages || (i >= currentPage - window_size && i <= currentPage + window_size)) {{
      pages.push(i);
    }}
  }}

  let prev = null;
  for (const pg of pages) {{
    if (prev !== null && pg - prev > 1) {{
      html += `<span class="page-info">...</span>`;
    }}
    html += `<button class="page-btn ${{pg === currentPage ? 'active' : ''}}" onclick="goPage(${{pg}})">${{pg}}</button>`;
    prev = pg;
  }}

  // Next button
  html += `<button class="page-btn" ${{currentPage === totalPages ? 'disabled' : ''}} onclick="goPage(${{currentPage + 1}})">Next &#8594;</button>`;

  p.innerHTML = html;
}}

function goPage(n) {{
  currentPage = n;
  renderPage();
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

function onFilterChange() {{
  currentPage = 1;
  applyFilters();
  renderPage();
}}

function clearFilters() {{
  document.getElementById('searchInput').value = '';
  document.getElementById('groupFilter').value = '';
  document.getElementById('orgFilter').value = '';
  document.getElementById('countryFilter').value = '';
  document.getElementById('contractFilter').value = '';
  onFilterChange();
}}

// Initialize
applyFilters();
renderPage();
</script>
</body>
</html>"""
