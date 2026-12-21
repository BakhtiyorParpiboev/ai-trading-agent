// Fetch deep H1 history for EURUSD and XAUUSD via the read-only cTrader
// validation-stream protocol (demo endpoint) and write it to JSON.
// Usage: node scripts/fetch_history.mjs <out.json> [--hours N]
import { spawn } from 'node:child_process';
import { writeFileSync } from 'node:fs';

const out = process.argv[2];
if (!out) throw new Error('Usage: node scripts/fetch_history.mjs <out.json> [--hours N]');
const hoursIdx = process.argv.indexOf('--hours');
const hours = hoursIdx >= 0 ? Number(process.argv[hoursIdx + 1]) : 5000;

const symbols = ['EURUSD', 'XAUUSD'];
const child = spawn('node', [
  'scripts/ctrader_feed.mjs', '--validation-stream', '--demo',
  ...symbols.flatMap((s) => ['--symbol', s]),
], { stdio: ['pipe', 'pipe', 'inherit'] });

let buffer = '';
const results = {};
child.stdout.on('data', (d) => {
  buffer += d.toString();
  let nl;
  while ((nl = buffer.indexOf('\n')) >= 0) {
    const line = buffer.slice(0, nl);
    buffer = buffer.slice(nl + 1);
    if (!line.trim()) continue;
    const rows = JSON.parse(line);
    for (const r of rows) {
      if (r.error) throw new Error(`${r.symbol} ${r.timeframe}: ${r.error}`);
      results[r.symbol] = { candles: r.candles, quote: r.quote };
    }
    finish();
  }
});

function finish() {
  if (Object.keys(results).length < symbols.length) return;
  const cutoff = Date.now();
  writeFileSync(out, JSON.stringify({ provider: 'cTrader', environment: 'demo',
    fetchedAtUtc: new Date(cutoff).toISOString(), timeframe: 'H1', series: results }, null, 0));
  for (const s of symbols) {
    const c = results[s].candles;
    console.error(`${s}: ${c.length} H1 candles, ${new Date(c[0].open_ms).toISOString()} .. ${new Date(c.at(-1).open_ms).toISOString()}`);
  }
  child.stdin.end();
  child.kill();
  process.exit(0);
}

const now = Date.now();
const plan = symbols.map((s) => ({
  symbol: s, timeframe: 'H1', from_ms: now - hours * 3600_000, count: 5000, quote_only: false,
}));
// Allow the app auth + account auth + spot subscription to settle.
setTimeout(() => { child.stdin.write(JSON.stringify(plan) + '\n'); }, 3500);
setTimeout(() => { console.error('TIMEOUT: no response'); child.kill(); process.exit(1); }, 70000);
