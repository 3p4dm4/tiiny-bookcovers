"""Command-line interface (Typer). Exit codes: 0 ok, 1 violation/error, 2 not ready (device, config, inputs)."""

from __future__ import annotations

import typer

from tiiny_covers import __version__

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Book covers on Tiiny Pocket.")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _root(
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True, help="Print the version."),
) -> None:
    """tiiny-covers"""


def main() -> int:
    app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
