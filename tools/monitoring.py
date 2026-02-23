"""Monitoring tools — real Datadog API via datadog-api-client."""
from datetime import datetime, timedelta, timezone
from config.validator import validate

REQUIRES = ["tools.datadog.api_key", "tools.datadog.app_key"]

def _get_config():
    from config.loader import load_config
    cfg = load_config()
    dd = cfg.get("tools", {}).get("datadog", {})
    from datadog_api_client import Configuration
    config = Configuration()
    config.api_key["apiKeyAuth"] = dd.get("api_key", "")
    config.api_key["appKeyAuth"] = dd.get("app_key", "")
    config.server_variables["site"] = dd.get("site", "datadoghq.com")
    return config

SCHEMAS = [
    {"name": "fetch_error_logs", "description": "Fetch recent error logs from Datadog for a service.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}, "environment": {"type": "string"}, "minutes": {"type": "integer"}, "filter_query": {"type": "string"}}, "required": ["service", "environment"]}},
    {"name": "get_error_rate", "description": "Get error rate time series from Datadog metrics.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}, "environment": {"type": "string"}, "minutes": {"type": "integer"}}, "required": ["service", "environment"]}},
    {"name": "get_alerts", "description": "Get active Datadog monitor alerts.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"environment": {"type": "string"}, "severity": {"type": "string"}}, "required": ["environment"]}},
    {"name": "get_latency_percentiles", "description": "Get p50/p95/p99 latency from Datadog APM.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"service": {"type": "string"}, "environment": {"type": "string"}, "minutes": {"type": "integer"}}, "required": ["service", "environment"]}},
]

def execute_fetch_error_logs(service: str, environment: str, minutes: int = 60, filter_query: str = "") -> str:
    try:
        validate(REQUIRES, "monitoring (Datadog)")
        cfg = _get_config()
        from datadog_api_client import ApiClient
        from datadog_api_client.v2.api.logs_api import LogsApi
        from datadog_api_client.v2.model.logs_list_request import LogsListRequest
        from datadog_api_client.v2.model.logs_list_request_page import LogsListRequestPage
        from datadog_api_client.v2.model.logs_query_filter import LogsQueryFilter
        from datadog_api_client.v2.model.logs_sort import LogsSort

        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=minutes)
        query = f"service:{service} env:{environment} status:error"
        if filter_query:
            query += f" {filter_query}"

        with ApiClient(cfg) as api_client:
            api = LogsApi(api_client)
            body = LogsListRequest(
                filter=LogsQueryFilter(query=query, _from=start.isoformat(), to=now.isoformat()),
                sort=LogsSort.TIMESTAMP_DESCENDING,
                page=LogsListRequestPage(limit=100),
            )
            resp = api.list_logs(body=body)

        logs = resp.data or []
        if not logs:
            return f"No error logs found for {service} ({environment}) in last {minutes} minutes."

        lines = [f"Error logs for {service} ({environment}) — last {minutes}min ({len(logs)} entries):\n"]
        for log in logs[:50]:
            attrs = log.attributes or {}
            ts = str(attrs.get("timestamp", "?"))[:19]
            msg = str(attrs.get("message", ""))[:200]
            host = str(attrs.get("host", "?"))
            lines.append(f"  [{ts}] {host}")
            lines.append(f"    {msg}")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_get_error_rate(service: str, environment: str, minutes: int = 60) -> str:
    try:
        validate(REQUIRES, "monitoring (Datadog)")
        cfg = _get_config()
        from datadog_api_client import ApiClient
        from datadog_api_client.v1.api.metrics_api import MetricsApi

        now = int(datetime.now(timezone.utc).timestamp())
        start = now - (minutes * 60)
        query = f"avg:trace.web.request.errors{{service:{service},env:{environment}}}.as_rate()"

        with ApiClient(cfg) as api_client:
            api = MetricsApi(api_client)
            resp = api.query_metrics(start=start, end=now, query=query)

        series = resp.series or []
        if not series:
            return f"No error rate data for {service} ({environment}) in last {minutes} minutes."

        lines = [f"Error rate for {service} ({environment}) — last {minutes}min:\n"]
        for s in series:
            pointlist = s.pointlist or []
            for ts, val in pointlist[-12:]:
                t = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime("%H:%M")
                rate = val * 100 if val else 0
                bar = "█" * int(rate * 5) + "░" * max(0, 20 - int(rate * 5))
                lines.append(f"  {t}  {bar}  {rate:.2f}%")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_get_alerts(environment: str, severity: str = "") -> str:
    try:
        validate(REQUIRES, "monitoring (Datadog)")
        cfg = _get_config()
        from datadog_api_client import ApiClient
        from datadog_api_client.v1.api.monitors_api import MonitorsApi

        with ApiClient(cfg) as api_client:
            api = MonitorsApi(api_client)
            monitors = api.list_monitors(monitor_tags=f"env:{environment}")

        triggered = [m for m in monitors if m.overall_state and m.overall_state.value in ("Alert", "Warn")]
        if severity:
            triggered = [m for m in triggered if severity.lower() in str(m.priority or "").lower()]

        if not triggered:
            return f"No active alerts for {environment}."

        icons = {"Alert": "🔴", "Warn": "🟡", "OK": "🟢"}
        lines = [f"Active alerts for {environment} ({len(triggered)}):\n"]
        for m in triggered:
            state = m.overall_state.value if m.overall_state else "?"
            icon = icons.get(state, "⚪")
            lines.append(f"  {icon} [{state}] {m.name}")
            lines.append(f"    Query: {str(m.query)[:120]}")
            lines.append(f"    Message: {str(m.message or '')[:120]}")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_get_latency_percentiles(service: str, environment: str, minutes: int = 60) -> str:
    try:
        validate(REQUIRES, "monitoring (Datadog)")
        cfg = _get_config()
        from datadog_api_client import ApiClient
        from datadog_api_client.v1.api.metrics_api import MetricsApi

        now = int(datetime.now(timezone.utc).timestamp())
        start = now - (minutes * 60)
        percentiles = {}
        with ApiClient(cfg) as api_client:
            api = MetricsApi(api_client)
            for pct in ("50", "95", "99"):
                query = f"avg:trace.web.request.duration.by.service.{pct}p{{service:{service},env:{environment}}}"
                resp = api.query_metrics(start=start, end=now, query=query)
                series = resp.series or []
                if series and series[0].pointlist:
                    last_val = series[0].pointlist[-1][1]
                    percentiles[f"p{pct}"] = last_val * 1000 if last_val else 0  # convert to ms
                else:
                    percentiles[f"p{pct}"] = None

        lines = [f"Latency for {service} ({environment}) — last {minutes}min:\n"]
        for key, val in percentiles.items():
            if val is not None:
                lines.append(f"  {key}:  {val:.0f}ms")
            else:
                lines.append(f"  {key}:  no data")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
