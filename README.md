# YT Transcript API — MVP
Python FastAPI + static UI. Extracts available captions using an unofficial library. Only use content you have permission to process. Cloud IPs may be blocked; no audio fallback.

## Deploy
Upload repository contents to GitHub. Import repository in Vercel, choose Other framework, and set TRANSCRIPT_API_KEY to a long random secret in environment variables. Deploy. Visit / and /docs. Never commit your key. Vercel routing and live extraction must be verified after deployment.

## Local API
`pip install -r requirements.txt`
Set TRANSCRIPT_API_KEY in your environment, then `uvicorn api.index:app --reload`.

POST /api/v1/transcript with X-API-Key header and JSON {"url":"VIDEO_ID","language":"hi","format":"json"}. Formats: json, txt, srt, vtt. GET /api/health checks server availability only.

## Scope
Single private API key. No user accounts, billing, database, rate limiting, translation or MCP yet. Do not distribute the shared key publicly. Add persistent per-user authentication and rate limiting before a public SaaS launch.
