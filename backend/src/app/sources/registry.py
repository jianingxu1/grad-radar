"""Configured GitHub job tracker sources and bootstrap helpers."""

from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db_models import Source


class SourceName(StrEnum):
    SIMPLIFY = "simplify"
    SIMPLIFY_AI = "simplify_ai"
    SPEEDYAPPLY = "speedyapply"
    SPEEDYAPPLY_AI = "speedyapply_ai"


@dataclass(frozen=True)
class SourceDefinition:
    name: SourceName
    repository: str
    branch: str
    file_path: str
    parser: SourceName
    priority: int
    url: str


SOURCES = (
    SourceDefinition(
        name=SourceName.SIMPLIFY,
        repository="SimplifyJobs/New-Grad-Positions",
        branch="dev",
        file_path="README.md",
        parser=SourceName.SIMPLIFY,
        priority=1,
        url="https://github.com/SimplifyJobs/New-Grad-Positions#-software-engineering-new-grad-roles",
    ),
    SourceDefinition(
        name=SourceName.SIMPLIFY_AI,
        repository="SimplifyJobs/New-Grad-Positions",
        branch="dev",
        file_path="README.md",
        parser=SourceName.SIMPLIFY_AI,
        priority=2,
        url="https://github.com/SimplifyJobs/New-Grad-Positions#-data-science-ai--machine-learning-new-grad-roles",
    ),
    SourceDefinition(
        name=SourceName.SPEEDYAPPLY,
        repository="speedyapply/2027-SWE-College-Jobs",
        branch="main",
        file_path="NEW_GRAD_USA.md",
        parser=SourceName.SPEEDYAPPLY,
        priority=3,
        url="https://github.com/speedyapply/2027-SWE-College-Jobs/blob/main/NEW_GRAD_USA.md",
    ),
    SourceDefinition(
        name=SourceName.SPEEDYAPPLY_AI,
        repository="speedyapply/2027-AI-College-Jobs",
        branch="main",
        file_path="NEW_GRAD_USA.md",
        parser=SourceName.SPEEDYAPPLY_AI,
        priority=4,
        url="https://github.com/speedyapply/2027-AI-College-Jobs/blob/main/NEW_GRAD_USA.md",
    ),
)


def bootstrap_sources(session: Session) -> int:
    configured_names = {definition.name for definition in SOURCES}
    existing = {
        source.name: source
        for source in session.scalars(select(Source).where(Source.name.in_(configured_names)))
    }
    for definition in SOURCES:
        if definition.name in existing:
            existing[definition.name].url = definition.url
        else:
            session.add(
                Source(name=definition.name, url=definition.url, priority=definition.priority)
            )
    return len(configured_names - existing.keys())
