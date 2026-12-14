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
P = []
y = 0
P.append(row("Event log (newest first, ICT)", y)); y += 1
P.append(panel("Event log", "table", 0, y, 24, 12,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", level AS "Level", summary AS "What happened",
  CASE WHEN cost_usd IS NULL THEN '' WHEN name IN ('extraction.cached','list.filtered') OR (name='ai.call' AND cost_usd=0) THEN '$0.00 (cached)'
  WHEN name='ai.fallback' THEN '$0.00 (no AI)' ELSE '$' || to_char(cost_usd, 'FM990.0000') END AS "Cost", COALESCE(metric, '') AS "Metric", COALESCE(run_id::text, '') AS "Run"
FROM events WHERE {TF} AND ('${{level:csv}}' = '' OR level = ANY(string_to_array('${{level:csv}}', ','))) ORDER BY ts DESC, id DESC LIMIT 500""",
  desc="One row per app event. Same sentences as the Inspector drawer.",
  opts={"showHeader": True, "cellHeight": "sm"},
  overrides=[ov("Cost", **{"custom.width": 120, "custom.align": "right"}), ov("Time (ICT)", **{"custom.width": 150}), ov("Run", **{"custom.width": 60}),
             ov("Metric", **{"custom.width": 150}), ov("Level", **{"custom.width": 70, "custom.cellOptions": {"type": "color-text"}, "mappings": LVL["value"]}),
             ov("What happened", **{"custom.width": 700})])); y += 12
P.append(row("Runs and cost", y)); y += 1
P.append(panel("Runs", "table", 0, y, 14, 9,
  f"""SELECT r.id AS "Run", to_char(r.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI') AS "Started (ICT)", r.job_id AS "Job", r.status AS "Status",
  r.total AS "CVs", COALESCE(a.hits,0) AS "Cache hits", COALESCE(a.calls,0) AS "AI calls", r.cost_usd::float AS "Cost ($)",
  COALESCE(round(extract(epoch FROM (r.finished_at - r.created_at))::numeric,1)::float, 0) AS "Duration (s)"
FROM runs r LEFT JOIN (SELECT run_id, count(*) FILTER (WHERE NOT cache_hit) AS calls, count(*) FILTER (WHERE cache_hit) AS hits FROM ai_calls GROUP BY run_id) a ON a.run_id = r.id
WHERE r.created_at BETWEEN $__timeFrom() AND $__timeTo() ORDER BY r.id DESC LIMIT 100""",
  overrides=[ov("Cost ($)", unit="currencyUSD", decimals=4)]))
P.append(panel("Cost per run over time", "timeseries", 14, y, 10, 9,
  f"""SELECT created_at AS time, cost_usd::float AS "Run cost ($)" FROM runs WHERE $__timeFilter(created_at) AND status <> 'queued' ORDER BY 1""",
  fmt="time_series", unit="currencyUSD", extra={"decimals": 4, "custom": {"drawStyle": "bars", "fillOpacity": 60}})); y += 9
P.append(row("AI calls and spend", y)); y += 1
P.append(stat("AI spend (selected range)", 0, y, f"SELECT COALESCE(sum(cost_usd),0)::float AS \"Spend\" FROM ai_calls WHERE {TF}", unit="currencyUSD", decimals=4, w=4))
P.append(panel("Spend vs budget cap", "bargauge", 4, y, 8, 4,
  "SELECT COALESCE(sum(cost_usd),0)::float / NULLIF(${budget},0) * 100 AS \"All-time spend as % of cap ($${budget})\" FROM ai_calls",
  unit="percent", desc="Budget cap is the dashboard variable `budget` (AI_BUDGET_USD of the deployment, default 5).",
  thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 60}, {"color": "red", "value": 100}],
  extra={"min": 0, "max": 100}, opts={"displayMode": "gradient", "reduceOptions": {"calcs": ["lastNotNull"]}}))
P.append(stat("AI calls vs cache hits", 12, y, f"SELECT count(*) FILTER (WHERE NOT cache_hit) AS \"Calls\", count(*) FILTER (WHERE cache_hit) AS \"Cache hits\" FROM ai_calls WHERE {TF}", w=6))
P.append(stat("Avg latency per call", 18, y, f"SELECT COALESCE(avg(latency_ms) FILTER (WHERE NOT cache_hit),0)::float AS \"ms\" FROM ai_calls WHERE {TF}", unit="ms", w=6)); y += 4
P.append(panel("AI calls", "table", 0, y, 24, 9,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", COALESCE(run_id::text,'') AS "Run", COALESCE(model,'rules') AS "Model",
  tokens_in AS "Tokens in", tokens_out AS "Tokens out", cost_usd::float AS "Cost ($)", latency_ms AS "Latency (ms)",
  CASE WHEN cache_hit THEN 'cache hit' ELSE 'live call' END AS "Cache", COALESCE(fallback_reason,'') AS "Fallback"
FROM ai_calls WHERE {TF} ORDER BY ts DESC, id DESC LIMIT 300""",
  overrides=[ov("Cost ($)", unit="currencyUSD", decimals=4)])); y += 9
P.append(row("Metrics (framework in the title)", y)); y += 1
P.append(stat("time_to_shortlist (E-E-S efficiency, HEART task success)", 0, y,
  """WITH u AS (SELECT props->>'job_id' j, min(ts) t FROM events WHERE name='cvs.uploaded' GROUP BY 1),
g AS (SELECT e.props->>'job_id' j, min(e.ts) t FROM events e WHERE e.name='guest.link_sent' GROUP BY 1)
SELECT COALESCE(avg(extract(epoch FROM g.t - u.t)),0)::float AS "seconds, upload to guest link" FROM u JOIN g USING (j) WHERE g.t > u.t""", unit="s", decimals=0, w=5,
  desc="Average per job: first cvs.uploaded to first guest.link_sent."))
P.append(stat("cache_hit_rate (E-E-S efficiency, cost ladder)", 5, y, f"SELECT COALESCE(avg(cache_hit::int),0)::float AS \"hit rate\" FROM ai_calls WHERE {TF}", unit="percentunit", decimals=0, w=5,
  desc="Cached extractions over all extractions."))
P.append(stat("cost_per_run (cost ladder)", 10, y, f"SELECT COALESCE(avg(cost_usd),0)::float AS \"avg $/run\" FROM runs WHERE status NOT IN ('queued') AND created_at BETWEEN $__timeFrom() AND $__timeTo()", unit="currencyUSD", decimals=4, w=5,
  desc="Summed AI call cost per run, averaged."))
P.append(stat("guardrail_catch_rate (E-E-S effectiveness)", 15, y,
  f"""SELECT COALESCE((SELECT count(*) FROM events WHERE name='guardrail.shown' AND {TF})::float
  / NULLIF((SELECT count(DISTINCT cv_id) FROM events WHERE name IN ('pii.masked','cv.instruction_flagged') AND {TF}),0), 0) AS "shown / cases caught" """, unit="percentunit", decimals=0, w=5,
  desc="guardrail.shown over CVs where PII was masked or an instruction was flagged. The seeded-case denominator is measured by the eval scripts."))
P.append(stat("override_rate (HEART happiness, trust)", 20, y,
  f"""SELECT COALESCE((SELECT count(*) FROM events WHERE name='band.overridden' AND {TF})::float / NULLIF((SELECT count(*) FROM events WHERE name='cv.opened' AND {TF}),0), 0) AS "overrides / CVs opened" """, unit="percentunit", decimals=1, w=4)); y += 4
P.append(panel("Cost per evaluation vs ladder ($0.08) and Deal Desk gate ($0.12)", "stat", 0, y, 8, 5,
  f"SELECT COALESCE(sum(cost_usd)/NULLIF(count(*),0),0)::float AS \"$ per CV, cached ones included\" FROM ai_calls WHERE {TF}", unit="currencyUSD",
  desc="Total AI cost over all CV evaluations, cache hits counted at $0. Green under $0.08, amber to $0.12, red above.",
  thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 0.08}, {"color": "red", "value": 0.12}],
  extra={"decimals": 4}, opts={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}))
P.append(panel("Cost per evaluation over time vs gates", "timeseries", 8, y, 16, 5,
  f"""SELECT date_trunc('hour', ts) AS time, (sum(cost_usd)/NULLIF(count(*),0))::float AS "$ per CV",
  0.08::float AS "ladder 0.08", 0.12::float AS "Deal Desk gate 0.12" FROM ai_calls WHERE {TF} GROUP BY 1 ORDER BY 1""",
  fmt="time_series", unit="currencyUSD", extra={"decimals": 4},
  overrides=[ov("ladder 0.08", **{"custom.lineStyle": {"fill": "dash", "dash": [8, 8]}, "color": {"mode": "fixed", "fixedColor": "orange"}}),
             ov("Deal Desk gate 0.12", **{"custom.lineStyle": {"fill": "dash", "dash": [8, 8]}, "color": {"mode": "fixed", "fixedColor": "red"}})])); y += 5
P.append(row("Guardrails", y)); y += 1
P.append(stat("PII details masked", 0, y, f"SELECT COALESCE(sum(v::int),0)::float AS \"details\" FROM events e, LATERAL jsonb_each_text(COALESCE(e.props->'counts','{{}}')) AS c(k,v) WHERE e.name='pii.masked' AND {TF}", decimals=0, w=4))
P.append(stat("Injection flags", 4, y, f"SELECT count(*)::float AS \"CVs flagged\" FROM events WHERE name='cv.instruction_flagged' AND {TF}", decimals=0, w=4))
P.append(stat("AI fallbacks to rules", 8, y, f"SELECT count(*)::float AS \"fallbacks\" FROM events WHERE name='ai.fallback' AND {TF}", decimals=0, w=4,
  steps=[{"color": "green", "value": None}, {"color": "orange", "value": 1}]))
P.append(stat("Kill switch changes", 12, y, f"SELECT count(*)::float AS \"on/off changes\" FROM events WHERE name IN ('ai.off','ai.on') AND {TF}", decimals=0, w=4))
P.append(stat("Budget holds", 16, y, f"SELECT count(*)::float AS \"holds\" FROM events WHERE name='budget.held' AND {TF}", decimals=0, w=4,
  steps=[{"color": "green", "value": None}, {"color": "red", "value": 1}]))
P.append(stat("Faults injected", 20, y, f"SELECT count(*)::float AS \"faults\" FROM events WHERE name='fault.set' AND {TF}", decimals=0, w=4)); y += 4
P.append(panel("Guardrail and kill switch events", "table", 0, y, 24, 8,
  f"""SELECT to_char(ts AT TIME ZONE 'Asia/Ho_Chi_Minh', 'DD Mon HH24:MI:SS') AS "Time (ICT)", level AS "Level", summary AS "What happened", COALESCE(run_id::text,'') AS "Run"
FROM events WHERE {TF} AND name IN ('pii.masked','cv.instruction_flagged','guardrail.shown','ai.fallback','ai.off','ai.on','fault.set','budget.held') ORDER BY ts DESC, id DESC LIMIT 200""",
  overrides=[ov("What happened", **{"custom.width": 700})]))

dash = {"uid": "ats-telemetry", "title": "ATS telemetry", "tags": ["ats"], "timezone": "Asia/Ho_Chi_Minh", "schemaVersion": 39, "version": 1,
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
