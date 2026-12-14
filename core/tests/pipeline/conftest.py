import pymupdf as fitz
import pytest
from ats_core.pipeline import Criteria, DictCache, MockAI, PipelineCtx

CV_LINES = [
    "Nguyễn Văn An",
    "Senior Java Developer",
    "Email: an.nguyen@example.com | Phone: +84 912 345 678 | 0987654321",
    "GitHub: https://github.com/vanan-dev  LinkedIn: linkedin.com/in/van-an",
    "Address: 25 Lê Lợi, Quận 1, TP.HCM",
    "CCCD: 079201001234",
    "Expected salary: 3000 USD",
    "Experience",
    "Senior Java Developer | Alpha Payments Ltd | 01/2018 – nay",
    "Built Kubernetes deployments, Spring Boot microservices on AWS with Kafka.",
    "Java Developer | Beta Systems | 2013 - 2017",
    "PostgreSQL, Docker, Python, Git, REST API",
    "Codility: FAILED",
    "AWS Certified Solutions Architect",
    "English (fluent)",
    "Bachelor of Science, Hanoi University",
]


def make_pdf(lines, hidden=(), footer=None, header=None, pages=1, long_pad=0) -> bytes:
    doc = fitz.open()
    for p in range(pages):
        page = doc.new_page()
        y = 80
        for t in lines:
            page.insert_text((50, y), t, fontname="helv", fontsize=10)
            y += 14
        for _ in range(long_pad):
            page.insert_text((50, y), "Worked on distributed systems and payment platforms.", fontsize=10)
            y += 11
            if y > 780:
                break
        for h in hidden:
            page.insert_text((50, 60), h, fontsize=10, color=(1, 1, 1))
        if header:
            page.insert_text((50, 20), header, fontsize=8)
        if footer:
            page.insert_text((50, 825), footer, fontsize=8)
    doc.set_metadata({"author": "Nguyen Van An", "title": "CV An"})
    return doc.tobytes()


def make_scanned_pdf() -> bytes:
    src = fitz.open()
    pg = src.new_page()
    pg.draw_rect(fitz.Rect(50, 50, 300, 200), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
    pix = pg.get_pixmap()
    doc = fitz.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pix)
    return doc.tobytes()


@pytest.fixture
def cv_pdf():
    return make_pdf([ln.replace("–", "-") for ln in CV_LINES], footer="Phone 0912 345 678 github.com/vanan-dev")


@pytest.fixture
def crit():
    return Criteria(
        title="Senior Java Developer", role_family="backend", required_years=5,
        must_haves=[
            {"id": "m1", "text": "Java", "keywords": ["java"]},
            {"id": "m2", "text": "Kubernetes", "keywords": ["kubernetes|k8s"]},
            {"id": "m3", "text": "Terraform", "keywords": ["terraform"]},
        ],
        skills=["Java", "Spring Boot", "Kafka", "AWS", "Terraform"],
        nice_to_haves=[{"id": "n1", "text": "Postgres", "keywords": ["postgresql"]}],
    )


@pytest.fixture
def ctx():
    return PipelineCtx(ai=MockAI(), ai_enabled=True, fault=None, cache=DictCache(), model="claude-haiku-5-5")
