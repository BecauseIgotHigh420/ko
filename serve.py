#!/usr/bin/env python3
"""
serve.py — Local job board for international organizations.

Usage:
    python serve.py                    # serves data/output/jobs.json on port 8080
    python serve.py --port 3000
    python serve.py --data path/to/jobs.json
"""

import argparse
import json
import os
import re
import socket
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEFAULT_DATA = Path("data/output/jobs.json")
DEFAULT_PORT = 8080


def load_jobs(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(
            f"Jobs file not found: {path}\n"
            "Run the scraper first:  python -m job_scraper run --format all"
        )
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_html(jobs: list[dict]) -> str:
    # Derive filter options
    orgs = sorted({j.get("organization", "") for j in jobs if j.get("organization")})
    groups = sorted({j.get("organization_group", "") for j in jobs if j.get("organization_group")})
    countries = sorted({j.get("country", "") for j in jobs if j.get("country")})
    contract_types = sorted({j.get("contract_type", "") for j in jobs if j.get("contract_type")})

    updated = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    jobs_json = json.dumps(jobs, ensure_ascii=False)

    org_opts = "\n".join(f'<option value="{o}">{o}</option>' for o in orgs)
    group_opts = "\n".join(f'<option value="{g}">{g}</option>' for g in groups)
    country_opts = "\n".join(f'<option value="{c}">{c}</option>' for c in countries)
    ct_opts = "\n".join(f'<option value="{t}">{t}</option>' for t in contract_types)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>International Organizations Jobs</title>
<style>
  :root {{
    --bg: #f5f7fa;
    --surface: #ffffff;
    --border: #e2e8f0;
    --primary: #2563eb;
    --primary-dark: #1d4ed8;
    --text: #1e293b;
    --muted: #64748b;
    --badge-bg: #eff6ff;
    --badge-text: #1d4ed8;
    --deadline-ok: #16a34a;
    --deadline-soon: #d97706;
    --deadline-past: #9ca3af;
    --shadow: 0 1px 3px rgba(0,0,0,.08), 0 1px 2px rgba(0,0,0,.06);
    --shadow-md: 0 4px 6px rgba(0,0,0,.07), 0 2px 4px rgba(0,0,0,.06);
    --radius: 10px;
    --pill-bg: #e0e7ff;
    --pill-text: #3730a3;
    --pill-active: #4f46e5;
    --pill-active-text: #fff;
  }}
  [data-theme="dark"] {{
    --bg: #0f172a;
    --surface: #1e293b;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --badge-bg: #1e3a5f;
    --badge-text: #93c5fd;
    --deadline-ok: #4ade80;
    --deadline-soon: #fbbf24;
    --deadline-past: #4b5563;
    --pill-bg: #312e81;
    --pill-text: #c7d2fe;
    --pill-active: #6366f1;
    --pill-active-text: #fff;
  }}
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    min-height: 100vh;
  }}

  /* ── Header ── */
  header {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
    position: sticky;
    top: 0;
    z-index: 100;
    box-shadow: var(--shadow);
  }}
  .header-inner {{
    max-width: 1280px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    gap: 16px;
    height: 60px;
  }}
  .logo {{ font-weight: 700; font-size: 1.1rem; white-space: nowrap; }}
  .logo span {{ color: var(--primary); }}
  .search-wrap {{ flex: 1; position: relative; }}
  .search-wrap svg {{
    position: absolute; left: 12px; top: 50%;
    transform: translateY(-50%); color: var(--muted);
    pointer-events: none;
  }}
  #search {{
    width: 100%; padding: 9px 12px 9px 38px;
    border: 1.5px solid var(--border); border-radius: 8px;
    background: var(--bg); color: var(--text); font-size: .95rem;
    transition: border-color .2s;
  }}
  #search:focus {{ outline: none; border-color: var(--primary); }}
  #theme-toggle {{
    background: none; border: 1.5px solid var(--border);
    border-radius: 8px; padding: 7px 10px; cursor: pointer;
    color: var(--text); font-size: .85rem; white-space: nowrap;
    transition: background .2s;
  }}
  #theme-toggle:hover {{ background: var(--border); }}

  /* ── Layout ── */
  .layout {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 20px 24px;
    display: grid;
    grid-template-columns: 260px 1fr;
    gap: 24px;
    align-items: start;
  }}

  /* ── Sidebar ── */
  .sidebar {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    box-shadow: var(--shadow);
    position: sticky;
    top: 76px;
  }}
  .sidebar h3 {{
    font-size: .75rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: .06em;
    color: var(--muted);
    margin-bottom: 10px;
    margin-top: 16px;
  }}
  .sidebar h3:first-child {{ margin-top: 0; }}
  select {{
    width: 100%; padding: 8px 10px;
    border: 1.5px solid var(--border); border-radius: 7px;
    background: var(--bg); color: var(--text); font-size: .9rem;
    cursor: pointer; appearance: none;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%2364748b' d='M6 8L1 3h10z'/%3E%3C/svg%3E");
    background-repeat: no-repeat;
    background-position: right 10px center;
    padding-right: 28px;
  }}
  select:focus {{ outline: none; border-color: var(--primary); }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{
    padding: 4px 10px; border-radius: 20px;
    background: var(--pill-bg); color: var(--pill-text);
    font-size: .78rem; font-weight: 500; cursor: pointer;
    border: 1.5px solid transparent; transition: all .15s;
    white-space: nowrap;
  }}
  .pill:hover {{ filter: brightness(.95); }}
  .pill.active {{
    background: var(--pill-active); color: var(--pill-active-text);
    border-color: var(--pill-active);
  }}
  .clear-btn {{
    margin-top: 14px; width: 100%; padding: 8px;
    border: 1.5px solid var(--border); border-radius: 7px;
    background: none; color: var(--muted); font-size: .85rem;
    cursor: pointer; transition: all .2s;
  }}
  .clear-btn:hover {{ background: var(--border); color: var(--text); }}

  /* ── Main ── */
  .main {{ min-width: 0; }}
  .toolbar {{
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: 8px; margin-bottom: 16px;
  }}
  #job-count {{ font-size: .9rem; color: var(--muted); }}
  #job-count strong {{ color: var(--text); }}
  .sort-wrap {{ display: flex; align-items: center; gap: 8px; }}
  .sort-wrap label {{ font-size: .85rem; color: var(--muted); }}
  #sort-select {{ width: auto; }}
  .updated {{ font-size: .78rem; color: var(--muted); }}

  /* ── Cards ── */
  #jobs-grid {{ display: flex; flex-direction: column; gap: 12px; }}
  .job-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px 20px;
    box-shadow: var(--shadow);
    transition: box-shadow .2s, transform .1s;
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 12px;
    align-items: start;
  }}
  .job-card:hover {{ box-shadow: var(--shadow-md); transform: translateY(-1px); }}
  .card-meta {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 6px; }}
  .org-badge {{
    background: var(--badge-bg); color: var(--badge-text);
    padding: 2px 8px; border-radius: 20px;
    font-size: .75rem; font-weight: 600;
  }}
  .group-tag {{ font-size: .75rem; color: var(--muted); }}
  .job-title {{
    font-size: 1rem; font-weight: 600; color: var(--text);
    margin-bottom: 8px; line-height: 1.35;
  }}
  .job-details {{
    display: flex; flex-wrap: wrap; gap: 12px;
    font-size: .82rem; color: var(--muted);
  }}
  .detail-item {{ display: flex; align-items: center; gap: 4px; }}
  .detail-item svg {{ flex-shrink: 0; }}
  .deadline {{
    font-size: .8rem; font-weight: 500; padding: 3px 8px;
    border-radius: 6px; white-space: nowrap;
  }}
  .deadline.ok {{ background: #dcfce7; color: var(--deadline-ok); }}
  .deadline.soon {{ background: #fef9c3; color: var(--deadline-soon); }}
  .deadline.past {{ background: #f1f5f9; color: var(--deadline-past); }}
  .deadline.none {{ display: none; }}
  .card-right {{ display: flex; flex-direction: column; align-items: flex-end; gap: 8px; }}
  .apply-btn {{
    display: inline-block; padding: 8px 16px;
    background: var(--primary); color: #fff;
    border-radius: 7px; font-size: .85rem; font-weight: 600;
    text-decoration: none; white-space: nowrap;
    transition: background .2s;
  }}
  .apply-btn:hover {{ background: var(--primary-dark); }}

  /* ── Empty / Pagination ── */
  .empty {{
    text-align: center; padding: 60px 24px;
    color: var(--muted); font-size: 1rem;
  }}
  .empty svg {{ margin-bottom: 12px; opacity: .4; }}
  .pagination {{
    display: flex; justify-content: center; align-items: center;
    gap: 8px; margin-top: 24px;
  }}
  .page-btn {{
    padding: 7px 14px; border-radius: 7px;
    border: 1.5px solid var(--border);
    background: var(--surface); color: var(--text);
    font-size: .88rem; cursor: pointer; transition: all .15s;
  }}
  .page-btn:hover:not(:disabled) {{ border-color: var(--primary); color: var(--primary); }}
  .page-btn.active {{ background: var(--primary); color: #fff; border-color: var(--primary); }}
  .page-btn:disabled {{ opacity: .4; cursor: not-allowed; }}
  #page-info {{ font-size: .85rem; color: var(--muted); }}

  @media (max-width: 768px) {{
    .layout {{ grid-template-columns: 1fr; }}
    .sidebar {{ position: static; }}
    .job-card {{ grid-template-columns: 1fr; }}
    .card-right {{ align-items: flex-start; flex-direction: row; flex-wrap: wrap; }}
  }}
</style>
</head>
<body>

<header>
  <div class="header-inner">
    <div class="logo">Intl<span>Jobs</span></div>
    <div class="search-wrap">
      <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
        <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
      </svg>
      <input id="search" type="search" placeholder="Search job titles…" autocomplete="off">
    </div>
    <button id="theme-toggle">🌙 Dark</button>
  </div>
</header>

<div class="layout">
  <aside class="sidebar">
    <h3>Group</h3>
    <div class="pills" id="group-pills"></div>

    <h3>Organization</h3>
    <select id="org-select">
      <option value="">All organizations</option>
      {org_opts}
    </select>

    <h3>Country</h3>
    <select id="country-select">
      <option value="">All countries</option>
      {country_opts}
    </select>

    <h3>Contract type</h3>
    <select id="ct-select">
      <option value="">All contract types</option>
      {ct_opts}
    </select>

    <button class="clear-btn" id="clear-btn">✕ Clear all filters</button>
  </aside>

  <main class="main">
    <div class="toolbar">
      <div>
        <div id="job-count"></div>
        <div class="updated">Last scraped: {updated}</div>
      </div>
      <div class="sort-wrap">
        <label for="sort-select">Sort:</label>
        <select id="sort-select">
          <option value="deadline">Deadline ↑</option>
          <option value="org">Organization A–Z</option>
          <option value="title">Title A–Z</option>
        </select>
      </div>
    </div>
    <div id="jobs-grid"></div>
    <div class="pagination" id="pagination"></div>
  </main>
</div>

<script>
const ALL_JOBS = {jobs_json};
const PAGE_SIZE = 50;

let state = {{
  search: "",
  group: "",
  org: "",
  country: "",
  ct: "",
  sort: "deadline",
  page: 1,
  theme: "light",
}};

// ── Helpers ────────────────────────────────────────────────────────────────
function today() {{
  return new Date().toISOString().slice(0, 10);
}}
function deadlineClass(dl) {{
  if (!dl) return "none";
  const t = today();
  const daysLeft = (new Date(dl) - new Date(t)) / 86400000;
  if (daysLeft < 0) return "past";
  if (daysLeft <= 14) return "soon";
  return "ok";
}}
function fmtDate(d) {{
  if (!d) return "";
  const [y, m, day] = d.split("-");
  const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  return `${{months[+m-1]}} ${{+day}}, ${{y}}`;
}}
function esc(s) {{
  return String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}
function icon(name) {{
  const icons = {{
    location: `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z"/><circle cx="12" cy="9" r="2.5"/></svg>`,
    grade:    `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    type:     `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/></svg>`,
    calendar: `<svg width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`,
  }};
  return icons[name] || "";
}}

// ── Filter & sort ──────────────────────────────────────────────────────────
function matchJobs() {{
  const q = state.search.toLowerCase().trim();
  return ALL_JOBS.filter(j => {{
    if (q && !((j.job_title||"").toLowerCase().includes(q) || (j.raw_description_short||"").toLowerCase().includes(q))) return false;
    if (state.group && j.organization_group !== state.group) return false;
    if (state.org && j.organization !== state.org) return false;
    if (state.country && j.country !== state.country) return false;
    if (state.ct && j.contract_type !== state.ct) return false;
    return true;
  }});
}}

function sortJobs(jobs) {{
  return [...jobs].sort((a, b) => {{
    if (state.sort === "deadline") {{
      const da = a.deadline_date || "9999-99-99";
      const db = b.deadline_date || "9999-99-99";
      return da < db ? -1 : da > db ? 1 : 0;
    }}
    if (state.sort === "org") return (a.organization||"").localeCompare(b.organization||"");
    if (state.sort === "title") return (a.job_title||"").localeCompare(b.job_title||"");
    return 0;
  }});
}}

// ── Render ────────────────────────────────────────────────────────────────
function renderCard(j) {{
  const dlCls = deadlineClass(j.deadline_date);
  const dlText = j.deadline_date ? `Deadline ${{fmtDate(j.deadline_date)}}` : "";
  const loc = [j.location, j.country].filter(Boolean);
  const uniqueLoc = loc[0] || "";  // avoid duplication
  return `
    <div class="job-card">
      <div class="card-body">
        <div class="card-meta">
          <span class="org-badge">${{esc(j.organization)}}</span>
          <span class="group-tag">${{esc(j.organization_group)}}</span>
        </div>
        <div class="job-title">${{esc(j.job_title)}}</div>
        <div class="job-details">
          ${{uniqueLoc ? `<span class="detail-item">${{icon("location")}}${{esc(uniqueLoc)}}</span>` : ""}}
          ${{j.grade_or_level ? `<span class="detail-item">${{icon("grade")}}${{esc(j.grade_or_level)}}</span>` : ""}}
          ${{j.contract_type ? `<span class="detail-item">${{icon("type")}}${{esc(j.contract_type)}}</span>` : ""}}
          ${{j.publication_date ? `<span class="detail-item">${{icon("calendar")}}Posted ${{fmtDate(j.publication_date)}}</span>` : ""}}
        </div>
      </div>
      <div class="card-right">
        ${{dlText ? `<span class="deadline ${{dlCls}}">${{esc(dlText)}}</span>` : ""}}
        <a class="apply-btn" href="${{esc(j.job_url)}}" target="_blank" rel="noopener">Apply →</a>
      </div>
    </div>`;
}}

function renderPagination(total, page, pageSize) {{
  const pages = Math.ceil(total / pageSize);
  if (pages <= 1) return "";
  const from = Math.max(1, page - 2);
  const to = Math.min(pages, page + 2);
  let html = `<button class="page-btn" onclick="goPage(${{page-1}})" ${{page===1?"disabled":""}}>‹ Prev</button>`;
  if (from > 1) html += `<button class="page-btn" onclick="goPage(1)">1</button>${{from > 2 ? "<span>…</span>" : ""}}`;
  for (let p = from; p <= to; p++) {{
    html += `<button class="page-btn ${{p===page?"active":""}}" onclick="goPage(${{p}})">${{p}}</button>`;
  }}
  if (to < pages) html += `${{to < pages-1 ? "<span>…</span>" : ""}}<button class="page-btn" onclick="goPage(${{pages}})">${{pages}}</button>`;
  html += `<button class="page-btn" onclick="goPage(${{page+1}})" ${{page===pages?"disabled":""}}>Next ›</button>`;
  html += `<span id="page-info">Page ${{page}} of ${{pages}}</span>`;
  return html;
}}

window.goPage = function(p) {{
  state.page = p;
  render();
  window.scrollTo({{top: 0, behavior: "smooth"}});
}};

function render() {{
  const matched = matchJobs();
  const sorted = sortJobs(matched);
  const total = sorted.length;
  const start = (state.page - 1) * PAGE_SIZE;
  const page = sorted.slice(start, start + PAGE_SIZE);

  document.getElementById("job-count").innerHTML =
    `<strong>${{total.toLocaleString()}}</strong> job${{total !== 1 ? "s" : ""}} · ${{new Set(matched.map(j=>j.organization)).size}} organizations`;

  const grid = document.getElementById("jobs-grid");
  if (page.length === 0) {{
    grid.innerHTML = `<div class="empty">
      <svg width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
        <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
      </svg>
      <p>No jobs match your filters.</p>
    </div>`;
  }} else {{
    grid.innerHTML = page.map(renderCard).join("");
  }}

  document.getElementById("pagination").innerHTML = renderPagination(total, state.page, PAGE_SIZE);
}}

// ── Group pills ───────────────────────────────────────────────────────────
const GROUPS = [...new Set(ALL_JOBS.map(j => j.organization_group).filter(Boolean))].sort();
function renderPills() {{
  const container = document.getElementById("group-pills");
  const all = `<span class="pill${{!state.group?" active":""}}" onclick="setGroup('')">All</span>`;
  const pills = GROUPS.map(g =>
    `<span class="pill${{state.group===g?" active":""}}" onclick="setGroup('${{g.replace(/'/g,"\\'")}}')">${{esc(g)}}</span>`
  ).join("");
  container.innerHTML = all + pills;
}}
window.setGroup = function(g) {{
  state.group = g; state.page = 1;
  renderPills(); render();
}};

// ── Event wiring ──────────────────────────────────────────────────────────
document.getElementById("search").addEventListener("input", e => {{
  state.search = e.target.value; state.page = 1; render();
}});
document.getElementById("org-select").addEventListener("change", e => {{
  state.org = e.target.value; state.page = 1; render();
}});
document.getElementById("country-select").addEventListener("change", e => {{
  state.country = e.target.value; state.page = 1; render();
}});
document.getElementById("ct-select").addEventListener("change", e => {{
  state.ct = e.target.value; state.page = 1; render();
}});
document.getElementById("sort-select").addEventListener("change", e => {{
  state.sort = e.target.value; state.page = 1; render();
}});
document.getElementById("clear-btn").addEventListener("click", () => {{
  state = {{...state, search:"", group:"", org:"", country:"", ct:"", page:1}};
  document.getElementById("search").value = "";
  document.getElementById("org-select").value = "";
  document.getElementById("country-select").value = "";
  document.getElementById("ct-select").value = "";
  renderPills(); render();
}});
document.getElementById("theme-toggle").addEventListener("click", () => {{
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  document.getElementById("theme-toggle").textContent = state.theme === "dark" ? "☀️ Light" : "🌙 Dark";
}});

// ── Init ──────────────────────────────────────────────────────────────────
renderPills();
render();
</script>
</body>
</html>"""


class JobHandler(BaseHTTPRequestHandler):
    html: str = ""

    def do_GET(self):
        if urlparse(self.path).path in ("/", "/index.html"):
            data = self.html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        pass  # silence access log


def main():
    parser = argparse.ArgumentParser(description="International Organizations Job Board")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()

    print(f"Loading jobs from {args.data}…")
    jobs = load_jobs(args.data)
    print(f"  {len(jobs)} jobs loaded from {len(set(j.get('organization','') for j in jobs))} organizations.")

    JobHandler.html = build_html(jobs)

    host = "0.0.0.0"
    server = HTTPServer((host, args.port), JobHandler)

    # Find a local IP to show the user
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = "localhost"

    print(f"\n  Job board running at  http://localhost:{args.port}")
    print(f"  Network access at     http://{local_ip}:{args.port}")
    print("\n  Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
