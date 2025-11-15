---
mode: 'agent'
model: GPT-5
tools: ['edit', 'search', 'Microsoft Docs/*', 'linkedin/*', 'microsoft/markitdown/*', 'usages', 'think', 'fetch', 'githubRepo', 'ms-vscode.vscode-websearchforcopilot/websearch', 'todos']  # Uncomment and adjust to the tool names configured in your workspace
description: 'Search, aggregate, and score job postings into a Markdown Job Digest'
---

Your goal is to search, collect, and analyze active job postings across configured sources (for example, LinkedIn, Indeed, Xing, Step Stones, or company career pages), then de-duplicate, score fit, and output a concise Job Digest in Markdown into ${workspaceFolder:jobPostings}.

If any inputs are missing, ask for them first.

## Instructions for the Agent
- Prefer available platform tools and APIs over generic web search whenever possible.
- Apply filters (role titles, keywords/skills, location/remote, experience level, salary when available, posted-within days).
- Retrieve top N recent listings per source, then merge and de-duplicate. Prefer the most direct source (company career page) for duplicates.
- For each result, include: Job Title, Company, Location/Remote, Posting Date (or age), Source Platform, Job Link, Key Responsibilities, Top Required Skills, Fit Score (0–100%), Why it fits (1–2 sentences) and Number of people hired in past 3 months (10-15).
- Sort by Fit Score (highest → lowest). Include metadata (search date/time, tools used, total fetched before/after de-duplication).

Inputs (via variables)
- Candidate Profile
  - Name: ${input:name:Your Name}
  - Location: ${input:location:Remote or City, Country}
  - Skills: ${input:skills:Python, SQL, C++, Test Automation, Azure, Python}
  - Preferred Roles: ${input:roles:Data Engineer, Test Engineer, Embedded Test}
  - Experience Level: ${input:experience:Mid}
  - Salary Range (optional): ${input:salary:}
  - Job Type: ${input:jobType:Full-time, Remote}
- Search Sources
  - Websites: ${input:websites:https://www.linkedin.com, https://de.indeed.com/, https://xing.com, https://www.stepstone.de/, Individual Company careers}
  - Platform Tools: ${input:mcpTools:LinkedIn_MCP, fetch, websearch}
- Limits & Filters
  - Max results per platform: ${input:limit:25}
  - Keywords: ${input:keywords:}
  - Posted within (days): ${input:postedWithinDays:7}

Notes
- If there is an active editor selection, treat ${selection} as the candidate profile override.
- Tools listed in frontmatter are hints; only installed/allowed tools will be used.

Steps
1) Gather inputs from variables; if ${selection} is present, parse and prefer it for the profile.
2) Use available platform tools first (for example, LinkedIn_MCP). If a platform tool is unavailable, fall back to web search.
3) Apply filters and fetch the top ${input:limit} recent listings per platform.
4) Merge and de-duplicate across sources, preferring official postings.
5) For each job, normalize fields and compute a Fit Score. Reward strong skill overlap, aligned location/remote policy, and correct seniority. Penalize missing must-haves, mismatched level, or domain.
6) Sort by Fit Score and produce the final Markdown digest with metadata.

Output (Markdown scaffold)
```markdown
# Job Search Digest — ${input:reportDate:today}

Profile: ${input:name} — ${input:roles} (${input:experience})
Sources used: ${input:mcpTools} | ${input:websites}
Limits: per-platform=${input:limit}, postedWithinDays=${input:postedWithinDays}
Total jobs fetched (pre-dedupe): <fill>; After de-duplication: <fill>

---

1) <Job Title> — <Company> (<Location/Remote>)
   - Fit Score: <n>%
   - Posted: <date/age>
   - Source: <platform>
   - Skills matched: <list>
   - Why it fits: <1–2 sentences>
   - Link: <URL>
   - Number of people hired in past 3 months (10-15): <n>

2) …

---

Notes
- Search date/time: <UTC/local timestamp>
- Tools used: <list>
```

Example slash usage
- /AI_JobSearch_Aggregator: name=Hemanth Yadav location=Germany, Remote roles=Embedded Test Engineer,Data Engineer skills=Python,SQL,C++,Automation limit=20 postedWithinDays=21

Optional: Web search fallback queries
- "${input:roles}" ${input:keywords} site:linkedin.com/jobs OR site:indeed.com OR site:remoteok.com ${input:reportDate:2025}
- Normalize results into the Job Digest format.
**Created by:** [Hemanth Yadav Komarala]