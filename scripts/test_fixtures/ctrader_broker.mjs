import assert from 'node:assert/strict';

class BrokerSocket extends EventTarget {
  static OPEN = 1;
  readyState = BrokerSocket.OPEN;

  constructor(endpoint) {
    super();
    assert.equal(endpoint, 'wss://demo.ctraderapi.com:5036');
    queueMicrotask(() => this.dispatchEvent(new Event('open')));
  }

  send(text) {
    const { payloadType, payload, clientMsgId } = JSON.parse(text);
    const reply = (type, data = {}, id = clientMsgId) => {
      this.dispatchEvent(new MessageEvent('message', {
        data: JSON.stringify({ payloadType: type, payload: data, clientMsgId: id }),
      }));
    };
    queueMicrotask(() => {
      switch (payloadType) {
        case 2100:
          assert.deepEqual(payload, { clientId: 'test-app', clientSecret: 'test-secret' });
          reply(2101);
          break;
        case 2149:
          assert.equal(payload.accessToken, 'test-token');
          reply(2150, { permissionScope: 'SCOPE_VIEW', ctidTraderAccount: [
            { ctidTraderAccountId: 42, isLive: false, brokerTitleShort: 'Test Broker' }] });
          break;
        case 2102:
          assert.equal(payload.ctidTraderAccountId, 42);
          reply(2103);
          break;
        case 2114:
          reply(2115, { symbol: [{ symbolName: 'EURUSD', symbolId: '7' }] });
          break;
        case 2116:
          assert.deepEqual(payload, { ctidTraderAccountId: 42, symbolId: ['7'] });
          reply(2117, { symbol: [{ symbolId: 7, scheduleTimeZone: 'America/New_York',
            schedule: [{ startSecond: 61200, endSecond: 489600 }],
            holiday: [{ holidayId: 1, name: 'Test Holiday', scheduleTimeZone: 'UTC',
              holidayDate: 20812, isRecurring: false, startSecond: 64800, endSecond: 86400 }] }] });
          break;
        case 2127:
          assert.deepEqual(payload.symbolId, ['7']);
          reply(2128);
          reply(2131, { symbolId: 7, bid: 110001, ask: 110002, timestamp: Date.now() }, null);
          break;
        case 2137: {
          const minutes = new Map([[5, 5], [7, 15], [9, 60], [10, 240], [12, 1440]]).get(payload.period);
          assert.ok(minutes);
          const current = Math.floor(payload.toTimestamp / 60000 / minutes) * minutes;
          reply(2138, { trendbar: [{ utcTimestampInMinutes: current - minutes, low: '110000',
            deltaHigh: 5, deltaClose: 4, volume: '13' }] });
          break;
        }
        case 51:
          break;
        default:
          assert.fail('Unexpected broker request');
      }
    });
  }

  close() {
    this.readyState = 3;
    this.dispatchEvent(new Event('close'));
  }
}

globalThis.WebSocket = BrokerSocket;
