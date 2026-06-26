import pandas as pd
from src.configurations.config import config_manager
from src.components.compression_screener_backtest_2 import CMPBacktester


class CMPScreener:

    def __init__(self, lookback=20, percentile_threshold=20):
        self.lookback = lookback
        self.percentile_threshold = percentile_threshold

        self.df = self._load_data()
        self._prepare_data()

    def _load_data(self):
        file_path = config_manager.json_file_path()
        df = pd.read_json(file_path)
        df = df.sort_values(['symbol', 'date']).copy()
        df['range'] = ((df['high'] - df['low']) / df['low']) * 100
        return df

    def _rolling_percentile_rank(self, series):
        current_value = series.iloc[-1]
        past_values = series.iloc[:-1]
        return (past_values <= current_value).sum() / len(past_values) * 100

    def _prepare_data(self):
        self.df['percentile_rank'] = (
            self.df.groupby('symbol')['range']
            .transform(lambda x: x.rolling(self.lookback + 1)
                       .apply(self._rolling_percentile_rank, raw=False))
        )

        self.df["d-1_percentile_rank"] = (
            self.df.groupby('symbol')['percentile_rank'].shift(1)
        )

        self.df['next_day_range'] = (
            self.df.groupby('symbol')['range'].shift(-1)
        )
        self.df['avg_lookback_volume'] = (
            self.df.groupby('symbol')['volume']
            .transform(lambda x: x.rolling(self.lookback).mean())
        )
        self.df['d-1_volume'] = self.df.groupby('symbol')['volume'].shift(1)
        self.df['d-2_volume'] = self.df.groupby('symbol')['volume'].shift(2)


    def generate_signals(self):
        candle_range = self.df['high'] - self.df['low']
        close_pos    = self.df['close'] - self.df['low']


        signals = self.df[
            (self.df['percentile_rank'].notna()) &
            (self.df['d-1_percentile_rank'].notna()) &
            (self.df['percentile_rank'] <= self.percentile_threshold) &
            (self.df['d-1_percentile_rank'] <= self.percentile_threshold) &
            (
                (self.df['volume'] > self.df['avg_lookback_volume']) |
                (
                    (self.df['volume'] > self.df['d-1_volume']) &
                    (self.df['volume'] > self.df['d-2_volume'])
                )
            )#&((close_pos>candle_range*0.75)|(close_pos<candle_range*0.25))
        ].copy()

        signals['date'] = pd.to_datetime(signals['date'])
        signals[['date','symbol']].sort_values('date').to_csv("output.csv")

        latest_date = signals['date'].max()
        latest = signals[signals['date'] == latest_date].copy()
        latest = latest[
            ['symbol', 'date', 'range', 'percentile_rank', 'd-1_percentile_rank']
        ].sort_values('symbol')



        print("\n=== Latest Date Signals ===")
        print(latest.to_string(index=False))

        backtester = CMPBacktester(
            lookback=self.lookback, percentile_threshold=self.percentile_threshold
        )
        _, _, symbol_summary = backtester.summary()
        filtered_symbol_summary = symbol_summary[
            symbol_summary['symbol'].isin(latest['symbol'].unique())
        ].copy()

        print("\n=== Per Symbol Backtest Summary (Latest Signal Symbols) ===")
        if filtered_symbol_summary.empty:
            print("No matching symbols found in backtest summary.")
        else:
            print(filtered_symbol_summary.to_string(index=False))

        return latest