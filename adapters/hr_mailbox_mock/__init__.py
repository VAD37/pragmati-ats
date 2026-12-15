"""Mock HR mailbox behind CvSourcePort (both tenants): CVs attached to mails sent to the recruiting inbox. Serves
fixtures/intake/<tenant>-mailbox.json; files are paths under fixtures/cvs/<tenant>/. No mail server is read."""
from __future__ import annotations

from adapters.agency_portal_mock import FixtureCvSource, label_of


def build(ctx: dict) -> dict:
    t = ctx["tenant"]
    return {"ports": {"CvSourcePorts": [FixtureCvSource(t, "mailbox", label_of(t, "mailbox", "HR mailbox (demo)"), "mailbox")]}}
