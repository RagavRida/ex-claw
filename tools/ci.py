"""CI tools — GitHub Actions API via httpx. Real API, no mocks."""
import httpx
from config.validator import validate

REQUIRES = ["tools.github.token"]

def _headers():
    creds = validate(REQUIRES, "ci (GitHub Actions)")
    token = creds["tools.github.token"]
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

def _api(method: str, path: str, **kwargs) -> dict | str:
    url = f"https://api.github.com{path}"
    resp = httpx.request(method, url, headers=_headers(), timeout=30, **kwargs)
    if resp.status_code >= 400:
        return f"ERROR: GitHub API {resp.status_code}: {resp.text[:500]}"
    return resp.json() if resp.content else {}

SCHEMAS = [
    {"name": "get_pipeline_status", "description": "Get recent GitHub Actions workflow runs with status.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string", "description": "org/repo"}, "branch": {"type": "string"}}, "required": ["repo"]}},
    {"name": "get_pipeline_logs", "description": "Get logs from a failed GitHub Actions run.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "run_id": {"type": "string", "description": "Workflow run ID"}}, "required": ["repo", "run_id"]}},
    {"name": "get_slowest_pipeline_steps", "description": "Identify slowest steps in a workflow run.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "run_id": {"type": "string"}}, "required": ["repo", "run_id"]}},
    {"name": "trigger_pipeline", "description": "Trigger a GitHub Actions workflow dispatch.", "risk_level": "destructive",
     "input_schema": {"type": "object", "properties": {"repo": {"type": "string"}, "branch": {"type": "string"}, "workflow_name": {"type": "string", "description": "Workflow filename e.g. ci.yml"}}, "required": ["repo", "branch", "workflow_name"]}},
]

def execute_get_pipeline_status(repo: str, branch: str = "main") -> str:
    try:
        data = _api("GET", f"/repos/{repo}/actions/runs", params={"branch": branch, "per_page": 10})
        if isinstance(data, str): return data
        runs = data.get("workflow_runs", [])
        if not runs: return f"No workflow runs found for {repo}/{branch}."
        icons = {"success": "✅", "failure": "❌", "in_progress": "🔄", "cancelled": "⚪"}
        lines = [f"Recent pipeline runs for {repo} ({branch}):\n"]
        for r in runs:
            status = r.get("conclusion") or r.get("status", "?")
            icon = icons.get(status, "⚪")
            name = r.get("name", "?")
            run_id = r.get("id", "?")
            created = r.get("created_at", "?")[:19]
            commit = r.get("head_sha", "?")[:7]
            msg = r.get("head_commit", {}).get("message", "")[:60] if r.get("head_commit") else ""
            lines.append(f"  {icon} #{run_id}  {status:12}  {name}  {created}")
            lines.append(f"     {commit} — {msg}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_get_pipeline_logs(repo: str, run_id: str) -> str:
    try:
        data = _api("GET", f"/repos/{repo}/actions/runs/{run_id}/jobs")
        if isinstance(data, str): return data
        jobs_list = data.get("jobs", [])
        failed = [j for j in jobs_list if j.get("conclusion") == "failure"]
        if not failed:
            return f"No failed jobs in run {run_id}. All jobs passed."
        lines = [f"Failed job logs for run {run_id}:\n"]
        for job in failed:
            lines.append(f"=== Job: {job['name']} (status: {job['conclusion']}) ===")
            for step in job.get("steps", []):
                status = step.get("conclusion", step.get("status", "?"))
                icon = "✅" if status == "success" else "❌" if status == "failure" else "⚪"
                lines.append(f"  {icon} {step.get('name', '?')} ({status})")
            # Try to get log content
            try:
                log_resp = httpx.get(f"https://api.github.com/repos/{repo}/actions/jobs/{job['id']}/logs",
                                     headers=_headers(), timeout=30, follow_redirects=True)
                if log_resp.status_code == 200:
                    log_text = log_resp.text
                    lines.append(f"\n  Log (last 3000 chars):\n{log_text[-3000:]}")
            except Exception:
                lines.append("  (Could not fetch raw logs)")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_get_slowest_pipeline_steps(repo: str, run_id: str) -> str:
    try:
        data = _api("GET", f"/repos/{repo}/actions/runs/{run_id}/jobs")
        if isinstance(data, str): return data
        steps_timing = []
        for job in data.get("jobs", []):
            for step in job.get("steps", []):
                started = step.get("started_at")
                completed = step.get("completed_at")
                if started and completed:
                    from datetime import datetime
                    t_start = datetime.fromisoformat(started.replace("Z", "+00:00"))
                    t_end = datetime.fromisoformat(completed.replace("Z", "+00:00"))
                    dur = (t_end - t_start).total_seconds()
                    steps_timing.append((dur, step.get("name", "?"), job.get("name", "?")))
        steps_timing.sort(reverse=True)
        if not steps_timing:
            return f"No step timing data available for run {run_id}."
        total = sum(s[0] for s in steps_timing)
        lines = [f"Slowest steps in run {run_id}:\n"]
        for dur, step_name, job_name in steps_timing[:10]:
            pct = dur / total * 100 if total > 0 else 0
            bar = "█" * int(pct / 5) + "░" * max(0, 20 - int(pct / 5))
            lines.append(f"  {dur:6.1f}s  {bar}  {step_name} ({job_name})")
        lines.append(f"\n  Total: {total:.0f}s")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_trigger_pipeline(repo: str, branch: str, workflow_name: str) -> str:
    try:
        result = _api("POST", f"/repos/{repo}/actions/workflows/{workflow_name}/dispatches",
                       json={"ref": branch})
        if isinstance(result, str): return result
        return f"⚠ DESTRUCTIVE: Triggered workflow '{workflow_name}' on {repo}/{branch}.\nCheck status: clawd --job flaky_tests --repo {repo}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
