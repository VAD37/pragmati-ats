# Decisions

One line each: date, decision, why, how to undo. Newest last.

- 14 Dec: New private repo `VAD37/pragmati-ats`, code reimplemented; old repo reference only. Why: HANDOVER.md. Undo: n/a.
- 14 Dec: Default stack kept (FastAPI, Postgres 16, React+Vite+TS). Why: handover default, worked before. Undo: n/a.
- 14 Dec: Deploy node rpi5 (via vadpc), compose project `ats`; the old `pragmati` stack is stopped (`down`, volumes kept) at cutover so the shared tunnel connector does not split traffic. Why: repo CLAUDE.md names rpi5 as main demo node; tunnel token is shared. Undo: `docker compose -p ats down` then `docker compose -p pragmati up -d` on rpi5.
- 14 Dec: Reuse tunnel `pragmati-demo` and add DNS `ats-carbon.vad37.com`, `ats-silico.vad37.com`. Why: DNS token cannot create tunnels; ingress already routes all hosts to `proxy:80`. Undo: delete the two CNAMEs.
- 14 Dec: No Redis broker; runs are processed by an in-process async worker per API with a concurrency limit. Why: two small deployments on a 4 GB Pi; fewer moving parts before freeze. Undo: add a queue behind the run service.
- 14 Dec: No Grafana; the Inspector drawer is the telemetry surface. Why: lessons.md (cold-start pain on the Pi); judges see the Inspector. Undo: add a read-only dashboard later.
- 14 Dec: Mock sign-in picks a role; default role `fde` (recruiter rights plus Inspector). Why: demo has no login screen; presenter needs Inspector. Undo: change `default_role` in tenant config.
- 14 Dec: Silver labels cover 98 of 250 CVs at handoff; the benchmark runs on what is labelled. Why: labelling was not finished. Undo: rerun the report once more labels exist.
