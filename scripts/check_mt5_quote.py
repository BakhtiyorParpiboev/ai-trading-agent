"""Read one quote from a locally signed-in OANDA Global Markets MT5 demo."""

import argparse
import json
import math
from datetime import datetime, timezone


DEMO_TRADE_MODE = 0  # MetaTrader ACCOUNT_TRADE_MODE_DEMO


def read_quote(mt5, symbol):
    if not mt5.initialize():
        raise RuntimeError(f'MT5 connection failed (code {mt5.last_error()[0]}).')

    try:
        terminal = mt5.terminal_info()
        if terminal is None or not terminal.connected:
            raise RuntimeError('Open MT5 Desktop and confirm it is connected.')

        account = mt5.account_info()
        if (account is None or account.trade_mode != DEMO_TRADE_MODE
                or account.server != 'OANDA_Global-Demo-1'):
            raise RuntimeError('Sign in to the OANDA_Global-Demo-1 demo in MT5 Desktop.')

        tick = mt5.symbol_info_tick(symbol)
        observed_at = datetime.now(timezone.utc)
        if tick is None:
            raise RuntimeError(f'No tick for {symbol}. Check the exact symbol in MT5 Market Watch.')
        if not (math.isfinite(tick.bid) and math.isfinite(tick.ask) and 0 < tick.bid <= tick.ask):
            raise RuntimeError(f'{symbol} returned an invalid bid or ask.')
        if not tick.time_msc or tick.time_msc < 0:
            raise RuntimeError(f'{symbol} returned no usable tick timestamp.')

        try:
            datetime.fromtimestamp(tick.time_msc / 1000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as error:
            raise RuntimeError(f'{symbol} returned an out-of-range tick timestamp.') from error

        return {
            'symbol': symbol,
            'bid': tick.bid,
            'ask': tick.ask,
            'tick_time_msc': tick.time_msc,
            'observed_at_utc': observed_at.isoformat(timespec='milliseconds'),
        }
    finally:
        mt5.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--symbol', default='EURUSD', help='Exact symbol from MT5 Market Watch.')
    args = parser.parse_args()

    try:
        import MetaTrader5 as mt5
    except ImportError:
        parser.exit(
            1,
            'On the Windows computer running MT5 Desktop, install the package '
            'with "py -m pip install MetaTrader5".\n',
        )

    try:
        quote = read_quote(mt5, args.symbol)
    except RuntimeError as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(quote, indent=2))


if __name__ == '__main__':
    main()
