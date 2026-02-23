"""SEO Audit job — full website SEO analysis with actionable fixes."""
from jobs import Job


class SEOAuditJob(Job):
    name = "seo_audit"
    description = "Full SEO audit: page analysis, keyword check, sitemap, robots.txt, speed, broken links. Generates fix recommendations."
    required_tools = ["seo_audit_page", "seo_analyze_keywords", "seo_check_sitemap",
                      "seo_check_robots", "seo_check_page_speed", "seo_bulk_audit"]

    def build_prompt(self, **kwargs) -> str:
        repo = kwargs.get("repo", self.repo) or ""
        url = kwargs.get("url", "") or repo
        return f"""Perform a comprehensive SEO audit for: {url}

1. [READ] Run seo_audit_page on the main URL with check_links=true
2. [READ] Run seo_check_sitemap to verify sitemap.xml exists and is complete
3. [READ] Run seo_check_robots to check robots.txt configuration
4. [READ] Run seo_check_page_speed for performance analysis
5. If there are subpages, [READ] run seo_bulk_audit on up to 5 key pages
6. Analyze all results and produce a prioritized action plan:
   - CRITICAL: Issues blocking indexing or causing ranking penalties
   - HIGH: Missing meta tags, broken links, slow load times
   - MEDIUM: Missing Open Graph, structured data, keyword optimization
   - LOW: Nice-to-haves like Twitter Cards, lang attribute

For each issue, provide:
- What's wrong
- Why it matters for SEO
- Exact code/config fix

End with an overall SEO health score and top 3 priorities."""
