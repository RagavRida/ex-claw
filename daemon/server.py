"""FastAPI webhook server for EX Claw daemon mode."""
import hashlib
import hmac
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, Request, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse

from config.loader import load_config

app = FastAPI(title="EX Claw daemon", version="0.1.0")

# In-memory run status (production would use Redis/DB)
_runs: dict[str, dict] = {}


def _verify_github_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify X-Hub-Signature-256 header."""
    if not secret or not signature:
        return not secret  # If no secret configured, skip verification
    expected = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _verify_api_key(request: Request, config: dict) -> bool:
    """Verify Authorization header for generic webhook."""
    api_key = config.get("security", {}).get("daemon_api_key", "")
    if not api_key:
        return True  # No API key configured
    auth = request.headers.get("Authorization", "")
    return auth == f"Bearer {api_key}"


def _run_agent_background(run_id: str, prompt: str, job: str = None,
                           persona: str = "backend", auto_approve: str = "read_only"):
    """Run the agent in a background thread, writing output to log file."""
    _runs[run_id] = {"status": "running", "tools_called": [], "output": ""}
    log_dir = Path.home() / ".clawd" / "runs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{run_id}.log"

    try:
        from clawd import clawd
        config = load_config()
        clawd(prompt=prompt, persona=persona, auto_approve=auto_approve, job=job, config=config)
        _runs[run_id]["status"] = "done"
        log_file.write_text(f"[DONE] {prompt[:200]}")
    except Exception as e:
        _runs[run_id]["status"] = "failed"
        _runs[run_id]["error"] = str(e)
        log_file.write_text(f"[FAILED] {e}")


@app.get("/health")
async def health():
    from tools import TOOL_STATUS
    enabled = [name for name, (avail, _) in TOOL_STATUS.items() if avail]
    return {"status": "healthy", "service": "EX Claw-daemon", "version": "0.1.0", "tools_configured": enabled}


@app.post("/webhook/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle GitHub webhook events with signature verification."""
    config = load_config()
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    secret = config.get("security", {}).get("github_webhook_secret", "")

    if not _verify_github_signature(body, signature, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    payload = await request.json()
    event = request.headers.get("X-GitHub-Event", "")
    action = payload.get("action", "")
    run_id = str(uuid.uuid4())

    if event == "pull_request" and action in ("opened", "reopened"):
        repo = payload.get("repository", {}).get("full_name", "")
        pr_num = payload.get("number", 0)
        from jobs import JOB_REGISTRY
        if "pr_review" in JOB_REGISTRY:
            job_inst = JOB_REGISTRY["pr_review"]
            job_inst.repo = repo
            job_inst.pr_number = pr_num
            background_tasks.add_task(_run_agent_background, run_id, "", "pr_review", "backend", "read_write")
        return {"status": "accepted", "run_id": run_id, "action": "pr_review", "pr": pr_num}

    elif event == "push":
        ref = payload.get("ref", "")
        if ref in ("refs/heads/main", "refs/heads/master"):
            repo = payload.get("repository", {}).get("full_name", "")
            from jobs import JOB_REGISTRY
            if "secret_scan" in JOB_REGISTRY:
                JOB_REGISTRY["secret_scan"].repo = repo
                background_tasks.add_task(_run_agent_background, run_id, "", "secret_scan", "backend", "read_only")
            return {"status": "accepted", "run_id": run_id, "action": "secret_scan"}

    elif event == "issues" and action == "opened":
        labels = [l.get("name", "") for l in payload.get("issue", {}).get("labels", [])]
        if "bug" in labels:
            repo = payload.get("repository", {}).get("full_name", "")
            title = payload.get("issue", {}).get("title", "")
            body_text = payload.get("issue", {}).get("body", "")
            prompt = f"Investigate bug in {repo}: {title}\n\nDescription: {body_text}"
            background_tasks.add_task(_run_agent_background, run_id, prompt, None, "backend", "read_only")
            return {"status": "accepted", "run_id": run_id, "action": "bug_investigation"}

    return {"status": "ignored", "event": event, "action": action}


@app.post("/webhook/pagerduty")
async def pagerduty_webhook(request: Request, background_tasks: BackgroundTasks):
    """Handle PagerDuty webhook events."""
    payload = await request.json()
    messages = payload.get("messages", [])

    for msg in messages:
        event = msg.get("event", "")
        if event in ("incident.trigger", "incident.acknowledge"):
            incident = msg.get("incident", {})
            urgency = incident.get("urgency", "low")
            title = incident.get("title", "Unknown alert")
            service = incident.get("service", {}).get("name", "unknown")

            if urgency == "high":
                run_id = str(uuid.uuid4())
                prompt = (f"P1/P2 alert triggered: {title}\n"
                          f"Service: {service}\n"
                          f"Investigate monitoring data and recent changes.")
                background_tasks.add_task(_run_agent_background, run_id, prompt, None, "devops", "read_only")
                return {"status": "accepted", "run_id": run_id, "action": "alert_investigation"}

    return {"status": "ignored"}


@app.post("/webhook/generic")
async def generic_webhook(request: Request, background_tasks: BackgroundTasks):
    """Generic webhook for arbitrary agent invocation with API key auth."""
    config = load_config()
    if not _verify_api_key(request, config):
        raise HTTPException(status_code=401, detail="Invalid API key")

    payload = await request.json()
    prompt = payload.get("prompt", "")
    job = payload.get("job")
    persona = payload.get("persona", "backend")
    auto_approve = payload.get("auto_approve", "read_only")

    if not prompt and not job:
        raise HTTPException(status_code=400, detail="Must provide 'prompt' or 'job'")

    run_id = str(uuid.uuid4())
    background_tasks.add_task(_run_agent_background, run_id, prompt, job, persona, auto_approve)
    return {"status": "accepted", "run_id": run_id, "prompt": prompt[:100], "job": job}


@app.get("/status/{run_id}")
async def get_run_status(run_id: str):
    """Get the status of a background agent run."""
    if run_id in _runs:
        return _runs[run_id]
    # Check log file
    log_file = Path.home() / ".clawd" / "runs" / f"{run_id}.log"
    if log_file.exists():
        return {"status": "done", "output": log_file.read_text()[:5000]}
    raise HTTPException(status_code=404, detail=f"Run {run_id} not found")


def start_server(host: str = "0.0.0.0", port: int = 8000):
    """Start the daemon server."""
    import uvicorn
    from daemon.scheduler import start_scheduler
    start_scheduler()
    print(f"Starting EX Claw daemon on {host}:{port}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    start_server()
