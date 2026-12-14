# ruff: noqa: F811

from conftest import hcm  # noqa: F401


def test_branch_manager_cannot_read_restricted_job(hcm):
    db = hcm.app_.state.db
    with db.tx("fde") as cur:
        cur.execute("SELECT id FROM jobs WHERE confidentiality<>'standard'")
        restricted = [r["id"] for r in cur.fetchall()]
    assert restricted
    for role, can in (("branch_manager", False), ("recruiter", False), ("risk_committee", False), ("exec_hr", True), ("fde", True), ("admin", True)):
        with db.tx(role) as cur:
            cur.execute("SELECT id FROM jobs WHERE id = ANY(%s)", (restricted,))
            assert bool(cur.fetchall()) is can, role
            cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id = ANY(%s)", (restricted,))
            assert (cur.fetchone()["n"] > 0) is can, role
            cur.execute("SELECT count(*) AS n FROM cv_lines l JOIN cv_documents d ON d.id=l.cv_id WHERE d.job_id = ANY(%s)", (restricted,))
            assert (cur.fetchone()["n"] > 0) is can, role
            cur.execute("SELECT count(*) AS n FROM scores WHERE job_id = ANY(%s)", (restricted,))
            assert (cur.fetchone()["n"] > 0) is can, role


def test_no_role_sees_nothing_restricted(hcm):
    with hcm.app_.state.db.tx("") as cur:
        cur.execute("SELECT count(*) AS n FROM jobs WHERE confidentiality<>'standard'")
        assert cur.fetchone()["n"] == 0


def test_api_hides_restricted_job(hcm):
    hcm.cookies.set("ats_role", "branch_manager")
    try:
        ids = [j["id"] for j in hcm.get("/api/jobs").json()]
        assert hcm.get("/api/jobs/cb-cro").status_code == 404 and "cb-cro" not in ids
    finally:
        hcm.cookies.set("ats_role", "fde")
    assert hcm.get("/api/jobs/cb-cro").status_code == 200
