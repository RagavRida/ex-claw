"""Onboarding job — generate codebase tour for new engineers."""
from jobs import Job


class OnboardingJob(Job):
    name = "onboarding"
    description = "Generate a comprehensive codebase tour for a new engineer joining the project."
    required_tools = ["list_directory", "read_file", "find_functions", "git_blame", "get_dependencies", "get_coverage_report"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or "."
        return f"""Generate a comprehensive codebase tour for a new engineer joining {repo}.

1. [READ] List the top-level directory structure using list_directory (depth=2)
2. [READ] Identify and read key entry points (main.py, app.py, index.js, etc.)
3. [READ] For each major module, use find_functions to understand its API surface
4. [READ] Check git_blame on key files to identify code owners
5. [READ] Get the dependency list using get_dependencies
6. [READ] Get test coverage using get_coverage_report

Generate a tour document covering:
- Overall architecture and design philosophy
- Main entry points and how to run locally
- Key modules and what they do (with code references)
- Data flow: how a typical request moves through the system
- How to run tests
- Gotchas and non-obvious things
- Code ownership (who to ask about what)
- Areas with low test coverage that need attention."""
