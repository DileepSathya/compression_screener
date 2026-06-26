import pandas as pd
from src.configurations.config import config_manager


class CMPBacktester:
    def __init__(self, lookback=20, percentile_threshold=20, move_threshold=1.5):
        self.lookback = lookback
        self.percentile_threshold = percentile_threshold
        self.move_threshold = move_threshold
        self.df = self._load_data()
        self._prepare_data()

    def _load_data(self):
        file_path = config_manager.json_file_path()
        df = pd.read_json(file_path)
        df = df.sort_values(["symbol", "date"]).copy()
        df["range"] = ((df["high"] - df["low"]) / df["low"]) * 100
        return df

    @staticmethod
    def _rolling_percentile_rank(series):
        current_value = series.iloc[-1]
        past_values = series.iloc[:-1]
        return (past_values <= current_value).sum() / len(past_values) * 100

    def _prepare_data(self):
        self.df["percentile_rank"] = (
            self.df.groupby("symbol")["range"]
            .transform(
                lambda x: x.rolling(window=self.lookback + 1).apply(
                    self._rolling_percentile_rank, raw=False
                )
            )
        )
        self.df["d-1_percentile_rank"] = self.df.groupby("symbol")["percentile_rank"].shift(1)
        self.df["next_day_range"] = self.df.groupby("symbol")["range"].shift(-1)

    def generate_signals(self):
        return self.df[
            (self.df["percentile_rank"].notna())
            & (self.df["d-1_percentile_rank"].notna())
            & (self.df["percentile_rank"] <= self.percentile_threshold)
            & (self.df["d-1_percentile_rank"] <= self.percentile_threshold)
        ].copy()

    def summary(self):
        signals = self.generate_signals()
        overall = {
            "percentile_threshold": self.percentile_threshold,
            "lookback": self.lookback,
            "total_signals": len(signals),
            "avg_next_day_range": signals["next_day_range"].mean(),
            "max_next_day_range": signals["next_day_range"].max(),
            "min_next_day_range": signals["next_day_range"].min(),
            "avg_compression_range": signals["range"].mean(),
        }

        def symbol_stats(grp):
            return pd.Series(
                {
                    "signals": len(grp),
                    "avg_compression_%": grp["range"].mean(),
                    "avg_next_day_%": grp["next_day_range"].mean(),
                    "max_next_day_%": grp["next_day_range"].max(),
                    "min_next_day_%": grp["next_day_range"].min(),
                    f"count_>_{self.move_threshold}%": (grp["next_day_range"] > self.move_threshold).sum(),
                    f"count_<={self.move_threshold}%": (grp["next_day_range"] <= self.move_threshold).sum(),
                    f"%_above_{self.move_threshold}": (grp["next_day_range"] > self.move_threshold).mean() * 100,
                }
            )

        symbol_summary = (
            signals.groupby("symbol")
            .apply(symbol_stats)
            .reset_index()
            .sort_values("avg_next_day_%", ascending=False)
        )
        numeric_cols = symbol_summary.select_dtypes(include="number").columns
        symbol_summary[numeric_cols] = symbol_summary[numeric_cols].round(2)
        return signals, overall, symbol_summary


def run_backtest():
    backtester = CMPBacktester()
    signals, overall, symbol_summary = backtester.summary()
    print(signals[["symbol", "date", "range"]].sort_values("date").to_string(index=False))
    print("\n=== Overall Backtest Summary ===")
    print(f"percentile_threshold : {overall['percentile_threshold']}")
    print(f"lookback             : {overall['lookback']}")
    print(f"Total signals        : {overall['total_signals']}")
    print(f"Avg next day range   : {overall['avg_next_day_range']:.2f}%")
    print(f"Max next day range   : {overall['max_next_day_range']:.2f}%")
    print(f"Min next day range   : {overall['min_next_day_range']:.2f}%")
    print(f"Avg compression range: {overall['avg_compression_range']:.2f}%")
    print("\n=== Per Symbol Summary ===")
    print(symbol_summary.to_string(index=False))
    return signals, overall, symbol_summary


if __name__ == "__main__":
    run_backtest()