"""Silico: the wider shared pool (pods 3-6, new demands, ~39 more engineers). One-page CVs built from per-family bullet pools.

Synthetic people only: fictional Vietnamese names, example.com emails (derived in _common), fake phones, fictional employers.
Deterministic: every choice is a fixed index or a seeded draw, so a re-run writes the same bytes."""
from __future__ import annotations

import random

from _common import CV, SEED, R, slug

UNI = ["Đại học Bách khoa TP.HCM", "Đại học Công nghệ Thông tin TP.HCM", "Đại học Khoa học Tự nhiên TP.HCM", "Đại học Bách khoa Hà Nội",
       "Đại học Công nghệ, ĐHQGHN", "Đại học FPT", "Đại học Bách khoa Đà Nẵng", "Đại học Cần Thơ", "Học viện Công nghệ Bưu chính Viễn thông"]
CITY = ["Quận 7, TP. Hồ Chí Minh", "Quận 1, TP. Hồ Chí Minh", "TP. Thủ Đức, TP. Hồ Chí Minh", "Quận Cầu Giấy, Hà Nội", "Quận Hải Châu, Đà Nẵng",
        "Quận Thanh Xuân, Hà Nội", "Quận Bình Thạnh, TP. Hồ Chí Minh", "Ninh Kiều, Cần Thơ"]

PREV = ["Greenfield Software", "Lotus Digital", "Sao Bang Tech", "Cobalt Works", "Mekong Bits", "Tre Xanh Labs", "Haiphong Systems", "Dong Du Software", "Kim Long Tech"]  # fictional

# family -> (default skills, bullet pool). A bullet carries the keywords the matching job asks for.
FAM = {
    "java": (["Java", "Spring Boot", "Microservices", "REST", "PostgreSQL", "Kafka", "Docker", "Kubernetes", "AWS", "CI/CD"], [
        "Spring Boot microservices and REST APIs in production; JUnit and Mockito test suites.",
        "PostgreSQL schema design, tuning and Flyway migrations; Oracle integration for legacy modules.",
        "Kafka event streaming and RabbitMQ messaging between services; idempotent consumers.",
        "Docker images, Kubernetes deployments on AWS EKS; CI/CD pipelines in GitLab and GitHub Actions.",
        "On-call owner for two services; cut p99 latency by 35% with caching and query fixes.",
        "Code reviews and mentoring for two junior engineers; English stand-ups with the client team.",
    ]),
    "sre": (["Kubernetes", "Terraform", "Prometheus", "Grafana", "AWS", "Helm", "ArgoCD", "CI/CD", "Linux", "Python"], [
        "Run Kubernetes clusters on EKS and GKE; Helm charts and ArgoCD for 30 services.",
        "Terraform modules for networking, clusters and IAM; infrastructure as code reviewed by pull request.",
        "Prometheus, Grafana and OpenTelemetry dashboards; SLO alerts that cut noisy pages by 40%.",
        "On-call rota and incident management; post-incident reviews and runbooks.",
        "CI/CD with GitHub Actions and GitLab CI; deploy lead time from days to under an hour.",
        "Cost and capacity reviews on AWS; right-sizing saved 22% of the monthly bill.",
    ]),
    "go": (["Go", "gRPC", "Redis", "PostgreSQL", "Kubernetes", "Docker", "Prometheus", "WebSocket", "CI/CD"], [
        "Go services (golang) handling 6,000 requests per second; gRPC and WebSocket APIs.",
        "Redis caching and PostgreSQL storage; leaderboard and session services.",
        "Kubernetes and Docker deployments; Helm and GitHub Actions CI/CD.",
        "Prometheus and Grafana observability; tracing with OpenTelemetry.",
        "Load tests with k6 before every launch; capacity plan for peak evening traffic.",
        "Code reviews and design docs; English calls with the client's engineers.",
    ]),
    "fe": (["React", "TypeScript", "Redux", "Next.js", "Storybook", "Jest", "Playwright", "CSS", "Accessibility"], [
        "React and TypeScript single-page applications; Redux Toolkit and React Query for state.",
        "Design system in Storybook shared by 5 product teams; accessible components (WCAG 2.1 AA).",
        "Jest, Testing Library and Playwright tests; visual regression in CI.",
        "Web performance work: bundle splitting, lazy loading, Core Web Vitals in the green.",
        "Next.js server-side rendering for SEO-critical pages; edge caching.",
        "Pairing with designers and backend engineers; English demos to the client every sprint.",
    ]),
    "data": (["Python", "SQL", "Airflow", "Spark", "dbt", "Snowflake", "Kafka", "AWS", "Data quality"], [
        "Python and SQL pipelines orchestrated in Airflow; 140 DAGs, 99.5% on-time.",
        "Spark batch jobs and Kafka streaming ingestion; Parquet lake on S3.",
        "dbt models on Snowflake and BigQuery; tests and documentation for 300 models.",
        "Data quality checks with Great Expectations; de-identification of patient and customer records.",
        "HL7 and FHIR feeds from clinical systems mapped into the warehouse.",
        "Dashboards for operations teams; English requirements workshops with the client.",
    ]),
    "node": (["Node.js", "TypeScript", "NestJS", "Express", "PostgreSQL", "MongoDB", "Redis", "Docker", "AWS", "REST", "GraphQL"], [
        "Node.js and TypeScript REST and GraphQL APIs on NestJS; microservices with SQS and Kafka.",
        "PostgreSQL and MongoDB data models; Redis caching for hot paths.",
        "Docker and AWS (ECS, Lambda, S3) deployments with Terraform; GitHub Actions CI/CD.",
        "Shipment tracking and GPS event ingestion at 1,500 events per second.",
        "Jest and Supertest suites; contract tests against partner APIs.",
        "Code reviews and on-call; English stand-ups with the client's team.",
    ]),
    "unity": (["Unity", "C#", "Gameplay", "Netcode", "Photon", "Shaders", "Profiling", "Git", "Jenkins"], [
        "Unity and C# gameplay systems: combat, inventory and progression for a live mobile game.",
        "Multiplayer netcode with Photon and Mirror; client prediction and rollback for 4-player matches.",
        "Performance profiling on mid-range Android and iOS devices; frame time from 28 ms to 14 ms.",
        "Shader Graph effects and addressables for asset loading; build size cut by 30%.",
        "Git, Jenkins and Unity Cloud Build pipelines; nightly builds and automated smoke tests.",
        "Worked daily with designers and artists; English and Japanese-language stand-ups with the studio.",
    ]),
    "qa": (["Selenium", "Playwright", "Cypress", "Postman", "REST Assured", "JMeter", "Jenkins", "SQL", "API testing"], [
        "Test automation with Playwright and Selenium; 600 regression tests running in CI.",
        "API testing with Postman and REST Assured; contract checks on every release.",
        "Jenkins and GitHub Actions pipelines; flaky-test triage down from 9% to under 1%.",
        "Test strategy, risk-based test plans and exploratory testing for policy and claims journeys.",
        "Performance testing with JMeter and Gatling; capacity report before each peak period.",
        "Bug triage with developers and product owners; English release sign-off calls.",
    ]),
}
TITLE = {"java": "Java Backend Engineer", "sre": "Site Reliability Engineer", "go": "Go Backend Engineer", "fe": "Frontend Engineer",
         "data": "Data Engineer", "node": "Backend Engineer (Node.js)", "unity": "Unity Gameplay Engineer", "qa": "QA Automation Engineer"}


def eng(name, fam, years, company, prev="", idx="01234", title=None, ext="pdf", drop=(), add=(), lang="mix", gh=True, city=None,
        extra="", hq=""):
    """One engineer. `idx` picks bullets from the family pool; `drop` / `add` edit the skills line; `hq` is the previous employer."""
    skills0, pool = FAM[fam]
    rnd = random.Random(f"{SEED}-pool-{name}")
    title = title or TITLE[fam]
    start = 2026 - max(1, round(years * 0.65))
    first = 2026 - round(years)
    stem = slug(name).replace(".", "-") + "-" + slug(title.split("(")[0].strip()).replace(".", "-")
    cur = R(title, company, f"{rnd.randint(1, 9):02d}/{start} – nay", [pool[int(i)] for i in idx], rnd.choice(CITY).split(",")[0] + ", VN")
    roles = [cur]
    if years >= 2.5:
        roles.append(R(("Junior " + title) if years > 4 else title, hq or rnd.choice(PREV), f"{first} – {start}", [pool[int(idx[-1])][:110].rstrip(" ,;.") + "."]))
    skills = [s for s in skills0 if s not in drop] + list(add)
    uni = rnd.choice(UNI)
    return CV(
        stem=stem, name=name, ext=ext, lang=lang, years=years, headline=f"{title} — {years:g} {'năm' if lang != 'en' else 'years'}"
                                                                          f"{' / years' if lang == 'mix' else ''}",
        address=city or rnd.choice(CITY), github=(f"github.com/{slug(name).replace('.', '')[:14]}" if gh and rnd.random() < 0.6 else None),
        summary=[f"{years:g} years as a {title.lower()}. {extra}".strip()], roles=roles,
        education=[f"Kỹ sư Công nghệ Thông tin, {uni}, {first - 4} – {first}"], skills=skills,
        langs=["Tiếng Việt: bản ngữ", f"English: IELTS {rnd.choice(['6.5', '7.0', '7.5'])}"],
    )


# ---- the people: (cv, tag). The tag is the intent, for the expected bands (fit / ok / weak / wrong).
P = {}


def add(key, cv):
    P[key] = cv
    return cv


# Java
add("nhung", eng("Phan Thị Hồng Nhung", "java", 7, "Sao Mai Insurance", "Fin-Nova Technologies", "012345", extra="Policy administration and claims platforms for insurance; Oracle and PostgreSQL.", add=["Insurance", "Claims"]))
add("hau", eng("Bùi Văn Hậu", "java", 5, "Vinasoft Cloud", "TMA Solutions", "01245", extra="Azure and SQL Server experience from a UK client project.", add=["Azure", "SQL Server"]))
add("phuoc", eng("Đặng Hữu Phước", "java", 8, "Harbor Digital", "NashTech", "012345", title="Java Tech Lead", extra="Led 6 engineers on an underwriting rules platform.", add=["Insurance", "Underwriting"]))
add("chi", eng("Lương Thị Kim Chi", "java", 2, "Cyber Academy", "", "014", drop=["Kafka", "Kubernetes"], extra="Graduate programme; Spring Boot and PostgreSQL in two internal tools."))
add("thinh", eng("Mạc Đức Thịnh", "java", 6, "PayLoop", "ShopNow Vietnam", "01235", extra="Wallet and payout services; fintech domain.", add=["Fintech", "Payments"], ext="txt"))
add("khoi", eng("Võ Đình Khôi", "java", 7, "Silico (client: AU retail bank)", "NashTech", "01234", title="Java Backend Engineer", extra="Rolling off the bench 20/01/2027."))
# Go / platform
add("minhgo", eng("Trần Nhật Minh", "go", 5, "Taiyo Games Studio", "Axon Soft", "01235", extra="Backend for a live multiplayer game; match and session services."))
add("van", eng("Lê Thị Thanh Vân", "sre", 5, "CloudNine Vietnam", "RetailEdge", "012345", extra="Kubernetes platform and incident management for fintech workloads."))
add("nbl", eng("Nguyễn Bảo Long", "sre", 4, "Mekong Cloud", "DataCentre VN", "0124", title="DevOps Engineer", extra="AWS-first DevOps; no production Go.", drop=["ArgoCD"]))
add("hung", eng("Phạm Gia Hưng", "go", 4, "Zeta Interactive", "StartupHub", "01234", extra="Go and gRPC services for a casual-games backend."))
add("ngan", eng("Đỗ Thị Ngân", "sre", 6, "Skyline Platform", "Axon Soft", "012345", title="Platform Engineer", extra="GKE and EKS platform for 40 teams; Go operators.", add=["Go"]))
add("tri", eng("Cù Minh Trí", "sre", 3, "DataCentre VN", "", "35", title="Systems Engineer", drop=["Terraform", "Helm", "ArgoCD"], ext="txt", extra="Linux servers and monitoring on premises; Kubernetes in a lab."))
# Frontend
add("tu", eng("Võ Thị Cẩm Tú", "fe", 7, "PixelForge", "FPT Software", "012345", title="Senior Frontend Engineer", extra="Design-system lead for a retail web platform."))
add("bao", eng("Đinh Quốc Bảo", "fe", 5, "Lumen Commerce", "Savvycom", "01245", title="Frontend Engineer", extra="Next.js storefronts for EU retail clients."))
add("nam", eng("Trương Hải Nam", "fe", 5, "Baobab Labs", "VNG", "0124", title="Software Engineer (React and Node.js)", add=["Node.js", "NestJS", "PostgreSQL", "Docker", "REST"], extra="React front ends with Node.js and PostgreSQL back ends."))
add("anh", eng("Ngô Thị Phương Anh", "fe", 3, "Mobi Studio", "", "0123", title="Frontend Engineer", extra="React and TypeScript for B2B dashboards."))
add("tuan_fe", eng("Kiều Anh Tuấn", "fe", 6, "Hoang Long Software", "TMA Solutions", "023", title="Web Developer (Vue and Angular)", drop=["React", "Redux", "Next.js", "Storybook", "Jest"], add=["Vue", "Angular", "RxJS"], extra="Vue and Angular applications; no production React."))
add("son_fe", eng("Lý Hoàng Sơn", "fe", 1, "Bright Academy", "", "03", title="Junior Frontend Developer", extra="One-year graduate programme; React in coursework and one internal tool.", drop=["Storybook", "Playwright", "Next.js"]))
# Data
add("huong", eng("Dương Thị Mai Hương", "data", 6, "MedBridge Analytics", "Zalo Health", "012345", extra="Clinical data pipelines for hospitals; HL7, FHIR and de-identification.", add=["HL7", "FHIR", "Healthcare"]))
add("dat", eng("Quách Văn Đạt", "data", 4, "Insight Works", "Tiki Data", "0125", extra="dbt and Snowflake analytics engineering for e-commerce.", drop=["Kafka"]))
add("hanh", eng("Tô Thị Bích Hạnh", "data", 3, "Retail Metrics", "", "35", title="Data Analyst", drop=["Spark", "Airflow", "Kafka", "dbt"], add=["Power BI"], extra="SQL reporting and dashboards; learning Airflow."))
add("khang", eng("Châu Minh Khang", "data", 4, "DeepRiver AI", "SoftWorks", "014", title="Machine Learning Engineer", drop=["Airflow", "dbt", "Snowflake"], add=["PyTorch", "scikit-learn"], extra="Model training and serving; feature pipelines in Python."))
add("my", eng("Hà Thị Diễm My", "data", 5, "Sunrise Health Tech", "Tiki Data", "01345", extra="BigQuery and GCP data platform for a clinic group; FHIR feeds.", add=["BigQuery", "GCP", "FHIR", "Healthcare"]))
add("hungpy", eng("Lâm Quốc Hưng", "data", 4, "Hanoi Soft", "", "0134", title="Python Developer", drop=["Spark", "dbt", "Snowflake"], add=["Django", "FastAPI"], extra="Python back ends and ETL scripts; Airflow in a side project."))
# Node
add("lan", eng("Vương Thị Ngọc Lan", "node", 5, "Cargo Wing Software", "VNG", "012345", extra="Fleet and shipment tracking APIs for logistics clients."))
add("phuc", eng("Từ Văn Phúc", "node", 4, "Portlink Tech", "Savvycom", "01235", extra="Node.js back ends for freight booking and tracking."))
add("bach", eng("Mai Xuân Bách", "node", 2, "StartupHub", "", "014", extra="Express and MongoDB APIs; first year with TypeScript.", drop=["NestJS", "GraphQL", "Redis"]))
add("duong", eng("Thái Bình Dương", "node", 4, "Mekong Apps", "ShopNow Vietnam", "0124", title="Software Engineer (Node.js and React)", add=["React"], extra="Node.js APIs and React admin consoles."))
# Unity
add("hoan", eng("Huỳnh Khải Hoàn", "unity", 6, "Taiyo Games Studio", "Gameloft Hanoi", "012345", extra="Lead gameplay engineer on a mobile PvP title."))
add("linh_u", eng("Tăng Thị Thùy Linh", "unity", 4, "Pocket Forge", "Cyber Academy", "0124", extra="Mobile casual and mid-core titles."))
add("duy", eng("Sầm Đức Duy", "unity", 5, "Nova Arcade", "VNG", "0245", title="Unreal Engine Programmer", drop=["Unity", "C#", "Photon"], add=["Unreal Engine", "C++"], extra="Unreal and C++ gameplay; Unity only for prototypes."))
add("ngoc_u", eng("Khúc Bảo Ngọc", "unity", 1, "Pixel Dojo", "", "04", extra="One year on a small mobile studio team; Unity and C#.", drop=["Netcode", "Photon", "Shaders", "Jenkins"]))
# QA
add("mai_q", eng("Kim Thị Tuyết Mai", "qa", 5, "InsureTech Lab", "FPT Software", "012345", title="QA Automation Engineer", extra="Policy and claims journeys; Playwright and API suites."))
add("thang", eng("Âu Văn Thắng", "qa", 3, "Kyber Solutions", "", "0123", title="QA Engineer", extra="Moved from manual to automated testing in 2024."))
add("ha_q", eng("Chung Thị Hà", "qa", 6, "Glasshouse Software", "TMA Solutions", "012345", title="SDET", extra="Java and REST Assured frameworks, JMeter performance tests.", add=["Java"]))
add("quan_q", eng("Lục Minh Quân", "qa", 4, "Hanoi Soft", "", "35", title="Manual Test Engineer", drop=["Selenium", "Playwright", "Cypress", "REST Assured", "JMeter", "Jenkins"], extra="Manual and exploratory testing; test cases in TestRail."))
# bench roll-offs (new)
add("hien", eng("Cao Thị Thu Hiền", "fe", 6, "Silico (client: EU travel platform)", "Lumen Commerce", "012345", title="Senior Frontend Engineer", extra="Rolling off the bench 05/01/2027."))
add("loc", eng("Đinh Hữu Lộc", "data", 6, "Silico (client: SG bank)", "Insight Works", "01235", extra="Rolling off the bench 31/12/2026."))
add("tuanb", eng("Bành Quốc Tuấn", "node", 6, "Silico (client: AU marketplace)", "Mekong Apps", "012345", extra="Rolling off the bench 15/01/2027."))

NEW_CVS = list(P.values())
