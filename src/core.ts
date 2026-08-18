const METRIC_CATEGORIES = {
  engineering: ["commits", "prs", "reviews", "deploys", "incidents", "bugs", "features", "code_coverage", "build_time", "test_pass_rate"],
  sales: ["deals", "revenue", "pipeline", "leads", "conversions", "avg_deal_size", "win_rate", "quota_attainment", "calls", "demos"],
  support: ["tickets", "resolved", "avg_response_time", "csat", "nps", "escalations", "backlog", "first_contact_resolution", "sla_compliance"],
  marketing: ["impressions", "clicks", "ctr", "leads", "mqls", "sqls", "cac", "organic_traffic", "social_engagement", "content_views"],
  product: ["active_users", "sessions", "retention", "churn", "feature_adoption", "page_views", "bounce_rate", "time_on_site", "signups", "activations"],
  finance: ["revenue", "costs", "profit", "margin", "burn_rate", "runway", "arr", "mrr", "ltv", "arpu"],
};

function parseMetrics(data: any): { metrics: Record<string, Record<string, number[]>>; timeSeries: { date: string; values: Record<string, number> }[] } {
  const metrics: Record<string, Record<string, number[]>> = {};
  const timeSeries: { date: string; values: Record<string, number> }[] = [];

  if (Array.isArray(data)) {
    for (const entry of data) {
      const date = entry.date || entry.timestamp || entry.week || "";
      const values: Record<string, number> = {};
      for (const [key, val] of Object.entries(entry)) {
        if (typeof val === "number" && key !== "date" && key !== "timestamp") {
          values[key] = val;
          if (!metrics[guessCategory(key)]) metrics[guessCategory(key)] = {};
          if (!metrics[guessCategory(key)][key]) metrics[guessCategory(key)][key] = [];
          metrics[guessCategory(key)][key].push(val);
        }
      }
      if (date) timeSeries.push({ date, values });
    }
  } else if (typeof data === "object") {
    for (const [category, catMetrics] of Object.entries(data)) {
      if (typeof catMetrics === "object" && !Array.isArray(catMetrics)) {
        metrics[category] = {};
        for (const [key, val] of Object.entries(catMetrics as Record<string, any>)) {
          if (Array.isArray(val)) {
            metrics[category][key] = val.map(Number).filter(n => !isNaN(n));
          } else if (typeof val === "number") {
            metrics[category][key] = [val];
          }
        }
      }
    }
  }

  return { metrics, timeSeries };
}

function guessCategory(metricName: string): string {
  const lower = metricName.toLowerCase();
  for (const [category, keywords] of Object.entries(METRIC_CATEGORIES)) {
    if (keywords.some(kw => lower.includes(kw))) return category;
  }
  return "general";
}

function computeTrends(timeSeries: { date: string; values: Record<string, number> }[]): Record<string, { direction: string; change: number; current: number; previous: number }> {
  const trends: Record<string, { direction: string; change: number; current: number; previous: number }> = {};

  if (timeSeries.length < 2) return trends;

  const latest = timeSeries[timeSeries.length - 1];
  const previous = timeSeries[timeSeries.length - 2];

  for (const key of Object.keys(latest.values)) {
    const curr = latest.values[key];
    const prev = previous.values[key] || 0;
    const change = prev !== 0 ? ((curr - prev) / Math.abs(prev)) * 100 : 0;

    let direction = "stable";
    if (change > 5) direction = "up";
    else if (change < -5) direction = "down";

    trends[key] = {
      direction,
      change: Math.round(change * 10) / 10,
      current: curr,
      previous: prev,
    };
  }

  return trends;
}

function detectAnomalies(timeSeries: { date: string; values: Record<string, number> }[]): { metric: string; value: number; expected: number; deviation: number; type: string }[] {
  const anomalies: { metric: string; value: number; expected: number; deviation: number; type: string }[] = [];

  if (timeSeries.length < 3) return anomalies;

  const metricKeys = Object.keys(timeSeries[0].values);

  for (const key of metricKeys) {
    const values = timeSeries.map(ts => ts.values[key]).filter(v => v !== undefined);
    if (values.length < 3) continue;

    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    const variance = values.reduce((sum, v) => sum + (v - mean) ** 2, 0) / values.length;
    const stddev = Math.sqrt(variance);

    if (stddev === 0) continue;

    const latest = values[values.length - 1];
    const zScore = (latest - mean) / stddev;

    if (Math.abs(zScore) > 2) {
      const type = zScore > 0 ? "spike" : "drop";
      anomalies.push({
        metric: key,
        value: latest,
        expected: Math.round(mean * 100) / 100,
        deviation: Math.round(zScore * 100) / 100,
        type,
      });
    }
  }

  return anomalies.sort((a, b) => Math.abs(b.deviation) - Math.abs(a.deviation));
}

function generateInsights(
  trends: Record<string, { direction: string; change: number; current: number }>,
  anomalies: { metric: string; value: number; expected: number; type: string }[],
  metrics: Record<string, Record<string, number[]>>
): string[] {
  const insights: string[] = [];

  const significantTrends = Object.entries(trends)
    .filter(([, t]) => Math.abs(t.change) > 10)
    .sort(([, a], [, b]) => Math.abs(b.change) - Math.abs(a.change));

  for (const [metric, trend] of significantTrends.slice(0, 3)) {
    const direction = trend.direction === "up" ? "increased" : "decreased";
    insights.push(`${metric} ${direction} by ${Math.abs(trend.change)}% week-over-week (${trend.previous} -> ${trend.current})`);
  }

  for (const anomaly of anomalies.slice(0, 3)) {
    insights.push(`Anomaly detected in ${anomaly.metric}: ${anomaly.type} (${anomaly.value} vs expected ${anomaly.expected})`);
  }

  for (const [category, catMetrics] of Object.entries(metrics)) {
    const totalMetrics = Object.keys(catMetrics).length;
    const positiveMetrics = Object.entries(catMetrics).filter(([, vals]) => {
      const latest = vals[vals.length - 1];
      const prev = vals[vals.length - 2] || latest;
      return latest >= prev;
    }).length;

    if (totalMetrics > 2) {
      const healthScore = Math.round((positiveMetrics / totalMetrics) * 100);
      if (healthScore >= 70) {
        insights.push(`${category} performance is strong (${healthScore}% of metrics trending positive)`);
      } else if (healthScore <= 30) {
        insights.push(`${category} needs attention (${100 - healthScore}% of metrics trending negative)`);
      }
    }
  }

  return insights;
}

function buildReport(
  metrics: Record<string, Record<string, number[]>>,
  trends: Record<string, { direction: string; change: number; current: number }>,
  anomalies: { metric: string; value: number; type: string }[],
  insights: string[],
  reportTitle: string
): string {
  const lines: string[] = [];
  lines.push(`# ${reportTitle}`);
  lines.push(`Generated: ${new Date().toISOString().split("T")[0]}`);
  lines.push("");

  if (insights.length > 0) {
    lines.push("## Key Insights");
    for (const insight of insights) {
      lines.push(`- ${insight}`);
    }
    lines.push("");
  }

  for (const [category, catMetrics] of Object.entries(metrics)) {
    lines.push(`## ${category.charAt(0).toUpperCase() + category.slice(1)}`);
    lines.push("");

    const table = ["| Metric | Current | Previous | Change |", "|--------|---------|----------|--------|"];
    for (const [metric, values] of Object.entries(catMetrics)) {
      const current = values[values.length - 1] || 0;
      const previous = values[values.length - 2] || current;
      const trend = trends[metric];
      const arrow = trend?.direction === "up" ? "â†‘" : trend?.direction === "down" ? "â†“" : "â†’";
      const anomaly = anomalies.find(a => a.metric === metric);
      const flag = anomaly ? ` âš ï¸ ${anomaly.type}` : "";
      table.push(`| ${metric} | ${current} | ${previous} | ${arrow} ${trend?.change || 0}%${flag} |`);
    }
    lines.push(table.join("\n"));
    lines.push("");
  }

  if (anomalies.length > 0) {
    lines.push("## Anomalies Detected");
    for (const a of anomalies) {
      lines.push(`- **${a.metric}**: ${a.type} (value: ${a.value}, expected: ${a.expected})`);
    }
    lines.push("");
  }

  return lines.join("\n").trim();
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  let data: any = {};
  let reportTitle = "Weekly Report";

  try {
    const parsed = JSON.parse(input);
    reportTitle = parsed.reportTitle || parsed.title || "Weekly Report";
    data = parsed.data || parsed.metrics || parsed;
  } catch {
    reportTitle = "Weekly Report";
    data = { raw: input };
  }

  const { metrics, timeSeries } = parseMetrics(data);
  const trends = computeTrends(timeSeries);
  const anomalies = detectAnomalies(timeSeries);
  const insights = generateInsights(trends, anomalies, metrics);
  const report = buildReport(metrics, trends, anomalies, insights, reportTitle);

  return {
    status: "completed", input,
    reportTitle,
    report,
    trends,
    anomalies,
    insights,
    metricsSummary: Object.entries(metrics).map(([cat, m]) => ({
      category: cat,
      metricCount: Object.keys(m).length,
      metrics: Object.entries(m).map(([name, vals]) => ({
        name,
        latest: vals[vals.length - 1] || 0,
        count: vals.length,
      })),
    })),
    timestamp: new Date().toISOString(),
  };
}
