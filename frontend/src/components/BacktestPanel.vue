<template>
  <section class="bg-[#0d1424] border border-slate-800/80 rounded-xl p-4 space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 class="text-sm font-semibold text-slate-100">
          Liquidity-Adjusted Vectorized Backtester ({{ backtest.bars_analyzed }} Bars)
        </h3>
        <p class="text-xs text-slate-400">
          Compares illusory mid-price paper return vs realizable AMM net return on CoinGecko OHLCV
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2 text-xs">
        <select
          :value="strategy"
          class="bg-[#080d18] border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 focus:outline-none focus:border-emerald-500"
          @change="onStrategyChange"
        >
          <option value="bollinger_mean_reversion">Bollinger Mean Reversion (Spot)</option>
          <option value="ema_momentum">EMA Trend Momentum (Spot)</option>
          <option value="volatility_breakout">Donchian Volatility Breakout</option>
        </select>

        <select
          :value="timeframe"
          class="bg-[#080d18] border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 focus:outline-none focus:border-emerald-500"
          @change="onTimeframeChange"
        >
          <option value="hour">1H Candles</option>
          <option value="minute">1M Candles</option>
          <option value="day">1D Candles</option>
        </select>

        <select
          :value="orderSizeUsd"
          class="bg-[#080d18] border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200 font-mono focus:outline-none focus:border-emerald-500"
          @change="onSizeChange"
        >
          <option :value="500">$500 Order</option>
          <option :value="2500">$2,500 Order</option>
          <option :value="10000">$10,000 Order</option>
          <option :value="25000">$25,000 Order</option>
        </select>
      </div>
    </div>

    <!-- KPI Strip -->
    <div class="grid grid-cols-2 md:grid-cols-6 gap-2.5 text-xs font-mono">
      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Mid-Price Paper PnL</div>
        <div class="mt-0.5 text-sm font-bold text-amber-300">
          {{ backtest.naive_return_pct >= 0 ? '+' : '' }}{{ backtest.naive_return_pct.toFixed(2) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Realizable Net PnL</div>
        <div
          class="mt-0.5 text-sm font-bold"
          :class="backtest.realizable_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'"
        >
          {{ backtest.realizable_return_pct >= 0 ? '+' : '' }}{{ backtest.realizable_return_pct.toFixed(2) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Liquidity Drag</div>
        <div class="mt-0.5 text-sm font-bold text-rose-400">
          -{{ backtest.liquidity_drag_pct.toFixed(2) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Net Sharpe / Sortino</div>
        <div class="mt-0.5 text-sm font-bold text-cyan-300">
          {{ backtest.sharpe_ratio.toFixed(2) }} / {{ backtest.sortino_ratio.toFixed(2) }}
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Max Drawdown</div>
        <div class="mt-0.5 text-sm font-bold text-orange-300">
          -{{ backtest.max_drawdown_pct.toFixed(2) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Max Alpha Capacity</div>
        <div class="mt-0.5 text-sm font-bold text-emerald-300">
          {{ backtest.max_profitable_capacity_usd > 0 ? `$${backtest.max_profitable_capacity_usd.toLocaleString()}` : '$0 (Unprofitable)' }}
        </div>
      </div>
    </div>

    <!-- Dual SVG Equity Curve & Capacity Decay -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-3">
      <div class="lg:col-span-2 bg-[#080d18] border border-slate-800/80 rounded-lg p-3">
        <div class="flex items-center justify-between text-[11px] mb-2">
          <span class="text-slate-300 font-medium">
            Equity Curve ({{ backtest.trades_count }} Spot Transitions)
          </span>
          <div class="flex items-center gap-3 text-[10px]">
            <span class="flex items-center gap-1 text-amber-300">
              <span class="inline-block w-3 h-0.5 bg-amber-300"></span> Paper Mid-Price
            </span>
            <span class="flex items-center gap-1 text-emerald-400">
              <span class="inline-block w-3 h-0.5 bg-emerald-400"></span> Realizable Net Equity
            </span>
          </div>
        </div>

        <svg viewBox="0 0 600 175" class="w-full h-44 overflow-visible">
          <line x1="0" y1="88" x2="600" y2="88" stroke="#1e293b" stroke-dasharray="3 3" />
          <polyline
            fill="none"
            stroke="#fcd34d"
            stroke-width="1.8"
            stroke-dasharray="4 3"
            :points="naiveSvgPoints"
          />
          <polyline
            fill="none"
            stroke="#34d399"
            stroke-width="2.4"
            :points="realSvgPoints"
          />
        </svg>
      </div>

      <div class="bg-[#080d18] border border-slate-800/80 rounded-lg p-3 flex flex-col justify-between">
        <div>
          <div class="text-[11px] font-medium text-slate-300">
            2D Vectorized Capacity Sweep
          </div>
          <p class="text-[10px] text-slate-400">
            Net return decay across order sizes ($100 → $100k)
          </p>
        </div>

        <div class="space-y-1.5 mt-2 max-h-40 overflow-y-auto pr-1">
          <div
            v-for="cap in displayedCapacity"
            :key="cap.order_size_usd"
            class="flex items-center justify-between text-[11px] font-mono py-0.5 border-b border-slate-800/60"
          >
            <span class="text-slate-400">${{ cap.order_size_usd.toLocaleString() }}</span>
            <span :class="cap.net_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'">
              {{ cap.net_return_pct >= 0 ? '+' : '' }}{{ cap.net_return_pct.toFixed(1) }}%
            </span>
            <span class="text-slate-400">SR {{ cap.sharpe_ratio.toFixed(2) }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { BacktestResult, StrategyId, TimeframeId } from '../types/quant';

interface Props {
  backtest: BacktestResult;
  strategy: StrategyId;
  timeframe: TimeframeId;
  orderSizeUsd: number;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  (e: 'updateParams', payload: { strategy: StrategyId; timeframe: TimeframeId; orderSizeUsd: number }): void;
}>();

const displayedCapacity = computed(() => props.backtest.capacity_curve.filter((_, i) => i % 2 === 0 || i === props.backtest.capacity_curve.length - 1));

const equityBounds = computed(() => {
  const pts = props.backtest.equity_curve;
  if (pts.length === 0) return { min: 0, max: 1 };
  const allVals = pts.flatMap((p) => [p.naive_equity_usd, p.realizable_equity_usd]);
  const min = Math.min(...allVals);
  const max = Math.max(...allVals);
  return { min, max: max === min ? min + 1 : max };
});

function buildPolyline(selector: (p: { naive_equity_usd: number; realizable_equity_usd: number }) => number): string {
  const pts = props.backtest.equity_curve;
  if (pts.length === 0) return '';
  const { min, max } = equityBounds.value;
  const n = Math.max(pts.length - 1, 1);
  return pts
    .map((p, idx) => {
      const x = (idx / n) * 590 + 5;
      const norm = (selector(p) - min) / (max - min);
      const y = 165 - norm * 150;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
}

const naiveSvgPoints = computed(() => buildPolyline((p) => p.naive_equity_usd));
const realSvgPoints = computed(() => buildPolyline((p) => p.realizable_equity_usd));

function onStrategyChange(e: Event): void {
  const val = (e.target as HTMLSelectElement).value as StrategyId;
  emit('updateParams', { strategy: val, timeframe: props.timeframe, orderSizeUsd: props.orderSizeUsd });
}

function onTimeframeChange(e: Event): void {
  const val = (e.target as HTMLSelectElement).value as TimeframeId;
  emit('updateParams', { strategy: props.strategy, timeframe: val, orderSizeUsd: props.orderSizeUsd });
}

function onSizeChange(e: Event): void {
  const val = Number((e.target as HTMLSelectElement).value);
  emit('updateParams', { strategy: props.strategy, timeframe: props.timeframe, orderSizeUsd: val });
}
</script>
