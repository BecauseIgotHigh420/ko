"""CLI entry point for the job scraper."""

import logging
import sys
from pathlib import Path
from typing import List, Optional

import click
import yaml
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .registry import get_scraper
from .output import deduplicate, save_csv, save_json, save_html
from .config import ScraperConfig
from .models import JobPosting

console = Console()
logger = logging.getLogger(__name__)


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
def cli(verbose: bool):
    """International Organizations Job Scraper."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


@cli.command()
@click.option("--sources", default="data/sources.yaml", show_default=True, help="Path to sources YAML")
@click.option("--output", default="data/output/jobs.csv", show_default=True, help="Output CSV path")
@click.option(
    "--format", "fmt",
    default="all",
    type=click.Choice(["csv", "json", "html", "both", "all"]),
    show_default=True,
    help="Output format(s): 'both'=csv+json, 'all'=csv+json+html",
)
@click.option("--organization", "-o", multiple=True, help="Filter by organization name (repeatable)")
@click.option("--group", "-g", multiple=True, help="Filter by organization group (repeatable)")
@click.option("--limit", type=int, default=None, help="Max jobs per source")
@click.option("--headless/--no-headless", default=True, show_default=True, help="Browser headless mode")
@click.option("--respect-robots/--no-respect-robots", default=True, show_default=True)
@click.option("--no-cache", is_flag=True, help="Disable HTTP cache")
@click.option("--delay", default=2.0, show_default=True, help="Delay between requests (seconds)")
@click.option("--cache-dir", default=".cache/scraper", show_default=True, help="Cache directory")
def run(
    sources: str,
    output: str,
    fmt: str,
    organization: tuple,
    group: tuple,
    limit: Optional[int],
    headless: bool,
    respect_robots: bool,
    no_cache: bool,
    delay: float,
    cache_dir: str,
):
    """Run the job scraper and collect postings from all configured sources."""
    # Load sources
    sources_path = Path(sources)
    if not sources_path.exists():
        console.print(f"[red]Sources file not found: {sources_path}[/red]")
        sys.exit(1)

    with open(sources_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    all_sources = config_data.get("sources", [])
    if not all_sources:
        console.print("[red]No sources found in YAML file.[/red]")
        sys.exit(1)

    # Filter sources
    if organization:
        org_set = {o.lower() for o in organization}
        all_sources = [s for s in all_sources if s.get("organization", "").lower() in org_set]
    if group:
        grp_set = {g.lower() for g in group}
        all_sources = [s for s in all_sources if s.get("group", "").lower() in grp_set]

    if not all_sources:
        console.print("[yellow]No sources match the specified filters.[/yellow]")
        sys.exit(0)

    # Build scraper config
    scraper_config = ScraperConfig(
        request_delay=delay,
        headless=headless,
        respect_robots=respect_robots,
        cache_enabled=not no_cache,
        cache_dir=Path(cache_dir),
        max_jobs_per_source=limit,
    )

    console.print(
        f"\n[bold blue]International Organizations Job Scraper[/bold blue]\n"
        f"Sources: [cyan]{len(all_sources)}[/cyan] | "
        f"Cache: [cyan]{'disabled' if no_cache else 'enabled'}[/cyan] | "
        f"Delay: [cyan]{delay}s[/cyan]\n"
    )

    all_jobs: List[JobPosting] = []
    results_table_data = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Scraping sources...", total=len(all_sources))

        for source in all_sources:
            org_name = source.get("organization", "Unknown")
            scraper_type = source.get("scraper_type", "generic_html")

            progress.update(task, description=f"[cyan]{org_name}[/cyan] ({scraper_type})")

            scraper_class = get_scraper(scraper_type)
            scraper = scraper_class(scraper_config)

            jobs: List[JobPosting] = []
            status = "ok"
            errors: List[str] = []

            try:
                jobs = scraper.scrape(source)
                errors = scraper.errors
                if errors:
                    status = "partial"
            except Exception as e:
                logger.exception("Scraper failed for %s: %s", org_name, e)
                errors = [str(e)]
                status = "error"

            all_jobs.extend(jobs)
            results_table_data.append({
                "org": org_name,
                "type": scraper_type,
                "found": len(jobs),
                "status": status,
                "errors": errors,
            })

            progress.advance(task)

    # Deduplicate
    before_dedup = len(all_jobs)
    all_jobs = deduplicate(all_jobs)
    after_dedup = len(all_jobs)

    console.print(
        f"\n[green]Scraping complete![/green] "
        f"Collected [bold]{before_dedup}[/bold] jobs, "
        f"[bold]{after_dedup}[/bold] after deduplication "
        f"([yellow]{before_dedup - after_dedup}[/yellow] duplicates removed)\n"
    )

    # Print results table
    table = Table(title="Scraping Results", show_lines=True)
    table.add_column("Organization", style="cyan", no_wrap=True)
    table.add_column("Type", style="dim")
    table.add_column("Jobs Found", justify="right", style="green")
    table.add_column("Status", justify="center")
    table.add_column("Errors", style="red", max_width=60)

    for row in results_table_data:
        status_display = {
            "ok": "[green]OK[/green]",
            "partial": "[yellow]PARTIAL[/yellow]",
            "error": "[red]ERROR[/red]",
        }.get(row["status"], row["status"])

        error_str = "; ".join(row["errors"][:2]) if row["errors"] else ""
        table.add_row(
            row["org"],
            row["type"],
            str(row["found"]),
            status_display,
            error_str,
        )

    console.print(table)

    # Save output
    output_path = Path(output)
    stem = output_path.stem
    parent = output_path.parent

    saved_files = []

    if fmt in ("csv", "both", "all"):
        csv_path = parent / f"{stem}.csv"
        save_csv(all_jobs, csv_path)
        saved_files.append(str(csv_path))
        console.print(f"[green]Saved CSV:[/green] {csv_path} ({len(all_jobs)} rows)")

    if fmt in ("json", "both", "all"):
        json_path = parent / f"{stem}.json"
        save_json(all_jobs, json_path)
        saved_files.append(str(json_path))
        console.print(f"[green]Saved JSON:[/green] {json_path}")

    if fmt in ("html", "all"):
        html_path = parent / f"{stem}.html"
        save_html(all_jobs, html_path)
        saved_files.append(str(html_path))
        console.print(f"[green]Saved HTML:[/green] {html_path}")

    console.print(f"\n[bold]Done![/bold] Saved {len(saved_files)} file(s).")


@cli.command()
@click.option("--sources", default="data/sources.yaml", show_default=True, help="Path to sources YAML")
def list_sources(sources: str):
    """List all configured sources."""
    sources_path = Path(sources)
    if not sources_path.exists():
        console.print(f"[red]Sources file not found: {sources_path}[/red]")
        sys.exit(1)

    with open(sources_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    all_sources = config_data.get("sources", [])

    table = Table(title=f"Configured Sources ({len(all_sources)} total)")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Organization", style="cyan")
    table.add_column("Group")
    table.add_column("Scraper Type", style="green")
    table.add_column("URL", style="dim", max_width=60)

    for i, src in enumerate(all_sources, 1):
        table.add_row(
            str(i),
            src.get("organization", ""),
            src.get("group", ""),
            src.get("scraper_type", ""),
            src.get("source_url", ""),
        )

    console.print(table)


@cli.command()
@click.option("--cache-dir", default=".cache/scraper", show_default=True, help="Cache directory")
def clear_cache(cache_dir: str):
    """Clear the HTTP response cache."""
    from .utils import DiskCache
    cache = DiskCache(Path(cache_dir))
    count = cache.clear()
    console.print(f"[green]Cleared {count} cached responses from {cache_dir}[/green]")


if __name__ == "__main__":
    cli()
