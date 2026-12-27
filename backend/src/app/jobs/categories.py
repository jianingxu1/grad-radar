"""Deterministic regex-based role category classification for job titles."""

import re
from enum import StrEnum


class JobCategory(StrEnum):
    SOFTWARE_ENGINEERING = "software_engineering"
    DATA_ENGINEERING = "data_engineering"
    ML_AI = "ml_ai"
    DATA_SCIENCE = "data_science"
    DATA_ANALYTICS = "data_analytics"
    OTHER = "other"


CANONICAL_CATEGORIES: tuple[JobCategory, ...] = (
    JobCategory.SOFTWARE_ENGINEERING,
    JobCategory.DATA_ENGINEERING,
    JobCategory.ML_AI,
    JobCategory.DATA_SCIENCE,
    JobCategory.DATA_ANALYTICS,
    JobCategory.OTHER,
)

DEFAULT_NOTIFICATION_CATEGORIES: tuple[JobCategory, ...] = (JobCategory.SOFTWARE_ENGINEERING,)

_CATEGORY_PATTERNS: tuple[tuple[JobCategory, re.Pattern[str]], ...] = (
    (
        JobCategory.SOFTWARE_ENGINEERING,
        re.compile(
            r"\b(?:"
            r"software\s+(?:dev(?:elopment|eloper)?\s+)?eng(?:ineer(?:ing)?)?"
            r"|software\s+developer"
            r"|software\s+integration\s+engineer"
            r"|flight\s+software"
            r"|sw\s+developer"
            r"|sde|swe"
            r"|back[\s-]?end|front[\s-]?end|full[\s-]?stack"
            r"|(?:mobile|ios|android|cloud)\s+(?:engineer|developer)"
            r"|web\s+developer"
            r"|(?:platform|systems?|infrastructure|security|production|product|compiler|solutions?)\s+engineer"
            r"|site\s+reliability|sre|devops"
            r"|embedded|firmware"
            r"|forward[\s-]?deployed"
            r"|developer\s+technology|devtech"
            r"|application\s+developer"
            r"|(?:junior|jr\.?|entry[\s-]?level|associate)\s+(?:(?:python|java|c\+\+|go|rust|typescript|javascript)\s+)?developer"
            r"|programmer"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        JobCategory.DATA_ENGINEERING,
        re.compile(
            r"\b(?:"
            r"data\s+engineer(?:ing)?"
            r"|analytics\s+engineer(?:ing)?"
            r"|data\s+platform"
            r"|data\s+infra(?:structure)?"
            r"|data\s+(?:warehouse|pipeline)\s+engineer"
            r"|etl\s+engineer"
            r"|bi\s+engineer"
            r"|business\s+intelligence\s+engineer"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        JobCategory.ML_AI,
        re.compile(
            r"\b(?:"
            r"machine\s+learning"
            r"|ml\s+engineer|ml\b"
            r"|ai\s+(?:engineer|developer|research|platform)"
            r"|applied\s+ai|agentic\s+ai|generative\s+ai"
            r"|ai/ml|ml/ai"
            r"|deep\s+learning|computer\s+vision|nlp|llm|large\s+language\s+model"
            r"|ml\s*ops"
            r"|(?:applied|research)\s+scientist"
            r"|(?:applied\s+)?research\s+engineer"
            r"|(?:algorithm|autonomy)\s+engineer"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        JobCategory.DATA_SCIENCE,
        re.compile(
            r"\b(?:"
            r"data\s+scientist"
            r"|data\s+science\s+(?:new\s+grad|graduate|early\s+career|entry[\s-]?level|associate|intern|fellow|program)"
            r"|decision\s+scien(?:tist|ce)"
            r"|quantitative\s+research(?:er)?"
            r"|statistician"
            r")\b",
            re.IGNORECASE,
        ),
    ),
    (
        JobCategory.DATA_ANALYTICS,
        re.compile(
            r"\b(?:"
            r"data\s+analy(?:st|tics)"
            r"|business\s+intelligence\s+analy(?:st|tics)"
            r"|product\s+analy(?:st|tics)"
            r"|business\s+analyst"
            r"|bi\s+analyst"
            r"|analytics\s+(?:associate|developer)"
            r")\b",
            re.IGNORECASE,
        ),
    ),
)


def classify_job_categories(title: str) -> list[str]:
    """Return canonical category slugs matched by a job title, or ``['other']``."""
    matched = [category.value for category, pattern in _CATEGORY_PATTERNS if pattern.search(title)]
    return matched or [JobCategory.OTHER.value]


def normalize_categories(categories: list[JobCategory] | list[str]) -> list[str]:
    """Deduplicate and order category values using ``CANONICAL_CATEGORIES``."""
    selected = {str(category) for category in categories}
    return [category.value for category in CANONICAL_CATEGORIES if category.value in selected]
