"""Standalone civic-information annotation result contract.

Only combines explicitly supplied subject-matter annotations for civic
information. No text analysis, prompt construction, provider, source collection,
identity assessment, persistence, case selection, or operational routing.
Do not connect this helper to surveillance or enforcement workflows.
"""
from dataclasses import dataclass

_STATES = frozenset(("YES", "NO", "UNDETERMINED"))

@dataclass(frozen=True)
class CivicTopics:
    electoral_information: str
    bawaslu_information: str

    def __post_init__(self):
        for state in (self.electoral_information, self.bawaslu_information):
            if not isinstance(state, str) or state not in _STATES:
                raise ValueError("Explicit YES, NO or UNDETERMINED required")

    @property
    def subject(self):
        pair = (self.electoral_information, self.bawaslu_information)
        return {
            ("YES", "YES"): "BOTH",
            ("YES", "NO"): "ELECTORAL",
            ("NO", "YES"): "BAWASLU",
            ("NO", "NO"): "NEITHER",
        }.get(pair, "UNDETERMINED")


def compare_annotations(first: CivicTopics, second: CivicTopics):
    """Conservative comparison of two supplied annotations, never a case decision."""
    if not isinstance(first, CivicTopics) or not isinstance(second, CivicTopics):
        raise ValueError("Two typed civic topic annotations required")
    names = ("electoral_information", "bawaslu_information")
    disagreements = tuple(n for n in names if getattr(first, n) != getattr(second, n))
    agreed = CivicTopics(**{
        n: getattr(first, n) if getattr(first, n) == getattr(second, n)
        else "UNDETERMINED" for n in names
    })
    return {
        "subject": agreed.subject,
        "electoral_information": agreed.electoral_information,
        "bawaslu_information": agreed.bawaslu_information,
        "disagreements": disagreements,
    }
