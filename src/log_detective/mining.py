"""Drain-style log template mining (implemented from scratch, no dependencies)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

WILDCARD = "<*>"

# Order matters: specific patterns first.
_MASKS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"), "<TS>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<TIME>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "<EMAIL>"),
    (re.compile(r"https?://\S+"), "<URL>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b[0-9a-fA-F]{16,}\b"), "<HEX>"),
    (re.compile(r"(?<![\w<])/(?:[\w.-]+/)+[\w.-]*"), "<PATH>"),
    (re.compile(r"(?<![\w<])[-+]?\d+(?:\.\d+)?(?:ms|s|kb|mb|gb|%)?\b", re.IGNORECASE), "<NUM>"),
]

LEVEL_RX = re.compile(r"\b(FATAL|CRITICAL|ERROR|ERR|WARNING|WARN|INFO|DEBUG|TRACE)\b", re.IGNORECASE)
LEVEL_NORMAL = {"ERR": "ERROR", "WARNING": "WARN", "CRITICAL": "FATAL"}
SEVERITY_WEIGHT = {"FATAL": 10.0, "ERROR": 5.0, "WARN": 2.0, "INFO": 0.5, "DEBUG": 0.2, "TRACE": 0.1, None: 1.0}


def mask(line: str) -> str:
    for rx, token in _MASKS:
        line = rx.sub(token, line)
    return line


def detect_level(line: str) -> str | None:
    m = LEVEL_RX.search(line)
    if not m:
        return None
    lvl = m.group(1).upper()
    return LEVEL_NORMAL.get(lvl, lvl)


@dataclass
class Cluster:
    id: int
    template: list[str]
    count: int = 0
    first_line: int = 0
    last_line: int = 0
    levels: dict[str, int] = field(default_factory=dict)
    samples: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.template)

    @property
    def level(self) -> str | None:
        if not self.levels:
            return None
        return max(self.levels, key=lambda lv: (SEVERITY_WEIGHT.get(lv, 1.0), self.levels[lv]))

    @property
    def score(self) -> float:
        """Rank: severity weight x log-ish frequency boost."""
        import math
        return SEVERITY_WEIGHT.get(self.level, 1.0) * (1 + math.log2(self.count))


class TemplateMiner:
    """Simplified Drain: groups by token count + leading token, then by similarity."""

    def __init__(self, similarity: float = 0.5, max_samples: int = 3) -> None:
        self.similarity = similarity
        self.max_samples = max_samples
        self.clusters: list[Cluster] = []
        self._groups: dict[tuple[int, str], list[Cluster]] = {}

    @staticmethod
    def _sim(template: list[str], tokens: list[str]) -> float:
        same = sum(1 for a, b in zip(template, tokens) if a == b or a == WILDCARD)
        return same / max(len(tokens), 1)

    def add(self, line: str, lineno: int = 0) -> Cluster:
        tokens = mask(line.strip()).split()
        lead = next((t for t in tokens if not t.startswith("<")), "") if tokens else ""
        key = (len(tokens), lead)
        group = self._groups.setdefault(key, [])
        best, best_sim = None, -1.0
        for c in group:
            s = self._sim(c.template, tokens)
            if s > best_sim:
                best, best_sim = c, s
        if best is None or best_sim < self.similarity:
            best = Cluster(len(self.clusters) + 1, tokens, first_line=lineno)
            group.append(best)
            self.clusters.append(best)
        else:
            best.template = [a if a == b else WILDCARD for a, b in zip(best.template, tokens)]
        best.count += 1
        best.last_line = lineno
        lvl = detect_level(line)
        if lvl:
            best.levels[lvl] = best.levels.get(lvl, 0) + 1
        if len(best.samples) < self.max_samples and line.strip() not in best.samples:
            best.samples.append(line.strip())
        return best

    def ranked(self) -> list[Cluster]:
        return sorted(self.clusters, key=lambda c: (-c.score, -c.count, c.id))


def mine(lines, similarity: float = 0.5) -> TemplateMiner:
    miner = TemplateMiner(similarity)
    for i, line in enumerate(lines, 1):
        if line.strip():
            miner.add(line, i)
    return miner
