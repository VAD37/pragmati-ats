"""Every event name and the metric it feeds. Unknown names are rejected."""

REGISTRY: dict[str, str | None] = {
    "cvs.uploaded": "time_to_shortlist",
    "file.triaged": None,
    "run.started": "cost_per_run",
    "run.finished": "cost_per_run",
    "ai.call": "cost_per_eval_cached",
    "extraction.cached": "cache_hit_rate",
    "pii.masked": "guardrail_catch_rate",
    "cv.instruction_flagged": "guardrail_catch_rate",
    "guardrail.shown": "guardrail_catch_rate",
    "ai.fallback": None,
    "ai.off": None,
    "ai.on": None,
    "fault.set": None,
    "budget.held": "cost_per_run",
    "band.viewed": None,
    "list.filtered": "cost_per_eval_cached",
    "cv.opened": "override_rate",
    "reason.opened": None,
    "span.opened": None,
    "ai_input.opened": None,
    "band.overridden": "override_rate",
    "shortlist.added": None,
    "identity.hidden": None,
    "guest.link_sent": "time_to_shortlist",
    "guest.opened": None,
    "guest.answered": None,
    "link.revoked": None,
    "inspector.toggled": None,
    "core.viewed": None,
    "outbox.sent": None,
    "outbox.retry": None,
    "pod.lock_warned": None,
    "demo.reset": None,
    "error.shown": None,
    "rating.given": "satisfaction",
}


class UnknownEvent(ValueError):
    pass
