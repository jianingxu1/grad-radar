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
            r"|software(?:\s+applications?)?\s+developer"
            r"|software\s+(?:applications?|integration|controls?)\s+engineer"
            r"|software\s+(?:test(?:ing)?|qa|quality(?:\s+assurance)?|verification)\s+engineer"
            r"|software\s+(?:quality\s*&\s*testing|simulation\s*&\s*test)\s+engineer"
            r"|software\s+tester|sdet"
            r"|software/developer\s+engineer"
            r"|engineer(?:\s+(?:i|ii|iii|1|2|new\s+grad(?:uate)?))?\s*[-–—,]?\s*(?:security\s+)?software"
            r"|flight\s+software"
            r"|sw\s+developer"
            r"|sde|swe"
            r"|founding\s+engineer"
            r"|quant(?:itative)?\s+(?:software\s+)?developer"
            r"|back[\s-]?end|front[\s-]?end|full[\s-]?stack"
            r"|(?:mobile|ios|android|cloud)\s+(?:engineer|developer)"
            r"|cloud\s+(?:network|operations)\s+engineer"
            r"|cloud\s+platform\s+engineering"
            r"|cloud\s+networking\s*&\s*infrastructure\s+developer"
            r"|network\s+development\s+engineer"
            r"|security\s+operations\s+engineer"
            r"|web\s+developer"
            r"|(?:platform|systems?|systems?\s+integration|infrastructure|security|production|product|compiler|solutions?)\s+engineer"
            r"|site\s+reliability|sre|devops"
            r"|embedded|firmware"
            r"|forward[\s-]?deployed"
            r"|developer\s+technology|devtech"
            r"|(?:applications?|platform|control\s+systems)\s+developer"
            r"|(?:python|java|c\s+or\s+c\+\+|c\+\+|golang|go|rust|ruby|dotnet|react|angular|node\.?js|typescript|javascript)\s+developer"
            r"|(?:junior|jr\.?|entry[\s-]?level|associate)\s+developer"
            r"|programmer"
            r")\b|\.net\s+developer\b",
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
            r"|artificial\s+intelligence\s+engineer"
            r"|ml\s+engineer|ml\b"
            r"|ai\s+(?:engineer|developer|research(?:er)?|platform)"
            r"|ai\s+(?:frameworks|operations|solutions)\s+(?:engineer|developer)"
            r"|applied\s+(?:ai|research)|agentic\s+ai|generative\s+ai"
            r"|ai/ml|ml/ai"
            r"|deep\s+learning|computer\s+vision|nlp|llm|large\s+language\s+model"
            r"|ml\s*ops"
            r"|(?:applied|research)\s+scientist"
            r"|(?:applied\s+)?research\s+engineer"
            r"|quantitative\s+(?:\w+\s+)?research(?:er)?"
            r"|(?:algorithm|autonomy)\s+engineer"
            r")\b|&\s*ai\b",
            re.IGNORECASE,
        ),
    ),
    (
        JobCategory.DATA_SCIENCE,
        re.compile(
            r"\b(?:"
            r"data\s+scientist"
            r"|data\s+sciences"
            r"|data\s+science\s+(?:new\s+grad|graduate|early\s+career|entry[\s-]?level|associate|intern|fellow|program)"
            r"|decision\s+scien(?:tist|ce)"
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
