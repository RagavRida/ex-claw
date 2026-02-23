"""AWS tools — real boto3. ECS, CloudWatch Logs, Cost Explorer, EC2."""
import os
from datetime import datetime, timedelta, timezone
from config.validator import validate

REQUIRES = ["tools.aws.access_key_id"]

def _get_client(service: str, region: str = ""):
    import boto3
    from config.loader import load_config
    cfg = load_config()
    aws_cfg = cfg.get("tools", {}).get("aws", {})
    region = region or aws_cfg.get("region", "us-east-1")
    access_key = os.environ.get("AWS_ACCESS_KEY_ID", "") or aws_cfg.get("access_key_id", "")
    secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY", "") or aws_cfg.get("secret_access_key", "")
    profile = aws_cfg.get("profile", "")

    if access_key and secret_key:
        return boto3.client(service, region_name=region,
                            aws_access_key_id=access_key, aws_secret_access_key=secret_key)
    elif profile:
        session = boto3.Session(profile_name=profile, region_name=region)
        return session.client(service)
    else:
        # Fall back to default credential chain (env, instance role, etc.)
        return boto3.client(service, region_name=region)

SCHEMAS = [
    {"name": "aws_get_service_status", "description": "Get ECS service status: running/desired/pending count, task def, deployments.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "service_name": {"type": "string"}, "cluster": {"type": "string"}, "region": {"type": "string"}
     }, "required": ["service_name", "cluster"]}},
    {"name": "aws_scale_service", "description": "Scale an ECS service to a new desired count.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {
         "service_name": {"type": "string"}, "cluster": {"type": "string"},
         "desired_count": {"type": "integer"}, "region": {"type": "string"}
     }, "required": ["service_name", "cluster", "desired_count"]}},
    {"name": "aws_fetch_cloudwatch_logs", "description": "Fetch CloudWatch log events with optional filter.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "log_group": {"type": "string"}, "filter_pattern": {"type": "string"},
         "minutes": {"type": "integer"}, "region": {"type": "string"}
     }, "required": ["log_group"]}},
    {"name": "aws_get_cost_report", "description": "Get AWS cost breakdown for recent days, optionally filtered by service tag.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "service_tag": {"type": "string"}, "days": {"type": "integer"}, "region": {"type": "string"}
     }, "required": []}},
    {"name": "aws_list_ec2_instances", "description": "List EC2 instances with state, type, IPs.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "region": {"type": "string"},
         "filters": {"type": "array", "items": {"type": "object", "properties": {"Name": {"type": "string"}, "Values": {"type": "array", "items": {"type": "string"}}}}}
     }, "required": []}},
]

def execute_aws_get_service_status(service_name: str, cluster: str, region: str = "") -> str:
    try:
        validate(REQUIRES, "aws")
        ecs = _get_client("ecs", region)
        resp = ecs.describe_services(cluster=cluster, services=[service_name])
        services = resp.get("services", [])
        if not services:
            return f"ERROR: Service '{service_name}' not found in cluster '{cluster}'."
        svc = services[0]
        lines = [f"ECS Service: {svc['serviceName']} (cluster: {cluster})\n"]
        lines.append(f"  Status:        {svc.get('status', '?')}")
        lines.append(f"  Running:       {svc.get('runningCount', 0)}")
        lines.append(f"  Desired:       {svc.get('desiredCount', 0)}")
        lines.append(f"  Pending:       {svc.get('pendingCount', 0)}")
        lines.append(f"  Task Def:      {svc.get('taskDefinition', '?').split('/')[-1]}")
        lines.append(f"  Launch Type:   {svc.get('launchType', '?')}")
        deployments = svc.get("deployments", [])
        if deployments:
            lines.append("\n  Deployments:")
            for d in deployments:
                lines.append(f"    {d.get('status', '?')}: {d.get('runningCount', 0)} running, {d.get('desiredCount', 0)} desired ({d.get('rolloutState', '?')})")
        events = svc.get("events", [])[:5]
        if events:
            lines.append("\n  Recent Events:")
            for e in events:
                ts = str(e.get("createdAt", ""))[:19]
                lines.append(f"    [{ts}] {e.get('message', '')[:120]}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_aws_scale_service(service_name: str, cluster: str, desired_count: int, region: str = "") -> str:
    try:
        validate(REQUIRES, "aws")
        ecs = _get_client("ecs", region)
        # Get current count first
        current = ecs.describe_services(cluster=cluster, services=[service_name])
        prev_count = current["services"][0]["desiredCount"] if current.get("services") else "?"
        ecs.update_service(cluster=cluster, service=service_name, desiredCount=desired_count)
        return f"Scaled {service_name} in {cluster}: {prev_count} → {desired_count} desired tasks."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_aws_fetch_cloudwatch_logs(log_group: str, filter_pattern: str = "", minutes: int = 60, region: str = "") -> str:
    try:
        validate(REQUIRES, "aws")
        logs = _get_client("logs", region)
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        start = now - (minutes * 60 * 1000)
        kwargs = {"logGroupName": log_group, "startTime": start, "endTime": now, "limit": 100, "interleaved": True}
        if filter_pattern:
            kwargs["filterPattern"] = filter_pattern
        resp = logs.filter_log_events(**kwargs)
        events = resp.get("events", [])
        if not events:
            return f"No log events found in {log_group} (last {minutes}min)."
        lines = [f"CloudWatch Logs: {log_group} (last {minutes}min, {len(events)} events):\n"]
        for ev in events:
            ts = datetime.fromtimestamp(ev["timestamp"] / 1000, tz=timezone.utc).strftime("%H:%M:%S")
            msg = ev.get("message", "").strip()[:200]
            lines.append(f"  [{ts}] {msg}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_aws_get_cost_report(service_tag: str = "", days: int = 7, region: str = "") -> str:
    try:
        validate(REQUIRES, "aws")
        ce = _get_client("ce", region or "us-east-1")
        end = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
        kwargs = {
            "TimePeriod": {"Start": start, "End": end},
            "Granularity": "DAILY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        }
        if service_tag:
            kwargs["Filter"] = {"Tags": {"Key": "service", "Values": [service_tag]}}
        resp = ce.get_cost_and_usage(**kwargs)
        results = resp.get("ResultsByTime", [])
        if not results:
            return f"No cost data for last {days} days."
        lines = [f"AWS Cost Report (last {days} days):\n"]
        total = 0.0
        for period in results:
            date = period["TimePeriod"]["Start"]
            daily_total = 0.0
            for group in period.get("Groups", []):
                svc = group["Keys"][0]
                amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
                if amount > 0.01:
                    daily_total += amount
            lines.append(f"  {date}: ${daily_total:.2f}")
            total += daily_total
        lines.append(f"\n  Total: ${total:.2f}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_aws_list_ec2_instances(region: str = "", filters: list = None) -> str:
    try:
        validate(REQUIRES, "aws")
        ec2 = _get_client("ec2", region)
        kwargs = {}
        if filters:
            kwargs["Filters"] = filters
        resp = ec2.describe_instances(**kwargs)
        instances = []
        for res in resp.get("Reservations", []):
            for inst in res.get("Instances", []):
                name_tag = ""
                for tag in inst.get("Tags", []):
                    if tag["Key"] == "Name":
                        name_tag = tag["Value"]
                instances.append({
                    "id": inst["InstanceId"],
                    "type": inst["InstanceType"],
                    "state": inst["State"]["Name"],
                    "name": name_tag,
                    "launch": str(inst.get("LaunchTime", ""))[:19],
                    "public_ip": inst.get("PublicIpAddress", "—"),
                })
        if not instances:
            return "No EC2 instances found."
        lines = ["EC2 Instances:\n"]
        for i in instances:
            lines.append(f"  {i['id']}  {i['type']:12}  {i['state']:10}  {i['name']:20}  {i['public_ip']}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
