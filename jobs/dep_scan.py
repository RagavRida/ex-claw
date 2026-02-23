"""Dependency Scan job — real vulnerability scan + Jira tickets + fix PRs."""
from jobs import Job


class DepScanJob(Job):
    name = "dep_scan"
    description = "Scan dependencies for CVEs, check if vulnerable paths are used, create Jira tickets, open fix PRs."
    required_tools = ["check_dep_vulnerabilities", "get_dependencies", "read_file", "write_file",
                      "github_create_pr", "github_create_issue", "jira_create_ticket", "slack_post_alert"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "."
        return f"""Scan all dependencies in {repo} for known vulnerabilities.

1. [READ] Get the full dependency list using get_dependencies
2. [READ] Run check_dep_vulnerabilities to find CVEs
3. For each CRITICAL or HIGH severity CVE:
   a. [READ] Explain the vulnerability and its impact
   b. [READ] Check if the vulnerable code path is actually reachable using read_file
   c. [WRITE] Create a Jira ticket with: CVE ID, severity, description, affected version, fix version
   d. [WRITE] Create a GitHub issue linking to the Jira ticket
   e. [WRITE] If a safe upgrade exists with no breaking changes: update the version, open a PR
4. For MEDIUM/LOW: create issues only, no auto-PRs
5. [WRITE] Post a summary to Slack with total count by severity using slack_post_alert
6. Write a complete summary report."""
