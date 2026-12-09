"""Command-line interface (Typer). Exit codes: 0 ok · 1 a step failed · 2 device not ready (or usage)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from tiiny_covers import __version__, pipeline, state
from tiiny_covers.config import BookConfig
from tiiny_covers.gateway_client import GatewayClient, RouterClient
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext, TiinyClient

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Book covers on Tiiny Pocket: a deterministic pipeline.")
console = Console(highlight=False, soft_wrap=True)  # no 80-col rewrap when piped
BookArg = Annotated[Path, typer.Argument(exists=True, file_okay=False, help="book directory, e.g. data/cenere_e_sole")]
SCAFFOLD = """# tiiny-covers book file: every key has a default in src/tiiny_covers/config.py; only overrides live here.
[book]
title = "{title}"
author = "{author}"
language = "{language}"
pdf = "{pdf}"

[research]
# ISBNs of comparable novels on the same shelf; covers are fetched for the contact sheets.
isbns = []

[ideas]
personas = ["art_director", "bookseller", "illustrator"]
samples = 2
min_proposals = 5
"""


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _root(version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True, help="Print the version.")) -> None:
    """tiiny-covers"""


def _context(config: BookConfig, dry_run: bool, offline: bool) -> RunContext:
    client = None if offline else RouterClient(TiinyClient(), GatewayClient())
    return RunContext(client, config.call_timeout, dry_run, log=console.log)


def _book(path: Path) -> tuple[BookPaths, BookConfig]:
    paths = BookPaths(path.resolve())
    try:
        return paths, BookConfig.load(paths.config)
    except (ValueError, OSError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc


@app.command()
def init(path: Annotated[Path, typer.Argument(file_okay=False, help="directory to create, e.g. data/cenere_e_sole")],
         title: Annotated[str, typer.Option(prompt=True)], author: Annotated[str, typer.Option(prompt=True)],
         language: Annotated[str, typer.Option(help="BCP 47 tag of the book language")] = "it",
         pdf: Annotated[str, typer.Option(help="PDF file name inside the book directory")] = "book.pdf") -> None:
    """Create a book directory with a starter book.toml."""
    if (path / "book.toml").exists():
        console.print(f"[red]{path / 'book.toml'} already exists[/red]")
        raise typer.Exit(code=2)
    path.mkdir(parents=True, exist_ok=True)
    (path / "book.toml").write_text(SCAFFOLD.format(title=title.replace('"', "'"), author=author.replace('"', "'"), language=language, pdf=pdf), encoding="utf-8")
    BookPaths(path.resolve()).ensure_dirs()
    console.print(f"wrote {path / 'book.toml'}; put the PDF there as {pdf}")


@app.command()
def run(book: BookArg, dry_run: Annotated[bool, typer.Option("--dry-run", help="print the readiness table and the planned commands, touch nothing")] = False,
        offline: Annotated[bool, typer.Option("--offline", help="run only the steps that need no model (extract, compose, gallery)")] = False,
        report: Annotated[bool, typer.Option("--report", help="print the run log (state.json) as a table at the end")] = False,
        step: Annotated[list[str] | None, typer.Option("--step", help="run only these steps (repeatable)")] = None) -> None:
    """Run the pipeline on a book (idempotent, resumable)."""
    paths, config = _book(book)
    code, outcomes = pipeline.run(paths, config, _context(config, dry_run, offline), steps=tuple(step or ()) or pipeline.ORDER,
                                  dry_run=dry_run, offline=offline, out=console.print)
    if report:
        console.print(pipeline.report(paths), markup=False)
    console.print(f"{len(outcomes)} step(s): " + ", ".join(f"{o.step} {o.status}" for o in outcomes) or "nothing to do")
    raise typer.Exit(code=code)


@app.command()
def step(book: BookArg, name: Annotated[str, typer.Argument(help=", ".join(pipeline.ORDER))],
         dry_run: Annotated[bool, typer.Option("--dry-run")] = False) -> None:
    """Run one step."""
    if name not in pipeline.STEPS:
        raise typer.BadParameter(f"unknown step '{name}'; known: {', '.join(pipeline.ORDER)}")
    paths, config = _book(book)
    code, _ = pipeline.run(paths, config, _context(config, dry_run, False), steps=(name,), dry_run=dry_run, out=console.print)
    raise typer.Exit(code=code)


@app.command()
def redo(book: BookArg, names: Annotated[list[str], typer.Argument(help="cover names to re-render, e.g. L1_bicchiere_notte")]) -> None:
    """Re-render these covers, then compose and gallery."""
    paths, config = _book(book)
    code, _ = pipeline.redo(paths, config, _context(config, False, False), tuple(names), out=console.print)
    raise typer.Exit(code=code)


@app.command()
def audit(book: BookArg) -> None:
    """Verify the state hash chain against the files on disk; append the result to audit.log."""
    paths, _ = _book(book)
    try:
        problems = state.audit(paths, state.load(paths))
    except state.StateError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    state.write_audit(paths, problems)
    console.print("no drift: the chain is intact and every output matches its record" if not problems else "\n".join(f"[red]{p}[/red]" for p in problems))
    raise typer.Exit(code=0 if not problems else 1)


def main() -> int:
    app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
