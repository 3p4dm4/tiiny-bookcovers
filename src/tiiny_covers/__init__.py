"""tiiny_covers — deterministic book-cover pipeline on Tiiny Pocket.

Pipeline (docs/concept.md §3): extract, research, ideas, prompts, render, compose, gallery.
Every model call goes through `tiiny_client`; the flow is decided by `pipeline`, never by a model.
"""

__version__ = "0.1.0"
