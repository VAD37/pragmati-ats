"""Regenerates deploy/telemetry/dashboards/ats.json. Run: python deploy/telemetry/build_dashboard.py"""
import json, pathlib

DS = {"type": "postgres", "uid": "${tenant}"}
_id = [0]
def panel(title, kind, x, y, w, h, sql, fmt="table", unit=None, desc="", thresholds=None, extra=None, opts=None, overrides=None):
    _id[0] += 1
    d = {"id": _id[0], "title": title, "type": kind, "description": desc, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": [{"refId": "A", "datasource": DS, "format": fmt, "rawQuery": True, "editorMode": "code", "rawSql": sql}],
         "fieldConfig": {"defaults": {}, "overrides": overrides or []}, "options": opts or {}}
    if unit: d["fieldConfig"]["defaults"]["unit"] = unit
    if thresholds: d["fieldConfig"]["defaults"]["thresholds"] = {"mode": "absolute", "steps": thresholds}
    if extra: d["fieldConfig"]["defaults"].update(extra)
    return d
def row(title, y):
    _id[0] += 1
    return {"id": _id[0], "type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []}
G, A, R = [{"color": "green", "value": None}], None, None
def stat(title, x, y, sql, unit=None, desc="", steps=None, decimals=None, w=4):
    return panel(title, "stat", x, y, w, 4, sql, unit=unit, desc=desc, thresholds=steps or [{"color": "blue", "value": None}],
                 extra={"decimals": decimals} if decimals is not None else None,
                 opts={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"], "values": False}})
def ov(name, **props):
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": k, "value": v} for k, v in props.items()]}

TF = "$__timeFilter(ts)"
LVL = {"id": "mappings", "value": [{"type": "value", "options": {"info": {"text": "info", "color": "blue"}, "cost": {"text": "cost", "color": "green"}, "warn": {"text": "warn", "color": "orange"}, "guard": {"text": "guard", "color": "purple"}}}]}
# Long text (sentences, reasons): wrap in the cell and allow cell inspect (eye icon -> full value). Grafana 11.3: cellOptions.wrapText + custom.inspect.
WRAP = {"custom.cellOptions": {"type": "auto", "wrapText": True}, "custom.inspect": True}
def longtext(name, width=None):
    return ov(name, **WRAP, **({"custom.width": width} if width else {}))
TBL = {"showHeader": True, "cellHeight": "sm"}
BILLED = "billed"  # ai_calls.billed (migration 117): provider in ('anthropic','unrecorded') AND NOT cache_hit AND (cost_usd>0 OR tokens>0). Mock rows are never billed.
GATES = [{"color": "green", "value": None}, {"color": "orange", "value": 0.08}, {"color": "red", "value": 0.12}]
MONTH = "(date_trunc('month', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') AT TIME ZONE 'Asia/Ho_Chi_Minh')"
P = []
y = 0

# ---- 1. Real AI spend: what the provider billed --------------------------------------------------------------------------
P.append(row("Real AI spend (calls the provider billed; cache hits, mock and keyword rules excluded)", y)); y += 1
P.append(stat("Real spend, range", 0, y, f"SELECT COALESCE(sum(cost_usd),0)::float AS \"billed $\" FROM tv_ai_calls WHERE {BILLED} AND {TF}",
  unit="currencyUSD", decimals=4, steps=[{"color": "green", "value": None}],
  desc="Sum of cost_usd over billed calls in the time range: the call reached the AI provider (provider = anthropic, or a pre-117 priced row), was not a cache hit, and used tokens. Mock calls are never counted."))
P.append(stat("Real spend, all time", 4, y, f"SELECT COALESCE(sum(cost_usd),0)::float AS \"billed $\" FROM tv_ai_calls WHERE {BILLED}",
  unit="currencyUSD", decimals=4, steps=[{"color": "green", "value": None}], desc="Same as the left tile, over all rows this deployment has stored."))
P.append(panel("Allowance this month", "gauge", 8, y, 4, 4,
  f"SELECT COALESCE(sum(cost_usd) FILTER (WHERE NOT credited),0)::float AS \"used this ICT month\" FROM tv_ai_calls WHERE ts >= {MONTH}",
  unit="currencyUSD", desc="What the hard stop counts (ICT calendar month, credited re-scores left out). Max is the `AI budget cap` variable (AI_BUDGET_USD). In mock mode the app also counts mock prices here, so it can exceed real spend.",
  thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": "${budget}"}],
  extra={"min": 0, "max": "${budget}", "decimals": 2}, opts={"reduceOptions": {"calcs": ["lastNotNull"]}, "showThresholdMarkers": True}))
P.append(stat("Left this month", 12, y, f"SELECT (${{budget}} - COALESCE(sum(cost_usd) FILTER (WHERE NOT credited),0))::float AS \"$ left\" FROM tv_ai_calls WHERE ts >= {MONTH}",
  unit="currencyUSD", decimals=2, w=3, steps=[{"color": "red", "value": None}, {"color": "orange", "value": 0.5}, {"color": "green", "value": 1}],
  desc="Cap minus what the hard stop counts this month. At $0 new CVs use keyword rules."))
P.append(stat("Billed calls", 15, y, f"SELECT count(*)::float AS \"calls\" FROM tv_ai_calls WHERE {BILLED} AND {TF}", decimals=0, w=3))
P.append(stat("Tokens in / out", 18, y, f"SELECT COALESCE(sum(tokens_in),0)::float AS \"in\", COALESCE(sum(tokens_out),0)::float AS \"out\" FROM tv_ai_calls WHERE {BILLED} AND {TF}",
  unit="short", decimals=0, w=3))
P.append(stat("$ per billed call", 21, y, f"SELECT COALESCE(avg(cost_usd),0)::float AS \"$ per call\" FROM tv_ai_calls WHERE {BILLED} AND {TF}",
  unit="currencyUSD", decimals=5, w=3)); y += 4
P.append(panel("Real spend over time, by purpose", "timeseries", 0, y, 12, 8,
  f"""SELECT $__timeGroupAlias(ts, '1h'), COALESCE(purpose,'other') AS metric, sum(cost_usd)::float AS value
FROM tv_ai_calls WHERE {BILLED} AND {TF} GROUP BY 1, 2 ORDER BY 1""",
  fmt="time_series", unit="currencyUSD", desc="Billed $ per hour, stacked by why the call was made: first-pass scoring, second check, job draft, pool ranking, re-score, other.",
  extra={"decimals": 4, "custom": {"drawStyle": "bars", "fillOpacity": 70, "stacking": {"mode": "normal", "group": "A"}, "lineWidth": 1}},
  opts={"legend": {"displayMode": "table", "placement": "right", "calcs": ["sum"]}, "tooltip": {"mode": "multi", "sort": "desc"}}))
P.append(panel("Real spend by model and purpose", "table", 12, y, 12, 8,
  f"""SELECT COALESCE(model,'(none)') AS "Model", COALESCE(purpose,'other') AS "Purpose", count(*) AS "Billed calls", sum(cost_usd)::float AS "Spend ($)", avg(cost_usd)::float AS "$ per call"
FROM tv_ai_calls WHERE {BILLED} AND {TF} GROUP BY 1, 2 ORDER BY 4 DESC""",
  opts={**TBL, "footer": {"show": True, "reducer": ["sum"], "fields": ["Billed calls", "Spend ($)"]}},
  overrides=[ov("Spend ($)", unit="currencyUSD", decimals=4), ov("$ per call", unit="currencyUSD", decimals=5), ov("Model", **{"custom.width": 150})])); y += 8
P.append(panel("Real $ per run", "stat", 0, y, 5, 4,
  f"""SELECT COALESCE(avg(c),0)::float AS "avg billed $ per run" FROM (SELECT r.id, COALESCE(sum(a.cost_usd) FILTER (WHERE a.{BILLED}),0) AS c
  FROM tv_runs r LEFT JOIN tv_ai_calls a ON a.run_id = r.id WHERE r.status <> 'queued' AND r.created_at BETWEEN $__timeFrom() AND $__timeTo() GROUP BY r.id) x""",
  unit="currencyUSD", desc="Billed $ per scoring run in the range, averaged (runs fully served from stored facts count $0).", extra={"decimals": 4},
  opts={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}, thresholds=[{"color": "blue", "value": None}]))
P.append(panel("Real $ per scored CV (gates 0.08 / 0.12)", "stat", 5, y, 7, 4,
  f"""SELECT COALESCE(sum(cost_usd) FILTER (WHERE {BILLED}) / NULLIF(count(*),0),0)::float AS "billed $ per CV scored" FROM tv_ai_calls
WHERE {TF} AND purpose IN ('first-pass scoring','pool ranking','re-score')""",
  unit="currencyUSD", desc="Billed scoring $ over every CV scored (cache hits and keyword scores count as $0 CVs). Green under the $0.08 ladder, amber to the $0.12 Deal Desk gate.",
  thresholds=GATES, extra={"decimals": 4}, opts={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}))
P.append(panel("Real $ per AI read", "stat", 12, y, 5, 4,
  f"""SELECT COALESCE(avg(cost_usd),0)::float AS "billed $ per AI read" FROM tv_ai_calls WHERE {BILLED} AND {TF} AND purpose IN ('first-pass scoring','pool ranking','re-score')""",
  unit="currencyUSD", desc="Cold CV cost: only scoring calls the provider billed.", thresholds=GATES, extra={"decimals": 5},
  opts={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}))
P.append(stat("$ not spent (stored facts)", 17, y,
  f"""SELECT (count(*) FILTER (WHERE cache_hit) * COALESCE(
  (SELECT avg(cost_usd) FROM tv_ai_calls WHERE {BILLED} AND purpose IN ('first-pass scoring','pool ranking','re-score')),
  (SELECT avg(cost_usd) FROM tv_ai_calls WHERE NOT cache_hit AND cost_usd > 0 AND purpose IN ('first-pass scoring','pool ranking','re-score')), 0))::float AS "avoided $ (estimate)"
FROM tv_ai_calls WHERE {TF}""", unit="currencyUSD", decimals=4, w=4, steps=[{"color": "text", "value": None}],
  desc="Cache hits in the range times the average billed cost of a scoring call (the price-table cost when nothing was billed yet). Money avoided, not money spent."))
P.append(stat("Unrecorded $", 21, y,
  "SELECT COALESCE(sum(cost_usd),0)::float AS \"$\" FROM tv_ai_calls WHERE billed AND provider = 'unrecorded'", unit="currencyUSD", decimals=4, w=3,
  steps=[{"color": "text", "value": None}], desc="Part of real spend from rows stored before the app recorded which client made the call (migration 117 backfill: priced, not a cache hit). On a node that always ran ATS_AI=anthropic these were real calls.")); y += 4

# ---- 2. Event log ---------------------------------------------------------------------------------------------------------
P.append(row("Event log (newest first, ICT)", y)); y += 1
P.append(panel("Event log", "table", 0, y, 24, 12,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", level AS "Level", summary AS "What happened",
  CASE WHEN cost_usd IS NULL THEN '' WHEN name IN ('extraction.cached','list.filtered') OR (name='ai.call' AND cost_usd=0) THEN '$0.00 (cached)'
  WHEN name='ai.fallback' THEN '$0.00 (no AI)' ELSE '$' || to_char(cost_usd, 'FM990.0000') END AS "Cost", name AS "Event", COALESCE(metric, '') AS "Metric", COALESCE(run_id::text, '') AS "Run"
FROM tv_events WHERE {TF} AND ('${{level:csv}}' = '' OR level = ANY(string_to_array('${{level:csv}}', ','))) ORDER BY ts DESC, id DESC LIMIT 500""",
  desc="One row per app event. Same sentences as the Inspector drawer. Long sentences wrap; click a cell's eye icon to read the whole value.",
  opts=TBL,
  overrides=[ov("Cost", **{"custom.width": 120, "custom.align": "right"}), ov("Time (ICT)", **{"custom.width": 140}), ov("Run", **{"custom.width": 55}),
             ov("Event", **{"custom.width": 190}), ov("Metric", **{"custom.width": 170}),
             ov("Level", **{"custom.width": 70, "custom.cellOptions": {"type": "color-text"}, "mappings": LVL["value"]}),
             longtext("What happened")])); y += 12

# ---- 3. Runs ----------------------------------------------------------------------------------------------------------------
P.append(row("Runs and cost", y)); y += 1
P.append(panel("Runs", "table", 0, y, 14, 9,
  f"""SELECT r.id AS "Run", to_char(r.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI') AS "Started (ICT)", r.job_id AS "Job", r.kind AS "Kind", r.status AS "Status",
  r.total AS "CVs", COALESCE(a.billed,0) AS "Billed calls", COALESCE(a.hits,0) AS "Cache hits", COALESCE(a.real,0)::float AS "Real cost ($)", r.cost_usd::float AS "Reported cost ($)",
  COALESCE(round(extract(epoch FROM (r.finished_at - r.created_at))::numeric,1)::float, 0) AS "Duration (s)"
FROM tv_runs r LEFT JOIN (SELECT run_id, count(*) FILTER (WHERE billed) AS billed, count(*) FILTER (WHERE cache_hit) AS hits,
  sum(cost_usd) FILTER (WHERE billed) AS real FROM tv_ai_calls GROUP BY run_id) a ON a.run_id = r.id
WHERE r.created_at BETWEEN $__timeFrom() AND $__timeTo() ORDER BY r.id DESC LIMIT 100""",
  desc="Real cost = billed calls only. Reported cost = runs.cost_usd as the app summed it (includes mock prices in mock mode).",
  opts=TBL, overrides=[ov("Real cost ($)", unit="currencyUSD", decimals=4), ov("Reported cost ($)", unit="currencyUSD", decimals=4), ov("Run", **{"custom.width": 55})]))
P.append(panel("Real cost per run over time", "timeseries", 14, y, 10, 9,
  f"""SELECT r.created_at AS time, COALESCE(sum(a.cost_usd) FILTER (WHERE a.billed),0)::float AS "Billed $ per run"
FROM tv_runs r LEFT JOIN tv_ai_calls a ON a.run_id = r.id WHERE $__timeFilter(r.created_at) AND r.status <> 'queued' GROUP BY r.id, r.created_at ORDER BY 1""",
  fmt="time_series", unit="currencyUSD", extra={"decimals": 4, "custom": {"drawStyle": "bars", "fillOpacity": 60}})); y += 9

# ---- 4. AI calls ------------------------------------------------------------------------------------------------------------
P.append(row("AI calls (every row; Billed = yes is real spend)", y)); y += 1
P.append(panel("AI calls", "table", 0, y, 24, 10,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", COALESCE(run_id::text,'') AS "Run", COALESCE(purpose,'other') AS "Purpose",
  COALESCE(model,'rules') AS "Model", COALESCE(provider,'not recorded') AS "Provider", CASE WHEN billed THEN 'yes' ELSE 'no' END AS "Billed",
  tokens_in AS "Tokens in", tokens_out AS "Tokens out", cost_usd::float AS "Cost ($)", latency_ms AS "Latency (ms)",
  CASE WHEN cache_hit THEN 'stored facts' WHEN screened_by = 'rules_only' THEN 'keyword rules' ELSE 'live call' END AS "Served by", COALESCE(fallback_reason,'') AS "Fallback reason"
FROM tv_ai_calls WHERE {TF} ORDER BY ts DESC, id DESC LIMIT 300""",
  desc="Cost ($) is what the app priced the call at; only rows with Billed = yes were charged by the provider.",
  opts=TBL, overrides=[ov("Cost ($)", unit="currencyUSD", decimals=5, **{"custom.width": 95}), ov("Run", **{"custom.width": 55}), ov("Time (ICT)", **{"custom.width": 130}),
                       ov("Billed", **{"custom.width": 70, "custom.cellOptions": {"type": "color-text"},
                                       "mappings": [{"type": "value", "options": {"yes": {"color": "green", "text": "yes"}, "no": {"color": "text", "text": "no"}}}]}),
                       longtext("Fallback reason"), ov("Model", **{"custom.width": 150}), ov("Purpose", **{"custom.width": 140}),
                       ov("Provider", **{"custom.width": 95}), ov("Tokens in", **{"custom.width": 85}), ov("Tokens out", **{"custom.width": 85}),
                       ov("Latency (ms)", **{"custom.width": 95}), ov("Served by", **{"custom.width": 110})])); y += 10

# ---- 5. Reviewer flow and jobs -------------------------------------------------------------------------------------------------
P.append(row("Jobs and reviewer flow", y)); y += 1
P.append(stat("Jobs created", 0, y, f"SELECT count(*)::float AS \"jobs\" FROM tv_events WHERE name='job.created' AND {TF}", decimals=0, w=3))
P.append(stat("Job drafts (AI or keywords)", 3, y, f"SELECT count(*)::float AS \"drafts\" FROM tv_events WHERE name='job.drafted' AND {TF}", decimals=0, w=4))
P.append(stat("Pool rankings", 7, y, f"SELECT count(*)::float AS \"rankings\" FROM tv_events WHERE name='job.pool_scored' AND {TF}", decimals=0, w=3))
P.append(stat("Links delivered", 10, y, f"SELECT count(*)::float AS \"links\" FROM tv_events WHERE name='link.delivered' AND {TF}", decimals=0, w=3))
P.append(stat("Decisions logged", 13, y, f"SELECT count(*)::float AS \"decisions\" FROM tv_events WHERE name='decision.logged' AND {TF}", decimals=0, w=3))
P.append(stat("time_to_decision (HEART task success)", 16, y,
  f"""SELECT COALESCE(avg(extract(epoch FROM d.ts - l.ts)),0)::float AS "seconds, link sent to decision" FROM tv_events d
JOIN (SELECT shortlist_id, min(ts) AS ts FROM tv_events WHERE name='guest.link_sent' GROUP BY 1) l ON l.shortlist_id = d.shortlist_id AND d.ts >= l.ts
WHERE d.name='decision.logged' AND $__timeFilter(d.ts)""", unit="s", decimals=0, w=5,
  desc="Per shortlist: first guest.link_sent to decision.logged (every live reviewer answered). Same pairing as time_to_decision_s in /api/metrics."))
P.append(stat("Submittal moves", 21, y, f"SELECT count(*)::float AS \"moves\" FROM tv_events WHERE name='submittal.moved' AND {TF}", decimals=0, w=3)); y += 4
P.append(panel("Jobs and reviewer events", "table", 0, y, 24, 8,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", name AS "Event", summary AS "What happened", COALESCE(job_id,'') AS "Job"
FROM tv_events WHERE {TF} AND name IN ('job.drafted','job.created','job.pool_scored','intake.pulled','shortlist.added','guest.link_sent','link.delivered',
  'guest.opened','guest.answered','decision.logged','submittal.moved','link.revoked','identity.hidden','pod.lock_warned') ORDER BY ts DESC, id DESC LIMIT 200""",
  opts=TBL, overrides=[ov("Time (ICT)", **{"custom.width": 140}), ov("Event", **{"custom.width": 160}), ov("Job", **{"custom.width": 130}), longtext("What happened")])); y += 8

# ---- 6. Metrics -------------------------------------------------------------------------------------------------------------------
P.append(row("Metrics (framework in the title)", y)); y += 1
P.append(stat("time_to_shortlist (E-E-S efficiency, HEART task success)", 0, y,
  """WITH u AS (SELECT job_id j, min(ts) t FROM tv_events WHERE name IN ('job.created','cvs.uploaded','intake.pulled') GROUP BY 1),
g AS (SELECT e.job_id j, min(e.ts) t FROM tv_events e WHERE e.name='guest.link_sent' GROUP BY 1)
SELECT COALESCE(avg(extract(epoch FROM g.t - u.t)),0)::float AS "seconds, job or upload to guest link" FROM u JOIN g USING (j) WHERE g.t > u.t""", unit="s", decimals=0, w=6,
  desc="Average per job: first job.created, cvs.uploaded or intake.pulled to first guest.link_sent (as /api/metrics)."))
P.append(stat("guardrail_catch_rate (E-E-S effectiveness)", 6, y,
  f"""SELECT LEAST(1, COALESCE((SELECT count(*) FROM tv_events WHERE name='guardrail.shown' AND {TF})::float
  / NULLIF((SELECT count(DISTINCT cv_id) FROM tv_events WHERE name IN ('pii.masked','cv.instruction_flagged') AND {TF}),0), 0)) AS "shown / cases caught" """, unit="percentunit", decimals=0, w=6,
  desc="guardrail.shown over CVs where PII was masked or an instruction was flagged. The seeded-case denominator is measured by the eval scripts."))
P.append(stat("override_rate (HEART happiness, trust)", 12, y,
  f"""SELECT COALESCE((SELECT count(*) FROM tv_events WHERE name='band.overridden' AND {TF})::float / NULLIF((SELECT count(*) FROM tv_events WHERE name='cv.opened' AND {TF}),0), 0) AS "overrides / CVs opened" """, unit="percentunit", decimals=1, w=6))
P.append(stat("satisfaction (HEART happiness)", 18, y, f"SELECT count(*)::float AS \"ratings given\" FROM tv_events WHERE name='rating.given' AND {TF}", decimals=0, w=6,
  desc="rating.given events in the range; the scores are in the Event log sentences.")); y += 4
P.append(panel("Real cost per scored CV over time vs gates", "timeseries", 0, y, 24, 6,
  f"""SELECT date_trunc('hour', ts) AS time, (sum(cost_usd) FILTER (WHERE billed)/NULLIF(count(*),0))::float AS "billed $ per CV scored",
  0.08::float AS "ladder 0.08", 0.12::float AS "Deal Desk gate 0.12" FROM tv_ai_calls WHERE {TF} AND purpose IN ('first-pass scoring','pool ranking','re-score') GROUP BY 1 ORDER BY 1""",
  fmt="time_series", unit="currencyUSD", extra={"decimals": 4},
  overrides=[ov("ladder 0.08", **{"custom.lineStyle": {"fill": "dash", "dash": [8, 8]}, "color": {"mode": "fixed", "fixedColor": "orange"}}),
             ov("Deal Desk gate 0.12", **{"custom.lineStyle": {"fill": "dash", "dash": [8, 8]}, "color": {"mode": "fixed", "fixedColor": "red"}})])); y += 6

# ---- 7. Guardrails, kill switch, faults, fallback windows ----------------------------------------------------------------------------
P.append(row("Guardrails, kill switch, faults and fallback windows", y)); y += 1
G6 = [
  ("PII details masked", f"SELECT COALESCE(sum(pii_count),0)::float AS \"details\" FROM tv_events WHERE name='pii.masked' AND {TF}", None),
  ("Injection flags", f"SELECT count(*)::float AS \"CVs flagged\" FROM tv_events WHERE name='cv.instruction_flagged' AND {TF}", None),
  ("Possible manipulation", f"SELECT count(*)::float AS \"CVs\" FROM tv_events WHERE name IN ('cv.integrity_flagged','shortlist.check_failed') AND {TF}", None),
  ("AI fallbacks to rules", f"SELECT count(*)::float AS \"fallbacks\" FROM tv_events WHERE name='ai.fallback' AND {TF}", [{"color": "green", "value": None}, {"color": "orange", "value": 1}]),
  ("Fallback windows opened", f"SELECT count(*)::float AS \"windows\" FROM tv_events WHERE name IN ('incident.opened','ai.quota') AND {TF}", [{"color": "green", "value": None}, {"color": "orange", "value": 1}]),
  ("Kill switch changes", f"SELECT count(*)::float AS \"on/off changes\" FROM tv_events WHERE name IN ('ai.off','ai.on') AND {TF}", None),
  ("Faults injected", f"SELECT count(*)::float AS \"faults\" FROM tv_events WHERE name='fault.set' AND {TF}", None),
  ("Budget holds", f"SELECT count(*)::float AS \"holds\" FROM tv_events WHERE name='budget.held' AND {TF}", [{"color": "green", "value": None}, {"color": "red", "value": 1}]),
]
for i, (t, q, st) in enumerate(G6):
    P.append(stat(t, i * 3, y, q, decimals=0, w=3, steps=st))
y += 4
P.append(panel("Guardrail, kill switch, fault and fallback-window events", "table", 0, y, 24, 9,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", level AS "Level", name AS "Event", summary AS "What happened", COALESCE(run_id::text,'') AS "Run"
FROM tv_events WHERE {TF} AND name IN ('pii.masked','cv.instruction_flagged','guardrail.shown','ai.fallback','ai.quota','ai.off','ai.on','fault.set','budget.held','budget.warned',
  'incident.opened','incident.resolved','run.degraded','ai.rescored','link.rescored_note','shortlist.keyword_confirm','fixture.cache_stale','cv.integrity_flagged','cv.integrity_reviewed',
  'shortlist.check_failed','shortlist.check_passed','shortlist.sent_unchecked','second_pass.started','second_pass.finished','allowance.requested','allowance.approved','allowance.declined',
  'support.ticket_opened','support.ticket_updated','candidate.erased','error.shown','outbox.retry') ORDER BY ts DESC, id DESC LIMIT 200""",
  opts=TBL, overrides=[ov("Time (ICT)", **{"custom.width": 140}), ov("Run", **{"custom.width": 55}), ov("Event", **{"custom.width": 180}),
                       ov("Level", **{"custom.width": 70, "custom.cellOptions": {"type": "color-text"}, "mappings": LVL["value"]}), longtext("What happened")]))

dash = {"uid": "ats-telemetry", "title": "ATS telemetry", "tags": ["ats"], "timezone": "Asia/Ho_Chi_Minh", "schemaVersion": 39, "version": 2,
  "editable": False, "refresh": "30s", "time": {"from": "now-7d", "to": "now"}, "graphTooltip": 1,
  "templating": {"list": [
    {"name": "tenant", "label": "Tenant", "type": "datasource", "query": "grafana-postgresql-datasource", "pluginId": "postgres", "current": {"text": "carbon", "value": "carbon"}, "options": [], "includeAll": False, "refresh": 1},
    {"name": "budget", "label": "AI budget cap ($)", "type": "textbox", "query": "5", "current": {"text": "5", "value": "5"}, "options": [{"selected": True, "text": "5", "value": "5"}]},
    {"name": "level", "label": "Levels", "type": "custom", "multi": True, "includeAll": True, "allValue": "", "query": "info,cost,guard,warn",
     "current": {"text": ["All"], "value": ["$__all"]}, "options": []}]},
  "panels": P}
out = pathlib.Path(__file__).parent / "dashboards" / "ats.json"
out.write_text(json.dumps(dash, indent=1), encoding="utf-8")
print("wrote", out, len(P), "panels")
