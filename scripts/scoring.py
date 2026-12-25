"""How a score looks. Each score_*.py returns one Result, and score.py puts them in one table."""

from dataclasses import dataclass, field


@dataclass
class Row:
    name: str
    count: int
    total: int
    target: int  # in percent. 0 means: this must never happen

    @property
    def good(self) -> bool:
        return self.count == 0 if self.target == 0 else self.count * 100 >= self.target * self.total

    def line(self) -> str:
        share = f"{self.count / self.total:.0%}" if self.total else "-"
        target = "0" if self.target == 0 else f"{self.target}%"
        return f"{self.name:44} {self.count:>4} of {self.total:<4} {share:>5}   {target:>6}   {'ok' if self.good else 'TOO LOW' if self.target else 'MUST BE 0'}"


@dataclass
class Result:
    title: str
    rows: list[Row] = field(default_factory=list)
    details: list[str] = field(default_factory=list)  # one line per paper or question
    problems: list[str] = field(default_factory=list)  # only what went wrong

    def add(self, good: bool, text: str) -> None:
        self.details.append(f"{'ok   ' if good else 'WRONG'} {text}")
        if not good:
            self.problems.append(text)


def table(results: list[Result]) -> str:
    head = f"{'':44} {'score':>12} {'':>5}   {'target':>6}"
    lines = [head]
    for result in results:
        lines += ["", result.title, *(f"  {row.line()[:42]}{row.line()[42:]}" for row in result.rows)]
    return "\n".join(lines)


def show(result: Result) -> None:
    """For running one score by itself: every detail, then the numbers."""
    print("\n".join(result.details))
    print(f"\n{table([result])}")
