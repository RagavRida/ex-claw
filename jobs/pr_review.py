"""PR Review job — full code review workflow."""
from jobs import Job


class PRReviewJob(Job):
    name = "pr_review"
    description = "Full PR code review: fetch diff, review for bugs/security/tests/style/performance, post inline comments."
    required_tools = ["github_get_pr_diff", "github_post_review", "sast_scan", "find_uncovered_functions"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "org/repo"
        pr = kwargs.get("pr_number", self.pr_number) or 1
        return f"""Review PR #{pr} in {repo}:

1. [READ] Fetch the full diff using github_get_pr_diff
2. [READ] Review every changed file for:
   - Bugs and logic errors
   - Security issues (SQL injection, XSS, hardcoded secrets, eval usage)
   - Missing test coverage for changed functions
   - Code style and readability issues
   - Performance concerns (N+1 queries, unnecessary loops, missing indexes)
3. [READ] Run sast_scan on each changed file
4. [READ] Check find_uncovered_functions for the changed files
5. For each issue found, note the exact file, line number, and severity (critical/high/medium/low)
6. [WRITE] Post inline review comments on GitHub using github_post_review
7. Give overall verdict: APPROVE if no high/critical issues, REQUEST_CHANGES otherwise
8. Write a summary of all findings."""
