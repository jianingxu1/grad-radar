import pytest

from app.jobs.categories import JobCategory, classify_job_categories, normalize_categories


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Software Engineer, New Grad", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Software Dev Engineer II - AMZ10646202", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Junior Backend Developer", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Embedded Software Engineer New Grad", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Compiler Engineer New Grad", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Product Engineer New Grad", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Site Reliability Engineer - Cloud", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Quant Developer - Early Career", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Quantitative Developer", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Engineer I - Software Infrastructure", [JobCategory.SOFTWARE_ENGINEERING]),
        ("New Graduate Engineer - Software - Starfall", [JobCategory.SOFTWARE_ENGINEERING]),
        ("2026 Associate Engineer Software Dulles VA", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Founding Engineer", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Junior C or C++ Developer", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Java Developer I", [JobCategory.SOFTWARE_ENGINEERING]),
        (".Net Developer with AEM", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Cloud Network Engineer", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Network Development Engineer - IT Cloud", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Software Test Engineer I", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Software Quality Assurance Engineer", [JobCategory.SOFTWARE_ENGINEERING]),
        (
            "Software Verification Engineer - New College Grad 2027",
            [JobCategory.SOFTWARE_ENGINEERING],
        ),
        ("Entry Level Software Tester", [JobCategory.SOFTWARE_ENGINEERING]),
        ("Junior Data Engineer", [JobCategory.DATA_ENGINEERING]),
        ("Analytics Engineer 1", [JobCategory.DATA_ENGINEERING]),
        ("Machine Learning Engineer New Grad", [JobCategory.ML_AI]),
        ("Applied AI Engineer", [JobCategory.ML_AI]),
        ("Artificial Intelligence Engineer - Multiple Levels", [JobCategory.ML_AI]),
        ("AI Frameworks Engineer", [JobCategory.ML_AI]),
        ("AI Researcher", [JobCategory.ML_AI]),
        ("Research Scientist New Grad", [JobCategory.ML_AI]),
        ("Applied Research Engineer New Grad", [JobCategory.ML_AI]),
        ("Graduate Quantitative Researcher", [JobCategory.ML_AI]),
        ("Quantitative Sports Researcher - Graduate Hire", [JobCategory.ML_AI]),
        ("Junior Data Scientist", [JobCategory.DATA_SCIENCE]),
        ("Data Analyst I", [JobCategory.DATA_ANALYTICS]),
        ("Junior Business Intelligence Analyst", [JobCategory.DATA_ANALYTICS]),
    ],
)
def test_classify_single_category_titles(title: str, expected: list[JobCategory]) -> None:
    assert classify_job_categories(title) == [category.value for category in expected]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "Software Engineer 1 - AI/ML",
            [JobCategory.SOFTWARE_ENGINEERING, JobCategory.ML_AI],
        ),
        (
            "Junior Full Stack AI Engineer",
            [JobCategory.SOFTWARE_ENGINEERING, JobCategory.ML_AI],
        ),
        (
            "Software Engineer - Data Platform",
            [JobCategory.SOFTWARE_ENGINEERING, JobCategory.DATA_ENGINEERING],
        ),
        (
            "IT Data Engineer 1 - AI/LLM",
            [JobCategory.DATA_ENGINEERING, JobCategory.ML_AI],
        ),
        (
            "Software Engineering/ML/Data Scientist New Grad",
            [JobCategory.SOFTWARE_ENGINEERING, JobCategory.ML_AI, JobCategory.DATA_SCIENCE],
        ),
        (
            "Founding Engineer - Applied Research",
            [JobCategory.SOFTWARE_ENGINEERING, JobCategory.ML_AI],
        ),
        (
            "R&D Graduate programme - Data Sciences & AI",
            [JobCategory.ML_AI, JobCategory.DATA_SCIENCE],
        ),
    ],
)
def test_classify_multi_label_titles(title: str, expected: list[JobCategory]) -> None:
    assert classify_job_categories(title) == [category.value for category in expected]


@pytest.mark.parametrize(
    "title",
    [
        "barista - Store# 27891 - US 192 & OLD CANOE CREEK",
        "Android Police - News Writer",
        "Vocational Specialist - Job Developer - Disability Services",
        "Community Hab Skill Developer",
        "Executive Assistant I - Software Device OS",
        "Content Judgement Operations - Graduate - TikTok",
        "Associate Cloud Support Engineer",
        "GIS Analyst 1 New Grad",
    ],
)
def test_classify_noise_and_adjacent_roles_as_other(title: str) -> None:
    assert classify_job_categories(title) == [JobCategory.OTHER.value]


def test_frontend_engineer_with_data_science_team_suffix_is_not_data_science() -> None:
    title = "Front-End Engineer - Measurement - Ad Tech - and Data Science - Reporting Experience"
    assert classify_job_categories(title) == [JobCategory.SOFTWARE_ENGINEERING.value]


def test_normalize_categories_deduplicates_and_preserves_canonical_order() -> None:
    assert normalize_categories(["ml_ai", "software_engineering", "ml_ai", "data_engineering"]) == [
        "software_engineering",
        "data_engineering",
        "ml_ai",
    ]
