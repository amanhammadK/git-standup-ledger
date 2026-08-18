# weekly-report-compiler

Automated weekly report generation with data aggregation and webhook delivery

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `WEBHOOK_URL` | Required |
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **compile_report** — Compile weekly report from data sources
- **send_report** — Deliver report via webhook

## Docker

```bash
docker build -t weekly-report-compiler .
docker run -p 8080:8080 --env-file .env weekly-report-compiler
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
