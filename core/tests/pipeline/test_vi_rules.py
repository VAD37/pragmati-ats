"""Rules fallback on Vietnamese careers: date formats and banking titles (the '38% vs 85%' failure)."""
import json
from pathlib import Path

import pytest
from ats_core.engine import criteria_of
from ats_core.pipeline import Assessment, Line, rules
from ats_core.pipeline.assess import rules_data
from ats_core.pipeline.score import score

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("text,start,end", [
    ("03/2019 - nay", (2019, 3), "now"), ("T3/2019 – Hiện tại", (2019, 3), "now"),
    ("Từ 2019 đến 2021", (2019, 1), (2021, 12)), ("từ 2015 đến nay", (2015, 1), "now"),
    ("Mar 2019 – Present", (2019, 3), "now"), ("2010-2022", (2010, 1), (2022, 12)),
    ("03-2012 - 05-2024", (2012, 3), (2024, 5)), ("2008.06 – 2012.02", (2008, 6), (2012, 2)),
    ("2019.03 – 2021.06", (2019, 3), (2021, 6)), ("03-2019 - 05-2021", (2019, 3), (2021, 5)),
    ("Tháng 3 năm 2019 - Tháng 6 năm 2021", (2019, 3), (2021, 6)), ("Tháng 03/2019 đến nay", (2019, 3), "now"),
    ("T3/2019 - T6/2021", (2019, 3), (2021, 6)), ("10/2015 – 03/2019", (2015, 10), (2019, 3)),
    ("Jan 2015 to Dec 2020", (2015, 1), (2020, 12)),
])
def test_parse_range_formats(text, start, end):
    got = rules.parse_range(text)
    assert got, text
    _m, s, e, cur = got
    assert s == start
    if end == "now":
        assert cur
    else:
        assert e == end and not cur


@pytest.mark.parametrize("title,fam", [
    ("Trưởng phòng Khách hàng Doanh nghiệp", "credit"), ("Phó phòng Tín dụng", "credit"),
("Chuyên viên quan hệ khách hàng doanh nghiệp", "credit"),
    ("Chuyên viên Tín dụng", "credit"), ("Trưởng phòng Kỹ thuật", "management"),
])
def test_banking_titles_map_to_credit(title, fam):
    assert rules.title_family(title) == fam


def test_branch_director_is_credit_seniority_for_a_credit_job():
    ls = _lines(["Giám đốc chi nhánh | Ngân hàng Á Châu | 2010 - 2020", "Phê duyệt tín dụng doanh nghiệp"])
    assert rules.extract_rules(ls, "credit")[0][0]["value"]["family"] == "credit"
    assert rules.extract_rules(ls, "management")[0][0]["value"]["family"] == "management"


def _lines(rows):
    return [Line(id=f"p1.L{i}", page=1, n=i, text=t, zone="") for i, t in enumerate(rows, 1)]


def _crit():
    seed = json.loads((ROOT / "fixtures/seed/carbon.json").read_text())
    return criteria_of(next(j for j in seed["jobs"] if j["id"] == "cb-ccm")["criteria"])


def _score(rows):
    crit, ls = _crit(), _lines(rows)
    d = rules_data(ls, crit)
    a = Assessment([], d["cv_role_family"], d["relevant_years"], "rules_only", 0.6, None, "t", items=d["items"],
                   relevant_years=d["relevant_years"], years_line_ids=d["years_line_ids"])
    return score(a, crit, ls), d


HEAD = [
    "Trần Thị Mai", "Trưởng phòng Khách hàng Doanh nghiệp",
    "Trưởng phòng Khách hàng Doanh nghiệp | Ngân hàng Á Châu | 2012 - nay",
    "Thẩm định tín dụng doanh nghiệp, phân tích báo cáo tài chính, phân tích dòng tiền.",
    "Quản lý danh mục tín dụng 3.000 tỷ VND; xếp hạng tín dụng nội bộ theo Basel II.",
    "Chuyên viên Tín dụng | Ngân hàng Việt | 2008 - 2012", "Thẩm định tín dụng, cho vay doanh nghiệp.",
    "Tiếng Anh: IELTS 7.0",
]


def test_vietnamese_head_of_department_is_not_wrong_placement():
    sc, d = _score(HEAD)
    assert d["cv_role_family"] == "credit"
    assert sc.bucket != "wrong_placement" and sc.band in ("A", "B")


@pytest.mark.parametrize("a,b", [("03-2012 - 05-2024", "2008.06 – 2012.02"), ("Tháng 3 năm 2012 - Tháng 5 năm 2024", "T6/2008 - T2/2012")])
def test_dash_dot_dates_give_years(a, b):
    rows = list(HEAD)
    rows[2] = f"Trưởng phòng Tín dụng Doanh nghiệp | Ngân hàng Á Châu | {a}"
    rows[5] = f"Chuyên viên Tín dụng | Ngân hàng Việt | {b}"
    sc, d = _score(rows)
    assert d["relevant_years"] >= 12
    assert sc.band in ("A", "B"), sc.reason


def test_protected_attributes_are_masked_and_counted():
    from ats_core.pipeline.mask import mask_text

    c: dict = {}
    t = mask_text("Ngày sinh: 12/03/1972 | Giới tính: Nữ | Tình trạng hôn nhân: Đã kết hôn, 2 con | Dân tộc: Kinh | Tôn giáo: Phật giáo", c)
    assert c["protected"] >= 5 and not any(x in t for x in ("1972", "Nữ", "kết hôn", "Kinh", "Phật"))
    c = {}
    t = mask_text("Age: 54 · Female · Married", c)
    assert c["protected"] == 3 and "Female" not in t
    c = {}
    assert mask_text("Tiếng Anh: IELTS 7.0 | Gender-neutral tooling", c) == "Tiếng Anh: IELTS 7.0 | Gender-neutral tooling" and not c
