"""Auto-discovery for job modules.

Scans all .py files in this package for classes inheriting from Job,
builds a registry: {name: job_instance}.
"""
import importlib
import pkgutil
from pathlib import Path


class Job:
    """Base class for all jobs."""
    name: str = ""
    description: str = ""
    required_tools: list = []

    # Common kwargs that jobs can use
    repo: str = ""
    pr_number: int = 0
    good_commit: str = ""
    bad_commit: str = ""
    symptom: str = ""
    test_name: str = ""
    error_output: str = ""
    changed_files: list = []
    services: list = []
    service: str = ""
    environment: str = "prod"
    from_tag: str = ""
    to_tag: str = ""
    commits_since: str = "HEAD~50"

    def build_prompt(self, **kwargs) -> str:
        raise NotImplementedError


JOB_REGISTRY: dict[str, Job] = {}

_package_dir = Path(__file__).parent

for _importer, _modname, _ispkg in pkgutil.iter_modules([str(_package_dir)]):
    if _modname.startswith("_"):
        continue
    try:
        _module = importlib.import_module(f"jobs.{_modname}")
    except Exception as _e:
        continue
    for _attr_name in dir(_module):
        _attr = getattr(_module, _attr_name)
        if isinstance(_attr, type) and issubclass(_attr, Job) and _attr is not Job:
            try:
                instance = _attr()
                if instance.name:
                    JOB_REGISTRY[instance.name] = instance
            except Exception:
                pass
