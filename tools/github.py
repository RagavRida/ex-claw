"""GitHub tools — real PyGithub API, no mocks."""
from github import Github
from config.validator import validate

REQUIRES = ["tools.github.token"]

_client = None

def _get_github() -> Github:
    global _client
    if _client is None:
        creds = validate(REQUIRES, "github")
        _client = Github(creds["tools.github.token"])
    return _client

SCHEMAS = [
    {"name": "github_get_pr_diff", "description": "Fetch the full diff of a pull request.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string", "description": "Repository org/repo"}, "pr_number": {"type": "integer", "description": "PR number"}}, "required": ["repo", "pr_number"]}},
    {"name": "github_post_review", "description": "Post a code review on a PR with inline comments and verdict.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "pr_number": {"type": "integer"}, "comments": {"type": "array", "items": {"type": "object", "properties": {"path": {"type": "string"}, "line": {"type": "integer"}, "body": {"type": "string"}}}}, "verdict": {"type": "string", "description": "APPROVE, REQUEST_CHANGES, or COMMENT"}, "body": {"type": "string"}}, "required": ["repo", "pr_number", "verdict"]}},
    {"name": "github_create_pr", "description": "Create a new pull request.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "head": {"type": "string"}, "base": {"type": "string"}, "title": {"type": "string"}, "body": {"type": "string"}}, "required": ["repo", "head", "base", "title"]}},
    {"name": "github_create_issue", "description": "Create a new GitHub issue.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "title": {"type": "string"}, "body": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}}}, "required": ["repo", "title"]}},
    {"name": "github_comment", "description": "Post a comment on an issue or PR.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "issue_number": {"type": "integer"}, "body": {"type": "string"}}, "required": ["repo", "issue_number", "body"]}},
    {"name": "github_list_open_prs", "description": "List open PRs, optionally filtered by label.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "label_filter": {"type": "string"}}, "required": ["repo"]}},
    {"name": "github_get_file_contents", "description": "Get file contents from a repo at a specific ref.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "path": {"type": "string"}, "ref": {"type": "string"}}, "required": ["repo", "path"]}},
]

def execute_github_get_pr_diff(repo: str, pr_number: int) -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        pr = r.get_pull(pr_number)
        parts = []
        for f in pr.get_files():
            parts.append(f"--- {f.filename}\n+++ {f.filename}\n{f.patch or '(binary file)'}")
        return "\n\n".join(parts) if parts else "No file changes in this PR."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_post_review(repo: str, pr_number: int, verdict: str, comments: list = None, body: str = "") -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        pr = r.get_pull(pr_number)
        event_map = {"APPROVE": "APPROVE", "REQUEST_CHANGES": "REQUEST_CHANGES", "COMMENT": "COMMENT"}
        event = event_map.get(verdict.upper(), "COMMENT")
        review_comments = []
        if comments:
            for c in comments:
                review_comments.append({"path": c["path"], "position": c.get("line", 1), "body": c["body"]})
        pr.create_review(body=body or f"Clawd review: {verdict}", event=event, comments=review_comments)
        return f"Posted review on {repo}#{pr_number}: {verdict} ({len(review_comments)} inline comments)"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_create_pr(repo: str, head: str, base: str, title: str, body: str = "") -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        pr = r.create_pull(title=title, body=body or "", head=head, base=base)
        return f"Created PR #{pr.number}: {pr.html_url}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_create_issue(repo: str, title: str, body: str = "", labels: list = None) -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        issue = r.create_issue(title=title, body=body or "", labels=labels or [])
        return f"Created issue #{issue.number}: {issue.html_url}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_comment(repo: str, issue_number: int, body: str) -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        comment = r.get_issue(issue_number).create_comment(body)
        return f"Posted comment: {comment.html_url}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_list_open_prs(repo: str, label_filter: str = "") -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        prs = r.get_pulls(state="open")
        lines = []
        for pr in prs[:20]:
            labels = [l.name for l in pr.labels]
            if label_filter and label_filter not in labels:
                continue
            lines.append(f"  #{pr.number} — {pr.title} (by @{pr.user.login}) [{', '.join(labels)}]")
        return "\n".join(lines) if lines else "No open PRs found."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_github_get_file_contents(repo: str, path: str, ref: str = "main") -> str:
    try:
        gh = _get_github()
        r = gh.get_repo(repo)
        content = r.get_contents(path, ref=ref)
        if isinstance(content, list):
            return "\n".join(f"  {c.path}" for c in content)
        return content.decoded_content.decode("utf-8")
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
