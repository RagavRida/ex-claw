"""Daily Summary job — real monitoring data + Slack posting."""
from jobs import Job


class DailySummaryJob(Job):
    name = "daily_summary"
    description = "Summarize all errors and anomalies from the past 24 hours across services, post to Slack."
    required_tools = ["fetch_error_logs", "get_error_rate", "get_alerts", "slack_post_message"]

    def build_prompt(self, **kwargs) -> str:
        services = kwargs.get("services", self.services) or ["api-gateway", "user-service", "worker-service"]
        env = kwargs.get("environment", self.environment) or "prod"
        svc_list = ", ".join(services)
        return f"""Generate overnight error summary for {env}.
Services: [{svc_list}]

1. [READ] For each service: fetch_error_logs for last 24 hours (minutes=1440)
2. [READ] For each service: get_error_rate for last 24 hours
3. [READ] Get all active alerts using get_alerts
4. Identify: new errors not seen before, error spikes, sustained issues
5. Format a clean summary:
   - Overall health: GREEN/YELLOW/RED
   - Per-service: error count, top errors, trend vs yesterday
   - Active alerts with duration
   - Recommended actions
6. [WRITE] Post to Slack using slack_post_message with rich blocks:
   - Color bar: green (healthy), yellow (degraded), red (critical)
   - Section per service with findings
   - Actions section with recommended follow-ups"""
