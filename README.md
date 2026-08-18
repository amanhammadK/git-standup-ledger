# Weekly Report Compiler

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Node.js 20+](https://img.shields.io/badge/Node.js-20+-green.svg)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.3+-blue.svg)](https://www.typescriptlang.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)
[![Temporal](https://img.shields.io/badge/Temporal-1.9+-purple.svg)](https://temporal.io/)

Enterprise-grade automated weekly report generation with multi-department data aggregation, trend analysis, anomaly detection, and webhook delivery. Powered by Temporal workflows and exposed via Model Context Protocol.

## Features

- **Multi-Department Metrics** — Tracks engineering, sales, support, marketing, product, and finance KPIs
- **Trend Analysis** — Week-over-week trend detection with directional indicators and percentage changes
- **Anomaly Detection** — Z-score based statistical anomaly detection for spikes and drops
- **Insight Generation** — AI-powered analysis using OpenAI GPT-4 for natural language insights
- **Report Building** — Structured Markdown reports with categorized metrics tables
- **Webhook Delivery** — Automated report delivery via configurable webhook endpoints
- **Temporal Workflows** — Durable workflow execution with retry policies and fault tolerance
- **MCP Server** — Seamless integration with AI assistants and automation tools

## Architecture

```
weekly-report-compiler/
├── src/
│   ├── core.ts            # Metric parsing, trend analysis, anomaly detection, report building
│   ├── workflows.ts       # Temporal workflow definitions
│   ├── activities/
│   │   └── index.ts       # Activity implementations (fetch, generate, deliver)
│   ├── mcpServer.ts       # MCP tool definitions and routing
│   └── index.ts           # Express server with SSE transport
├── tests/
├── Dockerfile
└── vitest.config.ts
```

### Workflow Pipeline

```
┌─────────────┐    ┌──────────────┐    ┌──────────────┐    ┌─────────────┐
│ Fetch Data  │ →  │  Generate    │ →  │   Analyze    │ →  │   Deliver   │
│  (HTTP)     │    │  Insights    │    │   Trends     │    │  (Webhook)  │
│             │    │  (OpenAI)    │    │  (Anomalies) │    │             │
└─────────────┘    └──────────────┘    └──────────────┘    └─────────────┘
```

## Installation

### Prerequisites

- Node.js 20+
- npm

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd weekly-report-compiler

# Install dependencies
npm install

# Copy environment configuration
cp .env.example .env
# Edit .env with your credentials
```

### Docker

```bash
docker build -t weekly-report-compiler .
docker run -p 8080:8080 --env-file .env weekly-report-compiler
```

## Usage

### Start the Server

```bash
npm run dev
# or
npm start
```

The server starts on port `8080` by default.

### Health Check

```bash
curl http://localhost:8080/health
```

### MCP Integration

Connect via SSE:

- **SSE Endpoint:** `http://localhost:8080/sse`
- **Message Endpoint:** `http://localhost:8080/message`

## API

### MCP Tools

#### `process`

Compiles a weekly report from data sources, generates insights, and delivers via webhook.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `input` | string | Yes | JSON string with metrics data and report configuration |

**Input Format:**

```json
{
  "reportTitle": "Q4 Engineering Report",
  "data": {
    "engineering": {
      "commits": [120, 135, 142],
      "prs": [45, 52, 48],
      "deploys": [12, 15, 18]
    },
    "sales": {
      "revenue": [45000, 52000, 48000],
      "deals": [12, 15, 14]
    }
  }
}
```

**Response:**

```json
{
  "status": "completed",
  "reportTitle": "Q4 Engineering Report",
  "report": "# Q4 Engineering Report\n...",
  "trends": {
    "commits": { "direction": "up", "change": 12.5, "current": 142, "previous": 126 }
  },
  "anomalies": [
    { "metric": "deploys", "value": 18, "expected": 12.5, "deviation": 2.3, "type": "spike" }
  ],
  "insights": [
    "commits increased by 12.5% week-over-week",
    "Engineering performance is strong (80% of metrics trending positive)"
  ],
  "metricsSummary": [...]
}
```

## Metric Categories

| Category | Metrics |
|----------|---------|
| Engineering | commits, PRs, reviews, deploys, incidents, bugs, features, code coverage, build time, test pass rate |
| Sales | deals, revenue, pipeline, leads, conversions, avg deal size, win rate, quota attainment |
| Support | tickets resolved, avg response time, CSAT, NPS, escalations, backlog, first contact resolution |
| Marketing | impressions, clicks, CTR, leads, MQLs, SQLs, CAC, organic traffic, social engagement |
| Product | active users, sessions, retention, churn, feature adoption, page views, bounce rate |
| Finance | revenue, costs, profit, margin, burn rate, runway, ARR, MRR, LTV, ARPU |

## Anomaly Detection

Uses Z-score statistical analysis:

- **Z-score > 2** → Detected as anomaly
- **Spike** — Value significantly above mean
- **Drop** — Value significantly below mean

## Trend Analysis

| Direction | Threshold |
|-----------|-----------|
| Up | > 5% change |
| Down | < -5% change |
| Stable | -5% to +5% change |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `8080` | Server port |
| `NODE_ENV` | No | `development` | Environment mode |
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for insight generation |
| `WEBHOOK_URL` | Yes | — | Webhook endpoint for report delivery |
| `LOG_LEVEL` | No | `info` | Logging level |

## Testing

```bash
npm test
```

## License

MIT License. See [LICENSE](LICENSE) for details.
