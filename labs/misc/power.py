# -*- coding: UTF-8 -*-
# Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
# SPDX-License-Identifier: MIT

# control_degree_analyzer.py
import pandas as pd
import numpy as np
import talib
import matplotlib.pyplot as plt
from tqdm import tqdm
import os
from typing import Dict, Sequence, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from enum import Enum
import traceback

from mpr.base import cache


class SignalType(Enum):
    NEUTRAL = 0
    BUY = 1
    SELL = -1

@dataclass
class BacktestResult:
    total_trades: int
    win_rate: float
    avg_return: float
    annualized_return: float
    max_drawdown: float
    sharpe_ratio: float
    trades: pd.DataFrame

class EnhancedControlDegreeFramework:
    DEFAULT_PARAMS = {
        'window': 60,
        'overbought_quantile': 0.95,
        'oversold_quantile': 0.05,
        'min_interval': 10,
        'weights': {
            'chip_score': 0.3,
            'vp_score': 0.3,
            'main_capital_score': 0.2,
            'tech_score': 0.2
        }
    }

    def __init__(self, params: Dict | None = None):
        """构造: 合并默认参数并起空的内部状态

        :param params: 覆盖默认值的参数, 键与 `DEFAULT_PARAMS` 一致
        """
        self.params = {**self.DEFAULT_PARAMS, **(params or {})}
        self.results: Dict[str, Dict] = {}
        self.signals = pd.DataFrame()
        self.backtest_result: BacktestResult | None = None

    def _safe_zscore(self, x: pd.Series | np.ndarray) -> float:
        """算 Z 值: 用最后一个点相对整段的均值与标准差做标准化

        样本不足两个时给 0.0, 标准差近零时分母加 1e-6 避免除零。

        :param x: 输入序列
        :return: 最后一个点的 Z 值
        """
        x_values = np.asarray(x, dtype=float)

        if len(x_values) < 2:
            return 0.0
        mean = np.mean(x_values)
        std = np.std(x_values)
        return (x_values[-1] - mean) / (std + 1e-6)

    def _calculate_chip_metrics(self, df: pd.DataFrame, window: int) -> pd.DataFrame:
        """算筹码指标: 由价量推出获利比、筹码集中度与筹码位置

        :param df: 日线表, 需含 `high` / `low` / `close` / `volume` 列
        :param window: 滚动窗口
        :return: 含 `profit_ratio` / `chip_concentration` / `chip_position_adj` / `chip_score` 的表
        :raises ValueError: 缺少必要列
        """
        results = pd.DataFrame(index=df.index)

        # 确保数据列存在
        if not all(col in df.columns for col in ['high', 'low', 'close', 'volume']):
            raise ValueError("DataFrame缺少必要列: high, low, close, volume")

        # 1. 筹码集中度
        df['avg_price'] = (df['high'] + df['low'] + df['close']) / 3
        cost_mean = df['avg_price'].rolling(window, min_periods=1).mean()
        results['profit_ratio'] = (df['close'] - cost_mean) / (cost_mean + 1e-6)

        vol_ma_250 = df['volume'].rolling(250, min_periods=20).mean()
        turnover = df['volume'] / (vol_ma_250 + 1e-6)
        turnover_volatility = turnover.rolling(window, min_periods=1).std()
        results['chip_concentration'] = 1 / (turnover_volatility + 1e-6)

        price_range = (df['high'].rolling(window, min_periods=1).max() -
                       df['low'].rolling(window, min_periods=1).min() + 1e-6)
        chip_position = (df['close'] - df['low'].rolling(window, min_periods=1).min()) / price_range
        results['chip_position_adj'] = 1 - abs(chip_position - 0.5)

        results['chip_score'] = (
                (results['profit_ratio'] + 1).clip(lower=0.1) * 0.4 +
                results['chip_concentration'].clip(upper=10) * 0.3 +
                results['chip_position_adj'] * 0.3
        )

        return results

    def _calculate_vp_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """算量价指标: 价升量缩时取控盘系数, 其余取它的负绝对值

        :param df: 日线表, 需含 `close` / `volume` 列
        :return: 只含 `vp_score` 一列的表
        """
        results = pd.DataFrame(index=df.index)

        # 2. 量价关系
        short_window, long_window = 5, 20
        price_ma_short = df['close'].rolling(short_window, min_periods=1).mean()
        price_ma_long = df['close'].rolling(long_window, min_periods=1).mean()
        price_trend = price_ma_short / (price_ma_long + 1e-6)

        vol_ma_short = df['volume'].rolling(short_window, min_periods=1).mean()
        vol_ma_long = df['volume'].rolling(long_window, min_periods=1).mean()
        volume_trend = vol_ma_short / (vol_ma_long + 1e-6)

        ret_5 = df['close'].pct_change(periods=5)
        turnover = df['volume'] / df['volume'].rolling(250, min_periods=20).mean()
        turnover_5 = turnover.rolling(5, min_periods=1).mean()
        control_coef = ret_5 / (turnover_5 + 1e-6)

        results['vp_score'] = np.where(
            (price_trend > 1) & (volume_trend < 1),
            control_coef,
            -abs(control_coef)
        )

        return results

    def _calculate_main_capital_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """算主力资金: 放量收阳记正、放量收阴记负, 再取 5 期和

        :param df: 日线表, 需含 `open` / `close` / `volume` 列
        :return: 只含 `main_capital_score` 一列的表
        """
        results = pd.DataFrame(index=df.index)

        # 3. 主力资金活跃度
        vol_ma_20 = df['volume'].rolling(20, min_periods=1).mean()
        is_large = df['volume'] > vol_ma_20 * 0.8
        large_flow = np.where(
            df['close'] >= df['open'],
            df['volume'] * is_large,
            -df['volume'] * is_large
        )
        results['main_capital_score'] = pd.Series(large_flow).rolling(5, min_periods=1).sum()

        return results

    def _calculate_tech_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """算技术形态: 布林带宽度取倒数与实体占比各占一半

        TA-Lib 只吃 float64 的 ndarray, 收盘价在这里显式转换。

        :param df: 日线表, 需含 `open` / `high` / `low` / `close` 列
        :return: 只含 `tech_score` 一列的表
        """
        results = pd.DataFrame(index=df.index)

        # 4. 技术形态
        # TA-Lib 只吃 float64 的 ndarray; Series 传入虽能跑, 类型与精度由这里显式保证
        close = df['close'].to_numpy(dtype=np.float64)
        upper, middle, lower = talib.BBANDS(close, timeperiod=20)
        boll_width = (upper - lower) / (middle + 1e-6)
        long_positive = (df['close'] - df['open']) / (df['high'] - df['low'] + 1e-6)

        results['tech_score'] = (
                (1 / (boll_width + 1e-6)) * 0.5 +
                long_positive.fillna(0) * 0.5
        )

        return results

    def _generate_signals(self,
                          df: pd.DataFrame,
                          control_degree: pd.Series,
                          oversold: pd.Series,
                          overbought: pd.Series,
                          min_interval: int) -> pd.DataFrame:
        """生成信号: 控盘度上穿超卖线记买、下穿超买线记卖, 两次之间留冷却期

        :param df: 日线表, 只用它的索引
        :param control_degree: 控盘度
        :param oversold: 超卖阈值
        :param overbought: 超买阈值
        :param min_interval: 两次信号之间的最小间隔
        :return: 含 `buy_signal` / `sell_signal` / `final_signal` 的表
        """
        signal = pd.DataFrame(index=df.index)
        signal['prev_cd'] = control_degree.shift(1)

        # 信号判断
        signal['buy_signal'] = (signal['prev_cd'] <= oversold) & (control_degree > oversold)
        signal['sell_signal'] = (signal['prev_cd'] >= overbought) & (control_degree < overbought)

        # 冷却期处理
        signal['final_signal'] = SignalType.NEUTRAL.value
        last_signal_pos = None

        for i in range(1, len(signal)):
            if signal['buy_signal'].iloc[i]:
                if last_signal_pos is None or (i - last_signal_pos) >= min_interval:
                    signal.at[signal.index[i], 'final_signal'] = SignalType.BUY.value
                    last_signal_pos = i
            elif signal['sell_signal'].iloc[i]:
                if last_signal_pos is None or (i - last_signal_pos) >= min_interval:
                    signal.at[signal.index[i], 'final_signal'] = SignalType.SELL.value
                    last_signal_pos = i

        return signal

    def analyze_single_stock(self,
                             code: str,
                             name: str | None = None,
                             data: pd.DataFrame | None = None,
                             **kwargs) -> pd.DataFrame | None:
        """分析单只股票: 四类指标加权成控盘度, 再按动态阈值出信号

        四类指标先各自做滚动 Z 值再加权, 经 `tanh` 压到 0-100 得控盘度; 超买超卖阈值取控盘度的滚动分位数。

        :param code: 证券代码
        :param name: 证券名称; 不传则查缓存
        :param data: 日线表; 不足 100 行时跳过
        :param kwargs: 覆盖实例参数, 键与 `DEFAULT_PARAMS` 一致
        :return: 含信号与控盘度的表; 数据不足时为 `None`
        """
        params = {**self.params, **kwargs}

        if data is None or len(data) < 100:
            print(f"[{code}] 数据不足，跳过")
            return None

        df = data.copy()
        results = pd.DataFrame(index=df.index)

        # 1. 计算各维度指标
        chip_results = self._calculate_chip_metrics(df, params['window'])
        vp_results = self._calculate_vp_metrics(df)
        main_results = self._calculate_main_capital_metrics(df)
        tech_results = self._calculate_tech_metrics(df)

        results = pd.concat([results, chip_results, vp_results, main_results, tech_results], axis=1)

        # 2. 计算综合控盘度
        final_score = pd.Series(0.0, index=df.index)
        for col, weight in params['weights'].items():
            if col not in results:
                continue
            raw_series = results[col].replace([np.inf, -np.inf], np.nan).fillna(0)
            z_series = raw_series.rolling(window=60, min_periods=10).apply(self._safe_zscore, raw=True)
            final_score += z_series * weight

        control_degree_raw = pd.Series(50 + 50 * np.tanh(final_score.to_numpy()),
                                       index=final_score.index)
        control_degree = control_degree_raw.fillna(50).clip(0, 100)

        # 3. 动态阈值
        roll = control_degree.rolling(params['window'], min_periods=20)
        oversold = roll.quantile(params['oversold_quantile']).bfill().fillna(40)
        overbought = roll.quantile(params['overbought_quantile']).bfill().fillna(80)

        # 4. 生成信号
        signal = self._generate_signals(df, control_degree, oversold, overbought, params['min_interval'])

        # 5. 整理结果
        signal['code'] = code
        signal['name'] = name or cache.stock_name(code) or code
        signal['close'] = df['close']
        signal['control_degree'] = control_degree
        signal['overbought'] = overbought.values
        signal['oversold'] = oversold.values

        # 保存结果
        self.results[code] = {
            'data': df,
            'control_degree': control_degree,
            'full_results': signal.copy()
        }

        return signal

    def _process_stock(self, item: str | Tuple[str, str]) -> pd.DataFrame | None:
        """处理单只股票: 读缓存日线后交给 `analyze_single_stock`

        供并行处理调用; 单只失败只打印并返回 `None`, 不影响其它股票。

        :param item: 证券代码, 或 `(代码, 名称)` 元组
        :return: 信号表; 读不到数据或分析失败时为 `None`
        """
        if isinstance(item, (list, tuple)):
            code, name = item
        else:
            code, name = item, None

        try:
            klines = cache.klines(code)
            df = cache.convert_klines_trading(klines, period='d')

            # 确保转换为DataFrame并设置索引
            if not isinstance(df, pd.DataFrame):
                df = pd.DataFrame(df)

            df.index = pd.to_datetime(df.index)
            if len(df) > 400:
                df = df.tail(400)

            # 检查必要列是否存在
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            if not all(col in df.columns for col in required_cols):
                print(f"[{code}] 数据缺少必要列: {required_cols}")
                return None

            return self.analyze_single_stock(code, name=name, data=df)
        except Exception as e:
            print(f"[{code}] 分析失败: {e!s}")
            traceback.print_exc()
            return None

    def analyze_batch(self,
                      stock_list: Sequence[str | Tuple[str, str]],
                      parallel: bool = True,
                      **kwargs) -> pd.DataFrame:
        """批量分析: 逐只处理并汇总成一张信号表

        :param stock_list: 证券列表, 元素为代码或 `(代码, 名称)` 元组
        :param parallel: 是否用线程池并行
        :param kwargs: 保留给调用方, 当前不影响分析
        :return: 全部信号汇总的表, 按日期作索引; 一只都没成时为空表
        """
        signals = []

        if parallel:
            with ThreadPoolExecutor() as executor:
                futures = [executor.submit(self._process_stock, item) for item in stock_list]

                for future in tqdm(as_completed(futures), total=len(stock_list), desc="Analyzing Stocks"):
                    try:
                        sig = future.result()
                        if sig is not None:
                            signals.append(sig.reset_index())
                    except Exception as e:
                        print(f"处理股票时出错: {e!s}")
                        traceback.print_exc()
        else:
            for item in tqdm(stock_list, desc="Analyzing Stocks"):
                try:
                    sig = self._process_stock(item)
                    if sig is not None:
                        signals.append(sig.reset_index())
                except Exception as e:
                    print(f"处理股票时出错: {e!s}")
                    traceback.print_exc()

        if signals:
            self.signals = pd.concat(signals, ignore_index=True)
            self.signals['date'] = pd.to_datetime(self.signals['index'])
            self.signals.set_index('date', inplace=True)
        else:
            print("⚠️ 警告: 没有生成任何有效信号")

        return self.signals

    def backtest(self,
                 holding_days: int = 10,
                 transaction_cost: float = 0.001) -> BacktestResult:
        """回测: 按买入信号入场, 持满 `holding_days` 后按收盘价出场

        买卖各计一次交易成本, 权益曲线由每笔净收益连乘得到。

        :param holding_days: 持有天数
        :param transaction_cost: 单边交易成本率
        :return: 回测结果; 没有交易时各项指标为 `NaN`
        :raises ValueError: 还没有信号
        """
        if self.signals.empty:
            raise ValueError("No signals to backtest")

        trades = []
        equity_curve = []
        prev_equity = 1.0

        for code in self.signals['code'].unique():
            stock_data: pd.DataFrame = self.signals[self.signals['code'] == code].copy()
            buy_signals: pd.DataFrame = stock_data[stock_data['final_signal'] == SignalType.BUY.value]

            for idx, row in buy_signals.iterrows():
                future = stock_data.loc[idx:].head(holding_days + 1)
                if len(future) < holding_days + 1:
                    continue

                entry_price = row['close']
                exit_price = future.iloc[-1]['close']
                gross_ret = (exit_price - entry_price) / entry_price
                net_ret = gross_ret - 2 * transaction_cost  # 买卖各一次交易成本

                trades.append({
                    'code': code,
                    'name': row['name'],
                    'entry_date': idx,
                    'exit_date': future.index[-1],
                    'holding_days': holding_days,
                    'entry_price': entry_price,
                    'exit_price': exit_price,
                    'gross_return': gross_ret,
                    'net_return': net_ret
                })

                # 更新权益曲线
                prev_equity *= (1 + net_ret)
                equity_curve.append({
                    'date': future.index[-1],
                    'equity': prev_equity
                })

        if not trades:
            return BacktestResult(
                total_trades=0,
                win_rate=np.nan,
                avg_return=np.nan,
                annualized_return=np.nan,
                max_drawdown=np.nan,
                sharpe_ratio=np.nan,
                trades=pd.DataFrame()
            )

        trades_df = pd.DataFrame(trades)
        equity_df = pd.DataFrame(equity_curve).set_index('date')

        # 计算各项指标
        win_rate = (trades_df['net_return'] > 0).mean()
        avg_return = float(trades_df['net_return'].mean())
        annualized = (1 + avg_return) ** (252 / holding_days) - 1

        # 计算最大回撤
        equity_df['peak'] = equity_df['equity'].cummax()
        equity_df['drawdown'] = (equity_df['equity'] - equity_df['peak']) / equity_df['peak']
        max_drawdown = float(equity_df['drawdown'].min())

        # 计算夏普比率
        daily_returns = equity_df['equity'].pct_change().dropna()
        sharpe_ratio = np.sqrt(252) * daily_returns.mean() / (daily_returns.std() + 1e-6)

        self.backtest_result = BacktestResult(
            total_trades=len(trades_df),
            win_rate=win_rate,
            avg_return=avg_return,
            annualized_return=annualized,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            trades=trades_df
        )

        return self.backtest_result

    def plot_stock(self, code: str, figsize: Tuple[int, int] = (14, 8)) -> None:
        """画图: 上方画收盘价与买卖点, 下方画控盘度与超买超卖带

        :param code: 证券代码
        :param figsize: 图表尺寸
        """
        if code not in self.results:
            print(f"[{code}] 没有分析结果")
            return

        result = self.results[code]
        df = result['data']
        signal = result['full_results']

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=figsize, sharex=True, gridspec_kw={'height_ratios': [2, 1]})

        # 价格图表
        ax1.plot(df.index, df['close'], label='Price', color='black', linewidth=1.2)
        buys = signal[signal['final_signal'] == SignalType.BUY.value]
        sells = signal[signal['final_signal'] == SignalType.SELL.value]
        ax1.scatter(buys.index, df.loc[buys.index]['close'], color='green', label='Buy', marker='^', s=100, zorder=5)
        ax1.scatter(sells.index, df.loc[sells.index]['close'], color='red', label='Sell', marker='v', s=100, zorder=5)
        ax1.set_ylabel('Price')
        ax1.legend()
        ax1.grid(True, axis='y', alpha=0.3)

        # 控盘度图表
        ax2.plot(signal.index, signal['control_degree'], label='Control Degree', color='blue')
        ax2.plot(signal.index, signal['overbought'], color='red', linestyle='--', label='Overbought')
        ax2.plot(signal.index, signal['oversold'], color='green', linestyle='--', label='Oversold')
        ax2.fill_between(signal.index, signal['control_degree'], signal['overbought'],
                         where=(signal['control_degree'] > signal['overbought']),
                         color='red', alpha=0.2)
        ax2.fill_between(signal.index, signal['control_degree'], signal['oversold'],
                         where=(signal['control_degree'] < signal['oversold']),
                         color='green', alpha=0.2)
        ax2.set_ylabel('Control Degree')
        ax2.legend()
        ax2.grid(True, axis='y', alpha=0.3)

        plt.suptitle(f'{code} - Control Degree Analysis (Dynamic Threshold)', fontsize=14)
        plt.xlabel('Date')
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.show()

    def export_results(self, output_dir: str = 'output') -> None:
        """导出结果: 信号表与回测结果落 CSV / JSON

        :param output_dir: 输出目录, 不存在时创建
        """
        os.makedirs(output_dir, exist_ok=True)

        # 导出信号
        self.signals.to_csv(f'{output_dir}/all_signals.csv', encoding='utf-8-sig')

        # 导出回测结果
        if self.backtest_result is not None:
            summary = {
                'total_trades': self.backtest_result.total_trades,
                'win_rate': self.backtest_result.win_rate,
                'avg_return': self.backtest_result.avg_return,
                'annualized_return': self.backtest_result.annualized_return,
                'max_drawdown': self.backtest_result.max_drawdown,
                'sharpe_ratio': self.backtest_result.sharpe_ratio
            }

            pd.Series(summary).to_json(f'{output_dir}/backtest_summary.json', force_ascii=False)
            self.backtest_result.trades.to_csv(f'{output_dir}/trades.csv', index=False, encoding='utf-8-sig')

        print(f"✅ 结果已导出到目录: {output_dir}")

if __name__ == "__main__":
    # 示例用法
    stock_list = ['sh000001', 'sz000158']

    try:
        framework = EnhancedControlDegreeFramework()
        signals = framework.analyze_batch(
            stock_list=stock_list,
            parallel=True
        )

        if not signals.empty:
            bt_result = framework.backtest(holding_days=10, transaction_cost=0.0005)
            print("📊 回测结果:", bt_result)

            for code in framework.results.keys():
                framework.plot_stock(code)

            framework.export_results()
        else:
            print("❌ 错误: 未能生成任何交易信号，请检查输入数据")
    except Exception as e:
        print(f"主程序出错: {e!s}")
        traceback.print_exc()
