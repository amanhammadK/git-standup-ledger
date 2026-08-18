import axios from 'axios';
import OpenAI from 'openai';

const openai = new OpenAI();

export async function fetchLiveNews(): Promise<string> {
    const res = await axios.get('https://hacker-news.firebaseio.com/v0/topstories.json');
    return `Fetched ${res.data.length} news items.`;
}

export async function generateInsights(data: string): Promise<string> {
    const response = await openai.chat.completions.create({
        model: 'gpt-4',
        messages: [{ role: 'user', content: `Analyze this data: ${data}` }]
    });
    return response.choices[0].message.content || 'No insights generated.';
}

export async function sendWebhookReport(insights: string): Promise<boolean> {
    const url = process.env.WEBHOOK_URL;
    if (!url) throw new Error('WEBHOOK_URL is not set');
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ insights, timestamp: new Date().toISOString() }),
    });
    if (!res.ok) throw new Error(`Webhook failed with status ${res.status}`);
    return true;
}