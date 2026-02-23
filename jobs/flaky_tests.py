"""Flaky Tests job — real CI analysis + GitHub issues + Slack summary."""
from jobs import Job


class FlakyTestsJob(Job):
    name = "flaky_tests"
    description = "Analyze CI history to identify flaky tests, diagnose causes, create GitHub issues, post Slack summary."
    required_tools = ["get_pipeline_status", "get_pipeline_logs", "detect_flaky_tests", "read_file",
                      "github_create_issue", "slack_post_message"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "org/repo"
        return f"""Identify flaky tests in {repo} over the last 2 weeks.

1. [READ] Get recent pipeline runs using get_pipeline_status
2. [READ] For failed runs, get pipeline logs using get_pipeline_logs
3. [READ] Analyze logs for flaky test patterns using detect_flaky_tests
4. For each flaky test identified:
   a. [READ] Read the test source code using read_file
   b. Classify the likely cause:
      - Timing dependency (sleeps, timeouts, race conditions)
      - External service dependency (API calls, database, network)
      - Shared state (global variables, test order dependency)
      - Resource contention (file locks, ports, memory)
   c. Suggest a specific fix for the flakiness
   d. [WRITE] Create a GitHub issue with diagnosis + fix using github_create_issue
5. [WRITE] Post summary to Slack: count of flaky tests, top offenders, using slack_post_message
6. Write a complete summary report."""
