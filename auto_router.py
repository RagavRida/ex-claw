"""Auto-routing — analyze prompt intent, pick persona + tools, build task plan.

Uses a lightweight LLM call to classify the prompt before the main agent loop.
"""
import json
import re

# Maps intent categories to personas and suggested jobs
INTENT_MAP = {
    "seo": {"persona": "seo", "job": "seo_audit", "keywords": [
        "seo", "search engine", "meta tag", "sitemap", "robots.txt", "keyword",
        "ranking", "indexing", "page speed", "lighthouse", "core web vitals",
        "open graph", "twitter card", "structured data", "schema markup",
        "backlink", "serp", "crawl", "google search", "organic traffic",
    ]},
    "security": {"persona": "devops", "job": "secret_scan", "keywords": [
        "security", "vulnerability", "cve", "secret", "api key", "token",
        "scan", "exploit", "xss", "sql injection", "csrf", "auth",
        "penetration", "passwords", "leak", "exposed", "hardcoded",
    ]},
    "pr_review": {"persona": "backend", "job": "pr_review", "keywords": [
        "review pr", "pull request", "code review", "review this pr",
        "pr #", "pr review", "review the pull",
    ]},
    "testing": {"persona": "backend", "job": "generate_tests", "keywords": [
        "test", "unit test", "coverage", "flaky", "failing test",
        "write tests", "generate tests", "test failure", "test suite",
    ]},
    "debugging": {"persona": "backend", "job": "bug_bisect", "keywords": [
        "bug", "debug", "bisect", "broken", "regression", "error",
        "crash", "fix", "not working", "fails", "failure",
    ]},
    "deploy": {"persona": "devops", "job": "post_deploy", "keywords": [
        "deploy", "release", "rollback", "deployment", "ci/cd",
        "pipeline", "health check", "post-deploy", "staging", "production",
    ]},
    "monitoring": {"persona": "devops", "job": "daily_summary", "keywords": [
        "monitor", "alert", "error rate", "latency", "logs",
        "datadog", "metrics", "dashboard", "incident", "outage",
    ]},
    "frontend": {"persona": "frontend", "keywords": [
        "react", "vue", "angular", "css", "html", "component",
        "ui", "ux", "responsive", "accessibility", "a11y", "styled",
        "tailwind", "next.js", "frontend", "front-end", "browser",
    ]},
    "data": {"persona": "data", "keywords": [
        "database", "sql", "query", "migration", "schema", "etl",
        "pipeline", "spark", "airflow", "dbt", "data warehouse",
        "analytics", "table", "postgresql", "mysql", "redis",
    ]},
    "devops": {"persona": "devops", "keywords": [
        "docker", "kubernetes", "k8s", "terraform", "aws", "cloud",
        "infrastructure", "helm", "nginx", "load balancer", "scaling",
        "ecs", "ec2", "s3", "lambda", "cloudformation", "ansible",
    ]},
    "documentation": {"persona": "backend", "job": "onboarding", "keywords": [
        "document", "readme", "onboarding", "explain", "architecture",
        "how does", "what does", "walk me through", "tour",
    ]},
    "dependency": {"persona": "backend", "job": "dep_scan", "keywords": [
        "dependency", "dependencies", "outdated", "upgrade", "npm",
        "pip", "package", "version", "vulnerability scan",
    ]},
}


def detect_intent(prompt: str) -> dict:
    """Fast keyword-based intent detection. Returns {persona, job, confidence, intent}."""
    prompt_lower = prompt.lower()
    scores = {}

    for intent, config in INTENT_MAP.items():
        score = 0
        for kw in config["keywords"]:
            if kw in prompt_lower:
                # Longer keywords = higher confidence
                score += len(kw.split())
        if score > 0:
            scores[intent] = score

    if not scores:
        return {"persona": "backend", "job": None, "confidence": 0.0, "intent": "general"}

    best = max(scores, key=scores.get)
    total = sum(scores.values())
    confidence = scores[best] / max(total, 1)

    result = {
        "persona": INTENT_MAP[best]["persona"],
        "job": INTENT_MAP[best].get("job"),
        "confidence": round(confidence, 2),
        "intent": best,
    }
    return result


def detect_intent_llm(prompt: str, provider) -> dict:
    """Use LLM to classify intent when keyword matching is inconclusive."""
    personas = ", ".join(sorted(set(c["persona"] for c in INTENT_MAP.values())))
    jobs = ", ".join(sorted(set(c.get("job", "") for c in INTENT_MAP.values() if c.get("job"))))

    classification_prompt = f"""Classify this user request into the best persona and job.

Available personas: {personas}
Available jobs: {jobs}

Respond ONLY with JSON, nothing else:
{{"persona": "...", "job": "..." or null, "intent": "one-word category"}}

User request: {prompt}"""

    try:
        resp = provider.chat(
            system="You are a classifier. Output only valid JSON, no explanation.",
            messages=[{"role": "user", "content": classification_prompt}],
            tools=[]  # No tools for classification
        )
        text = " ".join(resp.text_blocks).strip()
        # Extract JSON from response
        json_match = re.search(r'\{[^{}]*\}', text)
        if json_match:
            data = json.loads(json_match.group())
            return {
                "persona": data.get("persona", "backend"),
                "job": data.get("job"),
                "confidence": 0.8,
                "intent": data.get("intent", "classified"),
            }
    except Exception:
        pass
    return None


def build_dynamic_plan(prompt: str, intent: dict, available_tools: list) -> str:
    """Enhance the prompt with context based on detected intent."""
    persona = intent["persona"]
    job = intent.get("job")
    intent_name = intent.get("intent", "general")

    # Add context hints based on intent
    hints = {
        "seo": "\n\nYou should use the SEO tools (seo_audit_page, seo_analyze_keywords, seo_check_sitemap, seo_check_robots, seo_check_page_speed) for this analysis.",
        "security": "\n\nUse security scanning tools (scan_for_secrets, sast_scan, check_dep_vulnerabilities) for thorough analysis.",
        "testing": "\n\nUse testing tools (run_tests, get_coverage_report, find_uncovered_functions, detect_flaky_tests) for this task.",
        "monitoring": "\n\nUse monitoring tools (fetch_error_logs, get_error_rate, get_alerts, get_latency_percentiles) for this analysis.",
        "data": "\n\nUse database tools (db_run_query, db_get_schema, db_explain_query, db_list_tables) for this task.",
        "deploy": "\n\nUse CI/CD tools (get_pipeline_status, get_pipeline_logs) and monitoring tools for deploy analysis.",
    }

    enhanced_prompt = prompt
    if intent_name in hints:
        enhanced_prompt += hints[intent_name]

    return enhanced_prompt


def auto_route(prompt: str, provider=None, explicit_persona: str = None, explicit_job: str = None) -> dict:
    """Main auto-routing function. Returns {persona, job, prompt, confidence, intent}.

    Priority:
    1. Explicit --persona/--job flags (highest)
    2. Keyword detection (fast, no LLM call)
    3. LLM classification (if keywords inconclusive and provider available)
    4. Default to backend persona
    """
    # If user explicitly set persona/job, respect that
    if explicit_persona and explicit_persona != "auto":
        return {
            "persona": explicit_persona,
            "job": explicit_job,
            "prompt": prompt,
            "confidence": 1.0,
            "intent": "explicit",
        }

    # Fast keyword detection
    intent = detect_intent(prompt)

    # If low confidence and LLM available, use LLM classification
    if intent["confidence"] < 0.4 and provider:
        llm_intent = detect_intent_llm(prompt, provider)
        if llm_intent:
            intent = llm_intent

    # Build enhanced prompt with tool hints
    enhanced_prompt = build_dynamic_plan(prompt, intent, [])

    return {
        "persona": intent["persona"],
        "job": explicit_job or intent.get("job"),
        "prompt": enhanced_prompt,
        "confidence": intent["confidence"],
        "intent": intent["intent"],
    }
