"""APScheduler-based job scheduler for EX Claw daemon."""
import threading
from pathlib import Path

import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

_scheduler = None


def _run_scheduled_job(job_name: str, auto_approve: str = "read_only", persona: str = "backend"):
    """Execute a scheduled job."""
    try:
        from clawd import clawd
        from config.loader import load_config
        from jobs import JOB_REGISTRY

        if job_name not in JOB_REGISTRY:
            print(f"[scheduler] Unknown job: {job_name}")
            return

        config = load_config()
        print(f"[scheduler] Running job: {job_name}")
        clawd(prompt="", persona=persona, auto_approve=auto_approve, job=job_name, config=config)
        print(f"[scheduler] Completed job: {job_name}")
    except Exception as e:
        print(f"[scheduler] Error running {job_name}: {e}")


def _parse_cron(schedule: str) -> dict:
    """Parse a cron expression into APScheduler CronTrigger kwargs."""
    parts = schedule.strip().split()
    if len(parts) != 5:
        raise ValueError(f"Invalid cron expression: {schedule}")
    return {
        "minute": parts[0],
        "hour": parts[1],
        "day": parts[2],
        "month": parts[3],
        "day_of_week": parts[4],
    }


def start_scheduler():
    """Load jobs.yaml and register scheduled jobs with APScheduler."""
    global _scheduler

    if _scheduler is not None:
        return

    # Find jobs.yaml
    jobs_yaml = Path(__file__).parent.parent / "jobs.yaml"
    if not jobs_yaml.exists():
        jobs_yaml = Path.home() / ".clawd" / "jobs.yaml"
    if not jobs_yaml.exists():
        print("[scheduler] No jobs.yaml found, scheduler idle.")
        return

    with open(jobs_yaml) as f:
        config = yaml.safe_load(f)

    jobs_config = config.get("jobs", {})
    _scheduler = BackgroundScheduler()
    registered = 0

    for job_name, job_conf in jobs_config.items():
        if not job_conf.get("enabled", False):
            continue
        schedule = job_conf.get("schedule")
        if not schedule:
            continue

        try:
            cron_kwargs = _parse_cron(schedule)
            auto_approve = job_conf.get("auto_approve", "read_only")
            persona = job_conf.get("persona", "backend")

            _scheduler.add_job(
                _run_scheduled_job,
                CronTrigger(**cron_kwargs),
                args=[job_name, auto_approve, persona],
                id=f"clawd_{job_name}",
                name=f"EX Claw: {job_name}",
                replace_existing=True,
            )
            registered += 1
            print(f"[scheduler] Registered: {job_name} ({schedule})")
        except Exception as e:
            print(f"[scheduler] Failed to register {job_name}: {e}")

    if registered > 0:
        _scheduler.start()
        print(f"[scheduler] Started with {registered} scheduled job(s)")
    else:
        print("[scheduler] No scheduled jobs to run.")


def stop_scheduler():
    """Gracefully stop the scheduler."""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown()
        _scheduler = None
        print("[scheduler] Stopped.")
