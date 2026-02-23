"""Jira tools — real atlassian-python-api."""
from config.validator import validate

REQUIRES = ["tools.jira.url", "tools.jira.email", "tools.jira.token"]

_client = None

def _get_jira():
    global _client
    if _client is None:
        creds = validate(REQUIRES, "jira")
        from atlassian import Jira
        _client = Jira(
            url=creds["tools.jira.url"],
            username=creds["tools.jira.email"],
            password=creds["tools.jira.token"],
            cloud=True,
        )
    return _client

SCHEMAS = [
    {"name": "jira_create_ticket", "description": "Create a new Jira ticket.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {
         "project": {"type": "string", "description": "Project key e.g. ENG"},
         "summary": {"type": "string"}, "description": {"type": "string"},
         "issue_type": {"type": "string", "description": "Bug, Task, Story, etc."},
         "priority": {"type": "string", "description": "Highest, High, Medium, Low, Lowest"}
     }, "required": ["project", "summary", "issue_type"]}},
    {"name": "jira_update_ticket", "description": "Update a Jira ticket: change status or add comment.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {
         "ticket_id": {"type": "string", "description": "e.g. ENG-123"},
         "status": {"type": "string", "description": "Target status name e.g. 'In Progress'"},
         "comment": {"type": "string"}
     }, "required": ["ticket_id"]}},
    {"name": "jira_search_tickets", "description": "Search Jira with JQL query.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "jql_query": {"type": "string", "description": "JQL query e.g. 'project=ENG AND status=\"Open\"'"}
     }, "required": ["jql_query"]}},
    {"name": "jira_get_ticket", "description": "Get full details of a Jira ticket.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "ticket_id": {"type": "string"}
     }, "required": ["ticket_id"]}},
]

def execute_jira_create_ticket(project: str, summary: str, issue_type: str,
                                description: str = "", priority: str = "Medium") -> str:
    try:
        jira = _get_jira()
        fields = {
            "project": {"key": project},
            "summary": summary,
            "description": description or summary,
            "issuetype": {"name": issue_type},
            "priority": {"name": priority},
        }
        result = jira.create_issue(fields=fields)
        key = result.get("key", "?")
        url = f"{jira.url}/browse/{key}"
        return f"Created {key}: {summary}\n{url}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_jira_update_ticket(ticket_id: str, status: str = "", comment: str = "") -> str:
    try:
        jira = _get_jira()
        results = []
        if comment:
            jira.issue_add_comment(ticket_id, comment)
            results.append(f"Added comment to {ticket_id}")
        if status:
            # Find the transition ID for the target status
            transitions = jira.get_issue_transitions(ticket_id)
            target_id = None
            for t in transitions:
                if t.get("name", "").lower() == status.lower() or t.get("to", {}).get("name", "").lower() == status.lower():
                    target_id = t["id"]
                    break
            if target_id:
                jira.set_issue_status(ticket_id, target_id)
                results.append(f"Transitioned {ticket_id} to '{status}'")
            else:
                avail = [t.get("name", "?") for t in transitions]
                results.append(f"Cannot transition to '{status}'. Available: {', '.join(avail)}")
        return "\n".join(results) if results else "No updates applied."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_jira_search_tickets(jql_query: str) -> str:
    try:
        jira = _get_jira()
        results = jira.jql(jql_query, limit=20)
        issues = results.get("issues", [])
        if not issues:
            return "No tickets found."
        lines = [f"Jira search ({len(issues)} results):\n"]
        for issue in issues:
            fields = issue.get("fields", {})
            key = issue.get("key", "?")
            summary = fields.get("summary", "?")
            status = fields.get("status", {}).get("name", "?")
            assignee = fields.get("assignee", {})
            assignee_name = assignee.get("displayName", "Unassigned") if assignee else "Unassigned"
            priority = fields.get("priority", {}).get("name", "?")
            lines.append(f"  {key:12} [{status:15}] {priority:8} {assignee_name:20} {summary[:60]}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_jira_get_ticket(ticket_id: str) -> str:
    try:
        jira = _get_jira()
        issue = jira.issue(ticket_id)
        fields = issue.get("fields", {})
        lines = [f"Jira Ticket: {ticket_id}\n"]
        lines.append(f"  Summary:     {fields.get('summary', '?')}")
        lines.append(f"  Status:      {fields.get('status', {}).get('name', '?')}")
        lines.append(f"  Type:        {fields.get('issuetype', {}).get('name', '?')}")
        lines.append(f"  Priority:    {fields.get('priority', {}).get('name', '?')}")
        assignee = fields.get("assignee")
        lines.append(f"  Assignee:    {assignee.get('displayName', '?') if assignee else 'Unassigned'}")
        reporter = fields.get("reporter")
        lines.append(f"  Reporter:    {reporter.get('displayName', '?') if reporter else '?'}")
        lines.append(f"  Created:     {str(fields.get('created', '?'))[:19]}")
        lines.append(f"  Updated:     {str(fields.get('updated', '?'))[:19]}")
        desc = fields.get("description", "")
        if desc:
            lines.append(f"\n  Description:\n    {str(desc)[:500]}")
        # Comments
        comments = fields.get("comment", {}).get("comments", [])
        if comments:
            lines.append(f"\n  Comments ({len(comments)}):")
            for c in comments[-5:]:
                author = c.get("author", {}).get("displayName", "?")
                body = str(c.get("body", ""))[:150]
                ts = str(c.get("created", ""))[:19]
                lines.append(f"    [{ts}] {author}: {body}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
