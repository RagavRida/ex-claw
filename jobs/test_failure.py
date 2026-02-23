"""Test Failure job — diagnose and suggest fix for failing tests."""
from jobs import Job


class TestFailureJob(Job):
    name = "test_failure"
    description = "Diagnose a failing test: read the test, read the code it tests, check recent changes, suggest a fix."
    required_tools = ["run_tests", "read_file", "git_log", "git_diff"]

    def build_prompt(self, **kwargs) -> str:
        test = kwargs.get("test_name", self.test_name) or "the failing test"
        error = kwargs.get("error_output", self.error_output) or "not provided"
        repo = kwargs.get("repo", self.repo) or "."
        return f"""The following test is failing: {test}
Error output: {error}
Repository: {repo}

1. [READ] Run the failing test to reproduce the error using run_tests
2. [READ] Read the failing test file using read_file
3. [READ] Read the source code that the test is testing
4. [READ] Check recent changes to that code via git_log and git_diff
5. Diagnose the root cause of the failure
6. Suggest a specific fix with code changes
7. Write a summary of the diagnosis and fix."""
