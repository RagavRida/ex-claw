"""Post Deploy job — real monitoring + Slack alerts."""
from jobs import Job


class PostDeployJob(Job):
    name = "post_deploy"
    description = "Post-deploy health check: monitor error rates, latency, new errors. Recommend rollback if needed."
    required_tools = ["get_error_rate", "get_latency_percentiles", "fetch_error_logs", "slack_post_alert"]

    def build_prompt(self, **kwargs) -> str:
        service = kwargs.get("service", self.service) or "api-gateway"
        env = kwargs.get("environment", self.environment) or "prod"
        return f"""A deploy just happened on {service} in {env}.

1. [READ] Check error rate for last 15 minutes vs baseline using get_error_rate
2. [READ] Check p99 latency vs baseline using get_latency_percentiles
3. [READ] Check for new error types using fetch_error_logs
4. Decision logic:
   - Error rate increased >20% over baseline: ROLLBACK RECOMMENDED
   - p99 increased >50% over baseline: DEGRADED — investigate
   - New error types appearing: INVESTIGATE
   - All metrics stable: HEALTHY — deploy successful
5. [WRITE] Post result to Slack using slack_post_alert:
   - severity: critical if rollback, warning if degraded, info if healthy
   - Include: service name, error rate delta, p99 delta, new errors found
6. Write a clear deploy health report with go/no-go recommendation."""
