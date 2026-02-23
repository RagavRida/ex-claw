"""Secret Scan job — scan commits for exposed credentials."""
from jobs import Job


class SecretScanJob(Job):
    name = "secret_scan"
    description = "Scan recent commits for accidentally committed secrets, API keys, tokens, or credentials."
    required_tools = ["scan_for_secrets", "git_log"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "."
        since = kwargs.get("commits_since", self.commits_since) or "HEAD~50"
        return f"""Scan the last commits since {since} in {repo} for accidentally committed secrets.

1. [READ] Run scan_for_secrets on the repository with commits_since={since}
2. [READ] For any findings in git history, use git_log to identify the commit details
3. For each secret found, report:
   - File path and line number
   - Type of secret (API key, token, password, etc.)
   - Commit hash where it was introduced
   - Whether it's still in HEAD or only in git history
4. If found in git history (not just HEAD): flag as CRITICAL — the secret is in the git log forever
5. Recommend remediation: rotate the secret, add to .gitignore, use environment variables
6. Write a summary with severity assessment."""
