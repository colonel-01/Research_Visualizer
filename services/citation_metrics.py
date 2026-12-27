"""Author-level citation metrics (the ones Google Scholar shows) and their validation."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List


def _ranked(counts: Iterable[Any]) -> List[int]:
    return sorted((max(0, int(c or 0)) for c in counts), reverse=True)


def h_index(counts: Iterable[Any]) -> int:
    """Largest h such that h papers have at least h citations each."""
    h = 0
    for rank, count in enumerate(_ranked(counts), start=1):
        if count < rank:
            break
        h = rank
    return h


def i10_index(counts: Iterable[Any]) -> int:
    """Number of papers with at least 10 citations."""
    return sum(1 for count in _ranked(counts) if count >= 10)


def compute_metrics(counts: Iterable[Any]) -> Dict[str, int]:
    ranked = _ranked(counts)
    return {
        "citations": sum(ranked),
        "h_index": h_index(ranked),
        "i10_index": i10_index(ranked),
        "papers": len(ranked),
    }


def validate_metrics(
    reported: Dict[str, int], counts: Iterable[Any], *, complete: bool
) -> List[Dict[str, Any]]:
    """Recalculate each metric from the paper list and compare with the reported value.

    `complete=False` means only part of the paper list was available, so a
    difference proves nothing and is reported as "partial" instead of "mismatch".
    """
    calculated = compute_metrics(counts)
    checks = []
    for key in ("citations", "h_index", "i10_index"):
        value = reported.get(key)
        if value is None:
            status = "unavailable"
        elif value == calculated[key]:
            status = "match"
        else:
            status = "mismatch" if complete else "partial"
        checks.append(
            {"metric": key, "reported": value, "calculated": calculated[key], "status": status}
        )
    return checks
