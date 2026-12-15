"""Tenant config loader. Core reads flags from the yaml, never the tenant id."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("ATS_ROOT") or Path(__file__).resolve().parents[2])


@dataclass
class Tenant:
    name: str
    raw: dict = field(default_factory=dict)

    def __getitem__(self, k):
        return self.raw[k]

    def get(self, k, default=None):
        return self.raw.get(k, default)

    @property
    def theme(self) -> str | None:
        """CSS theme key from config; None means the base theme."""
        return self.raw.get("theme") or None

    def permission(self, name: str, default: tuple = ("fde", "admin")) -> tuple:
        return tuple((self.raw.get("permissions") or {}).get(name) or default)

    @property
    def agency_ownership_days(self) -> int | None:
        return (self.raw.get("candidate_master") or {}).get("agency_ownership_days")

    @property
    def lock_message(self) -> str:
        return (self.raw.get("submittal_locks") or {}).get("message") or "Unavailable — locked by another active submittal"

    @property
    def lock_exclusive_from(self) -> str:
        """The submittal step from which a person is held for one pod only: other pods cannot send them or move theirs to that
        step or beyond. Default OFFER_ACCEPTED (final interviews in two pods coexist); a tenant may set INTERVIEW_FINAL."""
        v = (self.raw.get("submittal_locks") or {}).get("exclusive_from") or "OFFER_ACCEPTED"
        if v not in ("INTERVIEW_FINAL", "OFFER_ACCEPTED"):
            raise ValueError(f"submittal_locks.exclusive_from: {v!r} is not INTERVIEW_FINAL or OFFER_ACCEPTED")
        return v

    @property
    def role_labels(self) -> dict:
        return dict(self.raw.get("role_labels") or {})

    @property
    def roles(self) -> list[str]:
        return list(self.raw.get("roles", []))

    @property
    def default_role(self) -> str:
        return self.raw.get("default_role", "viewer")

    @property
    def adapters(self) -> list[str]:
        return list(self.raw.get("adapters", []))

    @property
    def rules(self) -> list[dict]:
        return list(self.raw.get("rules", []))

    @property
    def ai(self) -> dict:
        return self.raw.get("ai", {})

    @property
    def sort_by(self) -> str:
        """scoring.sort_by: `checklist` (weighted ticks, default) or `fit` (the assess_v2 holistic judgement)."""
        v = (self.raw.get("scoring") or {}).get("sort_by", "checklist")
        return v if v in ("fit", "checklist") else "checklist"

    @property
    def prompt(self) -> str:
        """ai.prompt: the assess prompt version. `fit` needs assess_v2; assess_v1 stays selectable."""
        v = self.ai.get("prompt", "assess_v1")
        return v if v in ("assess_v1", "assess_v2") else "assess_v1"

    @property
    def model(self) -> str:
        return self.ai.get("model", "claude-haiku-5-5")

    @property
    def budget_usd(self) -> float:
        env = self.ai.get("budget_usd_env", "AI_BUDGET_USD")
        v = os.environ.get(env)
        return float(v) if v not in (None, "") else float(self.ai.get("default_budget_usd", 5.0))

    @property
    def warn_usd(self) -> float | None:
        v = os.environ.get("AI_BUDGET_WARN_USD")
        return float(v) if v not in (None, "") else None

    @property
    def cost(self) -> dict:
        return self.raw.get("cost", {})

    @property
    def guest(self) -> dict:
        return self.raw.get("guest", {})

    @property
    def employer_aliases(self) -> dict:
        return self.raw.get("employer_aliases", {}) or {}

    @property
    def rls(self) -> dict:
        return self.raw.get("rls", {})

    @property
    def intake(self) -> dict:
        """intake: {enabled, source_label, pull_roles}. Absent or enabled: false = no pull button, the endpoints answer 404."""
        i = self.raw.get("intake") or {}
        return {"enabled": bool(i.get("enabled")), "source_label": str(i.get("source_label") or ""),
                "pull_roles": list(i.get("pull_roles") or ["recruiter", "fde", "admin"])}

    @property
    def second_pass(self) -> dict:
        """second_pass: the stronger model's second check (docs/contract.md). Absent or enabled: false = no second check, the endpoint answers 404."""
        s = self.raw.get("second_pass") or {}
        prompt = s.get("prompt", "assess_v2")
        return {"enabled": bool(s.get("enabled")), "model": str(s.get("model") or "claude-sonnet-5-5"), "effort": str(s.get("effort") or "low"),
                "prompt": prompt if prompt in ("assess_v1", "assess_v2") else "assess_v2", "on_shortlist": bool(s.get("on_shortlist", True)),
                "max_cvs": int(s.get("max_cvs") or 20), "label": str(s.get("label") or "Second check"),
                "max_tokens": int(s.get("max_tokens") or 8000), "roles": list(s.get("roles") or ["recruiter", "fde", "admin"]),
                "est_tokens_in": int(s.get("est_tokens_in") or self.ai.get("est_tokens_in", 1800)),
                "est_tokens_out": int(s.get("est_tokens_out") or self.ai.get("est_tokens_out", 700))}

    def est_second_pass_per_cv(self) -> float:
        """Dollars per cold second check: the price table x the tenant's token estimate, at the second-check model."""
        from ats_core.prices import cost_usd

        s = self.second_pass
        return cost_usd(s["model"], s["est_tokens_in"], s["est_tokens_out"])

    def est_cost_per_cv(self) -> float:
        """Dollars per cold CV: the shared price table x the tenant's measured average tokens. No price numbers in the yaml."""
        from ats_core.prices import cost_usd

        a = self.ai
        return cost_usd(self.model, int(a.get("est_tokens_in", 1800)), int(a.get("est_tokens_out", 700)))

    def _ui(self) -> dict:
        """ui block for the browser. ui.sibling ({name, url}: the other demo deployment) takes its url from ATS_SIBLING_URL when set."""
        ui = dict(self.raw.get("ui") or {})
        url = os.environ.get("ATS_SIBLING_URL")
        if url and isinstance(ui.get("sibling"), dict):
            ui["sibling"] = {**ui["sibling"], "url": url}
        return ui

    def public(self) -> dict:
        """Tenant UI config for the browser. No secrets."""
        return {
            "theme": self.theme,
            "tenant_mode": self.raw.get("tenant_mode"),
            "ui": self._ui(),
            "cost": self.cost,
            "roles": self.roles,
            "role_labels": self.role_labels,
            "guest": self.guest,
            "permissions": self.raw.get("permissions") or {},
            "adapters": self.adapters,
            "intake": {"enabled": self.intake["enabled"], "source_label": self.intake["source_label"]},
            "job_source": {"name": (self.raw.get("job_source") or {}).get("name")} if self.raw.get("job_source") else None,
        } | ({"second_pass": {k: self.second_pass[k] for k in ("enabled", "model", "label", "max_cvs", "on_shortlist")}
               | {"est_per_cv_usd": round(self.est_second_pass_per_cv(), 6)}} if self.raw.get("second_pass") else {})


def tenant_dir() -> Path:
    return Path(os.environ.get("ATS_TENANT_DIR") or ROOT / "tenants")


def load_tenant(name: str | None = None) -> Tenant:
    name = name or os.environ.get("ATS_TENANT")
    if not name:
        raise RuntimeError("ATS_TENANT is not set")
    path = tenant_dir() / f"{name}.yaml"
    if not path.exists():
        raise RuntimeError(f"tenant config missing: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Tenant(name=name, raw=raw)


def automated_ai() -> bool:
    """ATS_AUTOMATED_AI (default on). Off on the live node: no code path calls the AI provider unless a human action in that request did."""
    return os.environ.get("ATS_AUTOMATED_AI", "on").strip().lower() not in ("off", "0", "false", "no")


def fixtures_dir() -> Path:
    return Path(os.environ.get("FIXTURES_DIR") or ROOT / "fixtures")


def migrations_dir() -> Path:
    return Path(os.environ.get("MIGRATIONS_DIR") or ROOT / "db" / "migrations")
