"""Fictional careers authored for the shared demonstration pool."""

import random
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
COUNT = 120
SEED = 20261217
JOBS = (
    "si-java",
    "si-go",
    "si-sre-us",
    "si-fe-eu",
    "si-data-sg",
    "si-fs-sg",
    "si-node-au",
    "si-devops-au",
    "si-unity-jp",
    "si-go-jp",
    "si-java-uk",
    "si-qa-uk",
)

VI_CITIES = [
    ("TP. Hồ Chí Minh", "Đại học Công nghệ Thông tin, ĐHQG TP.HCM"),
    ("Hà Nội", "Đại học Công nghệ, ĐHQG Hà Nội"),
    ("Đà Nẵng", "Đại học Bách khoa, Đại học Đà Nẵng"),
    ("Huế", "Đại học Khoa học, Đại học Huế"),
    ("Cần Thơ", "Đại học Cần Thơ"),
    ("TP. Hồ Chí Minh", "Đại học Khoa học Tự nhiên, ĐHQG TP.HCM"),
    ("Hà Nội", "Học viện Công nghệ Bưu chính Viễn thông"),
    ("Bình Dương", "Đại học Quốc tế Miền Đông"),
    ("Hải Phòng", "Đại học Hàng hải Việt Nam"),
]
EN_CITIES = [
    ("Singapore", "Singapore Institute of Technology"),
    ("Kuala Lumpur, Malaysia", "Universiti Malaya"),
    ("Melbourne, Australia", "RMIT University"),
    ("Manila, Philippines", "University of the Philippines"),
    ("Bengaluru, India", "PES University"),
    ("Dublin, Ireland", "Technological University Dublin"),
    ("Rotterdam, Netherlands", "Hogeschool Rotterdam"),
    ("Vancouver, Canada", "Simon Fraser University"),
    ("Nairobi, Kenya", "University of Nairobi"),
    ("Lisbon, Portugal", "Instituto Superior Técnico"),
    ("Brisbane, Australia", "Queensland University of Technology"),
    ("Auckland, New Zealand", "University of Auckland"),
]
# Fictional employers. Repeated root names give the shared pool plausible movement between teams.
EMPLOYER_ROOTS = [
    "North Quay",
    "Marlin Road",
    "April Fern",
    "Juniper Gate",
    "Mica Field",
    "Wren Ferry",
    "Saffron Key",
    "Keel & Reed",
    "Bright Terrace",
    "Sedge Point",
    "Silver Awning",
    "Rook Bridge",
    "Orchid Pier",
    "Kestrel Vale",
    "Amber Rill",
    "Indigo Loom",
    "Coral Switch",
    "Manifold Orchard",
    "Granite Bay",
    "Hazel Dune",
    "Tern Court",
    "Copper Mews",
    "Aspen Ledger",
    "Umber Harbour",
]
EMPLOYER_FIELDS = [
    "Payments",
    "Infrastructure",
    "Cloud",
    "Digital",
    "Analytics",
    "Software",
    "Integrations",
    "Systems",
    "Games",
    "Interactive",
    "Assurance",
    "Product Lab",
]
DEGREES = [
    ("B.Eng. in Software Engineering", "Kỹ sư Kỹ thuật phần mềm"),
    ("B.Sc. in Computer Science", "Cử nhân Khoa học máy tính"),
    ("B.Eng. in Information Technology", "Kỹ sư Công nghệ thông tin"),
    ("B.Sc. in Information Systems", "Cử nhân Hệ thống thông tin"),
    ("B.Sc. in Applied Computing", "Cử nhân Tin học ứng dụng"),
]
PROJECT_TITLES = {
    "en": "Selected project",
    "vi": "Dự án tiêu biểu",
    "mix": "Dự án / Selected project",
}
HEADINGS = {
    "en": ("Profile", "Experience", "Technical skills", "Education", "Languages", "Working practices"),
    "vi": ("Giới thiệu", "Kinh nghiệm", "Kỹ năng kỹ thuật", "Học vấn", "Ngoại ngữ", "Phương pháp làm việc"),
    "mix": (
        "Giới thiệu / Profile",
        "Kinh nghiệm / Experience",
        "Kỹ năng / Skills",
        "Học vấn / Education",
        "Ngoại ngữ / Languages",
        "Cách làm việc / Practices",
    ),
}
PRACTICES_VI = {
    "backend": "Thiết kế dịch vụ, vận hành ứng dụng, di chuyển dữ liệu",
    "frontend": "Trợ năng, hiệu năng trình duyệt, hệ thống thiết kế",
    "fullstack": "Thiết kế API, luồng công việc trên web, triển khai",
    "data": "Khôi phục pipeline, hợp đồng dữ liệu, mô hình kho dữ liệu",
    "devops": "Vận hành hạ tầng, theo dõi dịch vụ, tự động hóa",
    "mobile": "Hệ thống gameplay, hiệu năng thiết bị, kiểm tra bản dựng",
    "qa": "Kiểm thử tự động, dữ liệu kiểm thử, hồ sơ phát hành",
}


@dataclass(frozen=True)
class Role:
    title: str
    company: str
    dates: str
    bullets: tuple[str, ...]


@dataclass(frozen=True)
class Resume:
    id: str
    name: str
    email: str
    title: str
    locale: str
    city: str
    family: str
    job_id: str
    profile: str
    roles: tuple[Role, ...]
    skillset: tuple[str, ...]
    practices: str
    degree: str
    school: str
    graduation: str
    languages: tuple[str, ...]
    project: tuple[str, str] | None
    template: int
    docx: bool

    @property
    def stem(self) -> str:
        folded = unicodedata.normalize("NFKD", self.name.lower().replace("đ", "d"))
        plain = "".join(char for char in folded if not unicodedata.combining(char))
        return f"{self.id}-{re.sub('[^a-z]+', '-', plain).strip('-')}"

    @property
    def headings(self) -> tuple[str, ...]:
        return HEADINGS[self.locale]


def data_lines(name: str):
    for line in (HERE / name).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            yield line


def parts(line: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in line.split("|"))


def date_range(start: tuple[int, int], end: tuple[int, int] | None, locale: str) -> str:
    begin = f"{start[1]:02d}/{start[0]}"
    finish = f"{end[1]:02d}/{end[0]}" if end else ("nay" if locale == "vi" else "Present")
    return f"{begin} – {finish}"


def term_before(year: int, month: int) -> tuple[int, int]:
    return (year, month - 1) if month > 1 else (year - 1, 12)


def email_for(name: str, index: int) -> str:
    folded = unicodedata.normalize("NFKD", name.lower().replace("đ", "d"))
    words = re.findall(r"[a-z]+", "".join(char for char in folded if not unicodedata.combining(char)))
    first, last = words[0], words[-1]
    aliases = (
        f"{first}.{last}",
        f"{first[0]}{last}",
        f"{last}.{first}",
        f"{first.capitalize()}.{last.capitalize()}",
        f"{first}_{last}",
        f"{first}-{last}",
        ".".join(words[-3:]),
    )
    domain = ("example.com", "example.net", "example.org")[(index // 2) % 3]
    return f"{aliases[index % len(aliases)]}@{domain}"


def profile_for(system: str, audience: str, stack: tuple[str, ...], locale: str, index: int) -> str:
    if locale == "vi":
        phrases = (
            "Phụ trách {system} cho {audience}, dùng {stack}.",
            "Tập trung vào {system}. Làm việc với {audience} và dùng {stack} trong công việc hằng ngày.",
        )
    elif locale == "mix":
        phrases = (
            "Dự án hiện tại: {system}. The work is built in {stack} for {audience}.",
            "Công nghệ chính: {stack}. Current delivery work covers {system} for {audience}.",
        )
    else:
        phrases = (
            "I work on {system} for {audience}, using {stack}.",
            "I build and maintain {system} for {audience}. My day-to-day tools include {stack}.",
            "My recent work centres on {system}, with {stack} in production for {audience}.",
            "Currently building {system} in {stack} for {audience}.",
        )
    return phrases[index % len(phrases)].format(
        system=system,
        audience=audience,
        stack=(" và " if locale == "vi" else " and ").join(stack[:2]),
    )


def create_resumes() -> list[Resume]:
    name_groups = [parts(line) for line in data_lines("people.txt")]
    vietnamese = [parts(line) for line in data_lines("vietnamese.txt")]
    projects = [parts(line) for line in data_lines("projects.txt")]
    early_roles = [parts(line) for line in data_lines("early_roles.txt")]
    resumes = []
    group = -1
    for line in data_lines("scenarios.txt"):
        if line.startswith("@"):
            group += 1
            slot = -1
            headline, family, previous_title, practices = parts(line[1:])
            continue
        slot += 1
        number = 1 + len(resumes)
        name = name_groups[group][slot]
        system, audience, stack, action, outcome = parts(line)
        stack = parts(stack.replace(",", "|"))
        vi = slot < 2
        viet_local = slot in (0, 1, 2, 5, 6, 7)
        locale = "vi" if vi else ("mix" if slot in (2, 5) else "en")
        if vi:
            system, audience, action, outcome = vietnamese[group * 2 + slot]
        rng = random.Random(SEED + number)
        city, school = rng.choice(VI_CITIES if viet_local else EN_CITIES)
        final_year = rng.randrange(2013, 2025)
        single = slot in (1, 6)
        extended = slot in (2, 7)
        if single:
            final_year = max(2022, final_year)
        if extended:
            final_year = min(2017, final_year)
        month = rng.choice((1, 2, 4, 6, 8, 9, 11))
        first = (final_year, rng.choice((7, 8, 9, 10)))
        if single:
            current = first
        else:
            current = (rng.randrange(max(2019, final_year + (3 if extended else 1)), 2027), month)
        advance = current[0] - final_year
        title = headline
        if advance > 7 and number % 3 == 0:
            title = "Senior " + title
        elif (current[0] - final_year <= 2 and number % 2 == 0) or single:
            title = "Associate " + title
        if number in (11, 19, 69, 89, 90, 99, 110):
            title = {
                11: "Go Infrastructure Engineer",
                19: "Platform Engineer",
                69: "TypeScript Backend Engineer",
                89: "Godot Game Systems Developer",
                90: "Unreal Gameplay Engineer",
                99: "Elixir Server Engineer",
                110: ".NET Integration Engineer",
            }[number]
        elif number in (42, 55, 120):
            title = {
                42: "Streaming Data Engineer",
                55: "Full-stack .NET Engineer",
                120: "Software Test Engineer",
            }[number]
        org = f"{EMPLOYER_ROOTS[(number + group) % len(EMPLOYER_ROOTS)]} {EMPLOYER_FIELDS[group]}"
        former_org = f"{EMPLOYER_ROOTS[(number * 5 + 11) % len(EMPLOYER_ROOTS)]} Services"
        degree = rng.choice(DEGREES)[vi]
        languages = (
            ("Tiếng Việt · Bản ngữ", "Tiếng Anh · " + rng.choice(("B2", "C1", "dùng trong công việc")))
            if vi
            else (
                "Vietnamese · Native",
                "English · " + rng.choice(("B2", "C1", "professional working proficiency")),
            )
            if viet_local
            else (
                "English · " + rng.choice(("Native", "Fluent", "Professional working proficiency")),
                rng.choice(("French · B1", "Spanish · B2", "Japanese · N3", "German · B1", "Mandarin · B2")),
            )
        )
        former_text, project_title, project_text = projects[number - 1]
        profile = profile_for(system, audience, stack, locale, group + slot)
        earlier_title = previous_title
        if final_year >= 2022 and advance <= 2 and group not in (0, 4, 9):
            earlier_title = "Junior " + earlier_title

        project = (project_title, project_text)
        recent_work = [action + ".", outcome + "."]
        if single:
            recent_work.append(former_text)
        if number == 62:
            recent_work.append(
                "Xác nhận với điều phối viên khi nào cần giữ tài xế đã nhận đơn, kể cả khi hướng dẫn "
                "giao hàng thay đổi sau giờ đóng cửa."
            )
        elif number == 82:
            recent_work.append(
                "Thử riêng thao tác giữ nút với hai tay cầm đời cũ và đồng bộ lại gợi ý trên màn hình "
                "sau khi người chơi đổi từ tay cầm sang bàn phím."
            )
        if (slot + group) % 3 == 1 and not single and number != 110:
            recent_work.append(f"{project_title}. {project_text}")
            project = None
        roles = [Role(title, org, date_range(current, None, locale), tuple(recent_work))]
        previous_start = first
        if extended:
            previous_start = (first[0] + 2, first[1])
        if not single:
            roles.append(
                Role(
                    earlier_title,
                    former_org,
                    date_range(previous_start, term_before(*current), locale),
                    (former_text,),
                )
            )
        if extended:
            early_title, early_text = early_roles[group * 2 + (slot == 7)]
            early_org = f"{EMPLOYER_ROOTS[(number + 6) % len(EMPLOYER_ROOTS)]} Technology"
            roles.append(
                Role(
                    early_title,
                    early_org,
                    date_range(first, term_before(*previous_start), locale),
                    (early_text,),
                )
            )
        resumes.append(
            Resume(
                id=f"synth-{number:03}",
                name=name,
                email=email_for(name, number),
                title=title,
                locale=locale,
                city=city,
                family=family,
                job_id=JOBS[group],
                profile=profile,
                roles=tuple(roles),
                skillset=stack,
                practices=PRACTICES_VI[family] if vi else practices,
                degree=degree,
                school=school,
                graduation=str(final_year),
                languages=languages,
                project=project,
                template=(number - 1) % 8,
                docx=(slot + group * 2) % 5 == 0,
            )
        )
    assert len(resumes) == COUNT and len({resume.name for resume in resumes}) == COUNT
    assert len({resume.email.casefold() for resume in resumes}) == COUNT
    return resumes
