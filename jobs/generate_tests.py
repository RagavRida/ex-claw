"""Generate Tests job — write missing unit tests for changed code."""
from jobs import Job


class GenerateTestsJob(Job):
    name = "generate_tests"
    description = "Write missing unit tests for changed files — happy path, edge cases, and error cases."
    required_tools = ["find_uncovered_functions", "read_file", "write_file", "run_tests"]

    def build_prompt(self, **kwargs) -> str:
        files = kwargs.get("changed_files", self.changed_files) or []
        files_str = ", ".join(files) if files else "all recently changed files"
        repo = kwargs.get("repo", self.repo) or "."
        return f"""The following files were changed: {files_str} (repo: {repo})

1. [READ] Find functions lacking test coverage using find_uncovered_functions
2. For each uncovered function:
   a. [READ] Read the function implementation using read_file
   b. Identify edge cases, boundary conditions, and error scenarios
   c. [WRITE] Write unit tests covering:
      - Happy path (normal expected usage)
      - Edge cases (empty input, boundary values, large input)
      - Error cases (invalid input, exceptions)
   d. Write tests in the same framework already used in the repo
3. [READ] Run the new tests using run_tests to verify they pass
4. Write a summary of all tests added."""
