"""Generate the static ABL website using file-based data sources."""

import collections
import datetime as dt
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

PUBLISH_DIR = Path("publish")
TEMPLATE_DIR = Path("templates")
CONFIG_FILE = Path("config.json")


@dataclass(frozen=True)
class Config:
    competitions: Path
    minutes: Path


@dataclass(frozen=True)
class Entry:
    brewer: str
    beer: str | None
    points: float


@dataclass(frozen=True)
class Competition:
    date: dt.date
    style: str
    category: str | None
    bjcp_year: int
    entries: list[Entry]


@dataclass(frozen=True)
class LeaderboardEntry:
    brewer: str
    points: float
    place: int


@dataclass(frozen=True)
class Minutes:
    file_path: Path

    @property
    def date(self) -> dt.date:
        year, _, month = self.file_path.stem.partition("-")
        return dt.date(int(year), int(month), 1)


def load_competitions(path: Path) -> list[Competition]:
    competitions = []
    for data in json.loads(path.read_bytes()):
        entries = sorted(data["entries"], key=lambda e: e["points"], reverse=True)
        competitions.append(
            Competition(
                date=dt.date.fromisoformat(data["date"]),
                style=data["style"],
                category=data["category"],
                bjcp_year=data["bjcp_year"],
                entries=[Entry(**entry) for entry in entries],
            )
        )
    return competitions


def create_leaderboards(
    competitions: list[Competition],
) -> dict[int, list[LeaderboardEntry]]:
    totals_by_year = collections.defaultdict(lambda: collections.defaultdict(float))
    for competition in competitions:
        totals = totals_by_year[competition.date.year]
        for entry in competition.entries:
            totals[entry.brewer] += entry.points

    leaderboards = {}
    for year, totals in sorted(totals_by_year.items(), reverse=True):
        entries = []
        previous_points = None
        place = 0
        for i, (brewer, points) in enumerate(
            sorted(totals.items(), key=lambda item: item[1], reverse=True)
        ):
            if previous_points is None or points < previous_points:
                place = i + 1
                previous_points = points
            entries.append(LeaderboardEntry(brewer, points, place))
        leaderboards[year] = entries
    return leaderboards


def render(env: Environment, filename: str, **kwargs):
    """Render an HTML template and save it in the publish directory."""
    template = env.get_template(filename)
    html = template.render(**kwargs)
    (PUBLISH_DIR / filename).write_text(html)


def ignore_non_pdf_files(_: str, names: list[str]) -> list[str]:
    return [name for name in names if not name.endswith(".pdf")]


def main():
    config_data = json.loads(CONFIG_FILE.read_text())
    conf = Config(**{key: Path(value) for key, value in config_data.items()})

    # Clear out existing content from the publish directory.
    shutil.rmtree(PUBLISH_DIR)
    PUBLISH_DIR.mkdir()

    # Copy static resources to the publish one.
    shutil.copytree(TEMPLATE_DIR / "static", PUBLISH_DIR / "static")

    # Copy meeting minutes to the publish directory.
    shutil.copytree(conf.minutes, PUBLISH_DIR / "minutes", ignore=ignore_non_pdf_files)

    # Render HTML files with data.
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
    comps = load_competitions(conf.competitions)
    today = dt.date.today()
    history = sorted(
        (comp for comp in comps if comp.date < today),
        key=lambda comp: comp.date,
        reverse=True,
    )
    upcoming = sorted(
        (comp for comp in comps if comp.date >= today), key=lambda comp: comp.date
    )
    lboards = create_leaderboards(comps)
    mins = sorted(
        (Minutes(path) for path in conf.minutes.glob("*.pdf")),
        key=lambda minute: minute.date,
        reverse=True,
    )
    render(env, "index.html")
    render(env, "minutes.html", minutes=mins)
    render(env, "leaderboard.html", leaderboards=lboards)
    render(env, "results.html", competitions=history)
    render(env, "upcoming.html", competitions=upcoming)


if __name__ == "__main__":
    main()
