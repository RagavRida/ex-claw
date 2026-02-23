"""Bug Bisect job — find the commit that introduced a bug."""
from jobs import Job


class BugBisectJob(Job):
    name = "bug_bisect"
    description = "Use git bisect to find the commit that introduced a bug, analyze it, and suggest a fix."
    required_tools = ["git_bisect_suggest", "git_diff", "read_file"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "."
        good = kwargs.get("good_commit", self.good_commit) or "HEAD~20"
        bad = kwargs.get("bad_commit", self.bad_commit) or "HEAD"
        symptom = kwargs.get("symptom", self.symptom) or "unknown bug"
        return f"""A bug was introduced between {good} and {bad} in {repo}.
The symptom is: {symptom}

1. [READ] Run git bisect to find the culprit commit using git_bisect_suggest
2. [READ] Analyze what changed in that commit using git_diff
3. [READ] Read the relevant files to understand the context
4. Identify the likely root cause of the bug
5. Suggest a specific fix with code changes
6. Write a summary of findings and recommended fix."""
