// Read-only cTrader Open API snapshot. Uses Node's built-in WebSocket client.
import { randomUUID } from 'node:crypto';
import { loadEnvFile } from 'node:process';
import { createInterface } from 'node:readline';
import { setTimeout as delay } from 'node:timers/promises';
import { parseArgs } from 'node:util';

const TIMEOUT_MS = 12_000;
const PRICE_SCALE = 100_000;
const DAY_MS = 86_400_000;
const PERIODS = {
  M15: { code: 7, duration: 900_000 },
  H1: { code: 9, duration: 3_600_000 },
  H4: { code: 10, duration: 14_400_000 },
  D1: { code: 12, duration: DAY_MS },
};
const VALIDATION_PERIODS = { M5: 5, ...Object.fromEntries(
  Object.entries(PERIODS).map(([name, period]) => [name, period.code]),
) };
const MESSAGE = {
  heartbeat: 51,
  errors: [50, 2142],
  appAuth: [2100, 2101],
  accounts: [2149, 2150],
  accountAuth: [2102, 2103],
  symbols: [2114, 2115],
  symbolDetails: [2116, 2117],
  subscribeSpots: [2127, 2128],
  spotEvent: 2131,
  trendbars: [2137, 2138],
};

function apiInteger(value) {
  if (typeof value === 'string' && /^\d+$/.test(value)) value = Number(value);
  return Number.isSafeInteger(value) && value >= 0 ? value : NaN;
}

function wireId(value) {
  if (typeof value === 'string' && /^[1-9]\d*$/.test(value)) return value;
  if (apiInteger(value) > 0) return value;
  throw new Error('cTrader returned an invalid account or symbol ID.');
}

class Connection {
  constructor(endpoint) {
    this.socket = new WebSocket(endpoint);
    this.socket.binaryType = 'arraybuffer';
    this.spots = new Map();
    this.validationSpots = new Map();
    this.pending = null;
    this.socket.addEventListener('message', ({ data }) => {
      try {
        this.receive(JSON.parse(typeof data === 'string' ? data : Buffer.from(data)));
      } catch {
        this.pending?.finish(new Error('cTrader returned an invalid JSON message.'));
      }
    });
    this.socket.addEventListener('close', () => {
      this.pending?.finish(new Error('cTrader closed the connection.'));
    });
  }

  async open() {
    await new Promise((resolve, reject) => {
      const finish = (error) => {
        clearTimeout(timer);
        this.socket.removeEventListener('open', opened);
        this.socket.removeEventListener('error', failed);
        this.socket.removeEventListener('close', failed);
        if (error) reject(error);
        else resolve();
      };
      const opened = () => finish();
      const failed = () => finish(new Error('Could not connect to the cTrader WebSocket. Check outbound TLS access to port 5036.'));
      const timer = setTimeout(failed, TIMEOUT_MS);
      this.socket.addEventListener('open', opened);
      this.socket.addEventListener('error', failed);
      this.socket.addEventListener('close', failed);
    });
    this.heartbeat = setInterval(() => {
      if (this.socket.readyState === WebSocket.OPEN) {
        this.socket.send(JSON.stringify({
          clientMsgId: randomUUID(), payloadType: MESSAGE.heartbeat, payload: {},
        }));
      }
    }, 10_000);
  }

  receive({ clientMsgId, payloadType, payload = {} }) {
    if (payloadType === MESSAGE.spotEvent) {
      const bid = apiInteger(payload.bid);
      const ask = apiInteger(payload.ask);
      const timestamp = apiInteger(payload.timestamp);
      if (payload.bid !== undefined && payload.ask !== undefined) {
        this.validationSpots.set(String(payload.symbolId), {
          source_ms: timestamp, bid: bid / PRICE_SCALE, ask: ask / PRICE_SCALE,
        });
      }
      if (bid > 0 && ask >= bid && timestamp > 0 && timestamp <= 8.64e15) {
        const id = String(wireId(payload.symbolId));
        if ((this.spots.get(id)?.sourceTimeMs ?? 0) > timestamp) return;
        this.spots.set(id, {
          bid: bid / PRICE_SCALE,
          ask: ask / PRICE_SCALE,
          sourceTimeMs: timestamp,
          observedAtUtc: new Date().toISOString(),
        });
      }
      return;
    }
    const pending = this.pending;
    if (!pending || (clientMsgId && clientMsgId !== pending.id)) return;
    if (MESSAGE.errors.includes(payloadType)) {
      const code = String(payload.errorCode ?? '');
      const safeCode = /^(?:[A-Z][A-Z_0-9]*|\d{1,6})$/.test(code) ? ` (${code})` : '';
      pending.finish(new Error(`cTrader rejected ${pending.operation}${safeCode}.`));
    } else if (payloadType === pending.responseType) {
      pending.finish(null, payload);
    }
  }

  request(operation, payload) {
    const [payloadType, responseType] = MESSAGE[operation];
    return new Promise((resolve, reject) => {
      const id = randomUUID();
      const finish = (error, response) => {
        clearTimeout(timer);
        this.pending = null;
        if (error) reject(error);
        else resolve(response);
      };
      const timer = setTimeout(() => finish(new Error(`cTrader timed out during ${operation}.`)), TIMEOUT_MS);
      this.pending = { id, operation, responseType, finish };
      try {
        this.socket.send(JSON.stringify({ clientMsgId: id, payloadType, payload }));
      } catch {
        finish(new Error(`Could not send ${operation} to cTrader.`));
      }
    });
  }

  close() {
    clearInterval(this.heartbeat);
    this.socket.close();
  }
}

function completedCandles(rows, cutoff, duration) {
  const byOpen = new Map();
  for (const row of rows) {
    const opened = apiInteger(row.utcTimestampInMinutes) * 60_000;
    if (opened + duration > cutoff) continue;
    const low = apiInteger(row.low);
    // cTrader may omit an optional zero delta in its JSON response.
    const high = low + apiInteger(row.deltaHigh ?? 0);
    const open = low + apiInteger(row.deltaOpen ?? 0);
    const close = low + apiInteger(row.deltaClose ?? 0);
    const tickVolume = apiInteger(row.volume);
    if (!(opened > 0 && low > 0 && high >= Math.max(open, close) && tickVolume > 0)) {
      throw new Error('cTrader returned an invalid completed candle.');
    }
    if (byOpen.has(opened)) throw new Error('cTrader returned duplicate candle timestamps.');
    byOpen.set(opened, {
      openedAtUtc: new Date(opened).toISOString(),
      open: open / PRICE_SCALE,
      high: high / PRICE_SCALE,
      low: low / PRICE_SCALE,
      close: close / PRICE_SCALE,
      tickVolume,
    });
  }
  return [...byOpen.entries()].sort(([a], [b]) => a - b).map(([, row]) => row);
}

async function snapshot(connection, accountId, symbols, count) {
  const selectedIds = symbols.map(({ symbolId }) => wireId(symbolId));
  const cutoff = Date.now();
  await connection.request('subscribeSpots', {
    ctidTraderAccountId: accountId,
    symbolId: selectedIds,
    subscribeToSpotTimestamp: true,
  });

  const series = [];
  for (const [index, symbol] of symbols.entries()) {
    const candles = {};
    for (const [name, { code, duration }] of Object.entries(PERIODS)) {
      // Leave room for a forming bar and market closures. Pace requests below 5/s.
      if (series.length || Object.keys(candles).length) await delay(250);
      const lookback = Math.max(4 * DAY_MS, (count + 3) * duration * 2);
      const result = await connection.request('trendbars', {
        ctidTraderAccountId: accountId,
        symbolId: selectedIds[index],
        period: code,
        fromTimestamp: cutoff - lookback,
        toTimestamp: cutoff,
        count: count + 1,
      });
      candles[name] = completedCandles(result.trendbar ?? [], cutoff, duration).slice(-count);
    }
    series.push({ symbol: symbol.symbolName, symbolId: selectedIds[index], candles });
  }
  const quoteDeadline = cutoff + TIMEOUT_MS;
  while (Date.now() < quoteDeadline && selectedIds.some((id) => !connection.spots.has(String(id)))) {
    if (connection.socket.readyState !== WebSocket.OPEN) break;
    await delay(100);
  }
  const captured = series.map((item) => ({
    ...item,
    quote: connection.spots.get(String(item.symbolId)) ?? null,
  }));
  return { candleCutoffUtc: new Date(cutoff).toISOString(), series: captured };
}

async function main() {
  const { values } = parseArgs({ options: {
    'app-only': { type: 'boolean' },
    'list-symbols': { type: 'boolean' },
    'symbol-schedule': { type: 'boolean' },
    'validation-stream': { type: 'boolean' },
    symbol: { type: 'string', multiple: true },
    bars: { type: 'string', default: '3' },
    demo: { type: 'boolean' },
    help: { type: 'boolean' },
  } });
  if (values.help) {
    console.log('Usage: node scripts/ctrader_feed.mjs [--app-only | --list-symbols | --symbol-schedule | --validation-stream] [--demo] [--symbol NAME]... [--bars 1..20]');
    return;
  }
  if (['app-only', 'list-symbols', 'symbol-schedule', 'validation-stream'].filter((mode) => values[mode]).length > 1) {
    throw new Error('Select only one output mode.');
  }
  const count = apiInteger(values.bars);
  if (!(count >= 1 && count <= 20)) throw new Error('--bars must be an integer from 1 to 20.');

  try {
    loadEnvFile(new URL('../.env', import.meta.url));
  } catch (error) {
    if (error.code !== 'ENOENT') throw new Error('Could not read the workspace .env file.');
  }
  const { CTRADER_ACCESS_TOKEN, CTRADER_ACCOUNT_ID } = process.env;
  const clientId = process.env.CTRADER_CLIENT_ID || process.env.CTRADERCLIENTID;
  const clientSecret = process.env.CTRADER_CLIENT_SECRET || process.env.CTRADERCLIENTSECRET;
  if (!clientId || !clientSecret) {
    throw new Error('Set CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET in .env.');
  }
  const environment = values.demo ? 'demo' : 'live';
  const connection = new Connection(`wss://${environment}.ctraderapi.com:5036`);
  try {
    await connection.open();
    await connection.request('appAuth', { clientId, clientSecret });
    console.error(`cTrader ${environment} application authenticated.`);
    if (values['app-only']) return;
    if (!CTRADER_ACCESS_TOKEN) throw new Error('Set CTRADER_ACCESS_TOKEN to a view-only token for the selected environment.');

    const accounts = await connection.request('accounts', { accessToken: CTRADER_ACCESS_TOKEN });
    if (![undefined, 0, '0', 'SCOPE_VIEW'].includes(accounts.permissionScope)) {
      throw new Error('Generate a view-only (accounts scope) cTrader token.');
    }
    const eligible = (accounts.ctidTraderAccount ?? []).filter((account) =>
      environment === 'live' ? account.isLive === true : (account.isLive ?? false) === false);
    const account = CTRADER_ACCOUNT_ID
      ? eligible.find((item) => String(item.ctidTraderAccountId) === CTRADER_ACCOUNT_ID)
      : eligible.length === 1 ? eligible[0] : undefined;
    if (!account) {
      if (eligible.length > 1 && !CTRADER_ACCOUNT_ID) {
        throw new Error(`Select a ${environment} account with CTRADER_ACCOUNT_ID. Eligible IDs: ${eligible.map((item) => wireId(item.ctidTraderAccountId)).join(', ')}.`);
      }
      throw new Error(`The token did not grant access to the selected ${environment} account.`);
    }
    const accountId = wireId(account.ctidTraderAccountId);
    await connection.request('accountAuth', { ctidTraderAccountId: accountId, accessToken: CTRADER_ACCESS_TOKEN });
    const { symbol: symbols = [] } = await connection.request('symbols', {
      ctidTraderAccountId: accountId, includeArchivedSymbols: false,
    });
    if (values['list-symbols']) {
      console.log(JSON.stringify(symbols.map(({ symbolName, symbolId }) => ({ symbolName, symbolId })), null, 2));
      return;
    }
    const names = [...new Set(values.symbol ?? ['EURUSD', 'XAUUSD', 'BTCUSD', 'SPX500'])];
    // Keep journal and calendar keys stable on the Spotware demo account.
    if (environment === 'demo' && names.includes('SPX500') &&
        !symbols.some(s => s.symbolName === 'SPX500')) {
      const index = symbols.find(s => s.symbolName === 'US 500');
      if (index) symbols.push({ ...index, symbolName: 'SPX500' });
    }
    if (values['validation-stream']) {
      await validationStream(connection, accountId, names, symbols);
      return;
    }
    const selected = names.map((name) => {
      const symbol = symbols.find(({ symbolName }) => symbolName === name);
      if (!symbol) throw new Error('A requested symbol is unavailable. Run with --list-symbols to check exact broker names.');
      return symbol;
    });
    if (values['symbol-schedule']) {
      const { symbol: details = [] } = await connection.request('symbolDetails', {
        ctidTraderAccountId: accountId,
        symbolId: selected.map(({ symbolId }) => wireId(symbolId)),
      });
      const schedules = selected.map(({ symbolName, symbolId }) => {
        const detail = details.find((row) => String(row.symbolId) === String(symbolId));
        if (!detail) throw new Error(`cTrader returned no symbol details for ${symbolName}.`);
        const { scheduleTimeZone, schedule, holiday } = detail;
        return { symbolName, symbolId, scheduleTimeZone: scheduleTimeZone ?? null,
          schedule: schedule ?? [], holiday: holiday ?? [] };
      });
      console.log(JSON.stringify({ provider: 'cTrader', environment, broker: account.brokerTitleShort ?? null,
        capturedAtUtc: new Date().toISOString(), symbols: schedules }, null, 2));
      return;
    }
    const { candleCutoffUtc, series } = await snapshot(connection, accountId, selected, count);
    const complete = series.every(({ quote, candles }) =>
      quote && Object.values(candles).every((rows) => rows.length === count));
    console.log(JSON.stringify({ provider: 'cTrader', environment, candleCutoffUtc, complete, series }, null, 2));
    if (!complete) {
      console.error('Snapshot is incomplete. Check market hours, quote availability, and candle coverage.');
      process.exitCode = 1;
    }
  } finally {
    connection.close();
  }
}

async function validationStream(connection, accountId, names, symbols) {
  const ids = new Map(symbols.filter(({ symbolName }) => names.includes(symbolName))
    .map(({ symbolName, symbolId }) => [symbolName, wireId(symbolId)]));
  if (ids.size) {
    await connection.request('subscribeSpots', {
      ctidTraderAccountId: accountId, symbolId: [...ids.values()], subscribeToSpotTimestamp: true,
    });
  }
  const input = createInterface({ input: process.stdin });
  const closed = () => input.close();
  connection.socket.addEventListener('close', closed, { once: true });
  try {
    for await (const line of input) {
      const plans = JSON.parse(line);
      const rows = [];
      for (const { symbol, timeframe, from_ms, count, quote_only } of plans) {
        const row = { symbol, timeframe, candles: [] };
        rows.push(row);
        if (!ids.has(symbol)) {
          row.error = 'Symbol is unavailable on the authenticated cTrader account.';
          continue;
        }
        if (quote_only) continue;
        const period = VALIDATION_PERIODS[timeframe];
        if (!period || !Number.isSafeInteger(from_ms) || !Number.isSafeInteger(count)) {
          throw new Error('Invalid validation history request.');
        }
        if (rows.length > 1) await delay(250);
        const requested_ms = Date.now();
        try {
          const response = await connection.request('trendbars', {
            ctidTraderAccountId: accountId, symbolId: ids.get(symbol), period,
            fromTimestamp: from_ms, toTimestamp: requested_ms, count,
          });
          const received_ms = Date.now();
          row.candles = (response.trendbar ?? []).map((bar) => {
            const low = apiInteger(bar.low);
            return {
              open_ms: apiInteger(bar.utcTimestampInMinutes) * 60_000,
              low: low / PRICE_SCALE,
              open: (low + apiInteger(bar.deltaOpen ?? 0)) / PRICE_SCALE,
              high: (low + apiInteger(bar.deltaHigh ?? 0)) / PRICE_SCALE,
              close: (low + apiInteger(bar.deltaClose ?? 0)) / PRICE_SCALE,
              tick_volume: apiInteger(bar.volume), requested_ms, received_ms,
            };
          });
        } catch (error) {
          row.error = error.message;
        }
      }
      if (connection.socket.readyState !== WebSocket.OPEN) throw new Error('cTrader connection was interrupted.');
      for (const row of rows) row.quote = connection.validationSpots.get(String(ids.get(row.symbol))) ?? null;
      console.log(JSON.stringify(rows));
    }
  } finally {
    connection.socket.removeEventListener('close', closed);
    input.close();
  }
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
