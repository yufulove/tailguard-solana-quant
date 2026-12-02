<template>
  <div class="min-h-screen flex flex-col bg-[#070b14] text-slate-100">
    <!-- Top Institutional Bar + Required CoinGecko Attribution -->
    <header class="border-b border-slate-800/90 bg-[#0a101d]/90 backdrop-blur sticky top-0 z-30">
      <div class="max-w-[1480px] mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-400 to-cyan-500 flex items-center justify-center text-slate-950 font-black text-sm shadow">
            TG
          </div>
          <div>
            <div class="flex items-center gap-2">
              <h1 class="text-base font-bold tracking-tight text-white">TailGuard Quant</h1>
              <span class="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                SOLANA LONG-TAIL RISK TERMINAL
              </span>
            </div>
            <p class="text-[11px] text-slate-400">
              Slippage-Aware Vectorized Backtesting · On-Chain SPL Authority Audit · Monte Carlo LP VaR
            </p>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <button
            type="button"
            class="px-3 py-1.5 rounded-lg bg-purple-500/15 hover:bg-purple-500/25 text-purple-200 border border-purple-500/40 text-xs font-medium transition"
            @click="walletModalOpen = true"
          >
            ◎ Wallet Exit Stress-Test
          </button>

          <a
            href="https://www.coingecko.com/en/api"
            target="_blank"
            rel="noopener noreferrer"
            class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/90 hover:bg-slate-800 border border-slate-700 text-[11px] text-slate-200 transition"
          >
            <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <span>Data powered by <strong class="text-emerald-300">CoinGecko API</strong></span>
          </a>
        </div>
      </div>
    </header>

    <!-- Error Banner -->
    <div
      v-if="errorMessage"
      class="max-w-[1480px] w-full mx-auto px-4 pt-3"
    >
      <div class="bg-rose-950/60 border border-rose-500/50 text-rose-200 text-xs rounded-lg px-4 py-2.5 flex items-center justify-between">
        <span>⚠ {{ errorMessage }}</span>
        <button type="button" class="text-rose-300 hover:text-white" @click="errorMessage = null">Dismiss</button>
      </div>
    </div>

    <!-- Main Quant Workspace -->
    <main class="flex-1 max-w-[1480px] w-full mx-auto px-4 py-4 grid grid-cols-1 lg:grid-cols-12 gap-4">
      <div class="lg:col-span-3">
        <PoolExplorer
          :pools="pools"
          :selected-address="selectedPoolAddress"
          :loading="loadingPools"
          @select="handleSelectPool"
          @search="handleSearch"
          @refresh-trending="loadInitial"
        />
      </div>

      <div class="lg:col-span-9 space-y-4">
        <div
          v-if="loadingAnalysis && !analysis"
          class="bg-[#0d1424] border border-slate-800 rounded-xl p-14 text-center space-y-2"
        >
          <div class="text-sm font-semibold text-emerald-300 animate-pulse">
            Running Vectorized Backtest &amp; Querying Solana Mainnet RPC...
          </div>
          <p class="text-xs text-slate-400">
            Fetching live CoinGecko OHLCV bars, AMM reserve depth, and SPL Mint/Freeze authorities
          </p>
        </div>

        <template v-else-if="analysis">
          <!-- Selected Asset Header Banner -->
          <div class="bg-[#0d1424] border border-slate-800/80 rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="flex items-center gap-2.5">
                <h2 class="text-lg font-bold text-white">{{ analysis.pool.name }}</h2>
                <span class="text-xs font-mono px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 uppercase">
                  {{ analysis.pool.dex_id }}
                </span>
                <span v-if="loadingAnalysis" class="text-xs text-emerald-400 animate-pulse">
                  Recomputing...
                </span>
              </div>
              <p class="text-[11px] font-mono text-slate-400 mt-0.5">
                Pool: {{ analysis.pool.pool_address }} · Source: {{ analysis.data_source_mode }}
              </p>
            </div>

            <div class="flex items-center gap-5 text-xs font-mono">
              <div>
                <div class="text-[10px] text-slate-400 font-sans">Spot USD</div>
                <div class="text-sm font-bold text-white">${{ formatSpot(analysis.pool.price_usd) }}</div>
              </div>
              <div>
                <div class="text-[10px] text-slate-400 font-sans">Pool Reserve</div>
                <div class="text-sm font-bold text-emerald-300">${{ Math.round(analysis.pool.reserve_usd).toLocaleString() }}</div>
              </div>
              <div>
                <div class="text-[10px] text-slate-400 font-sans">24h Volume</div>
                <div class="text-sm font-bold text-slate-200">${{ Math.round(analysis.pool.volume_24h_usd).toLocaleString() }}</div>
              </div>
            </div>
          </div>

          <!-- Top 2-Column Risk Row: Solana Mint Audit + Nonlinear Slippage & Jupiter Guard -->
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <SolanaSafetyCard :audit="analysis.solana_audit" />
            <SlippageExecutionCard :plan="analysis.slippage_plan" />
          </div>

          <!-- Vectorized Backtest & Capacity Matrix -->
          <BacktestPanel
            :backtest="analysis.backtest"
            :strategy="strategy"
            :timeframe="timeframe"
            :order-size-usd="orderSizeUsd"
            @update-params="handleUpdateBacktestParams"
          />

          <!-- LP Impermanent Loss & Monte Carlo VaR -->
          <LpRiskPlanner
            :lp="analysis.lp_risk"
            :deposit-usd="lpDepositUsd"
            :horizon-days="lpHorizonDays"
            @update-lp="handleUpdateLpParams"
          />
        </template>
      </div>
    </main>

    <!-- Required Attribution Footer -->
    <footer class="border-t border-slate-800/80 py-3 px-4 text-center text-[11px] text-slate-400">
      Built for the CoinGecko × Superteam "Long Tail" Hackathon (Trading &amp; Financial Markets Track) ·
      Market &amp; DEX OHLCV data powered by
      <a
        href="https://www.coingecko.com/en/api"
        target="_blank"
        rel="noopener noreferrer"
        class="text-emerald-400 hover:underline font-medium"
      >
        CoinGecko API
      </a>
      · On-chain mint &amp; portfolio verification via Solana Mainnet JSON-RPC.
    </footer>

    <WalletScannerModal
      :open="walletModalOpen"
      :loading="loadingWallet"
      :report="walletReport"
      @close="walletModalOpen = false"
      @scan="scanWalletLiquidity"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue';
import BacktestPanel from './components/BacktestPanel.vue';
import LpRiskPlanner from './components/LpRiskPlanner.vue';
import PoolExplorer from './components/PoolExplorer.vue';
import SlippageExecutionCard from './components/SlippageExecutionCard.vue';
import SolanaSafetyCard from './components/SolanaSafetyCard.vue';
import WalletScannerModal from './components/WalletScannerModal.vue';
import { useQuantApi } from './composables/useQuantApi';
import type { PoolSummary, StrategyId, TimeframeId } from './types/quant';

const {
  pools,
  analysis,
  walletReport,
  loadingPools,
  loadingAnalysis,
  loadingWallet,
  errorMessage,
  fetchTrendingPools,
  searchPools,
  runPoolAnalysis,
  scanWalletLiquidity,
} = useQuantApi();

const selectedPoolAddress = ref('');
const strategy = ref<StrategyId>('bollinger_mean_reversion');
const timeframe = ref<TimeframeId>('hour');
const orderSizeUsd = ref<number>(2500);
const lpDepositUsd = ref<number>(5000);
const lpHorizonDays = ref<number>(30);
const walletModalOpen = ref(false);

async function triggerAnalysis(): Promise<void> {
  if (!selectedPoolAddress.value) return;
  await runPoolAnalysis({
    poolAddress: selectedPoolAddress.value,
    timeframe: timeframe.value,
    strategy: strategy.value,
    orderSizeUsd: orderSizeUsd.value,
    lpDepositUsd: lpDepositUsd.value,
    lpHorizonDays: lpHorizonDays.value,
  });
}

async function handleSelectPool(pool: PoolSummary): Promise<void> {
  selectedPoolAddress.value = pool.pool_address;
  await triggerAnalysis();
}

async function handleSearch(query: string): Promise<void> {
  const list = await searchPools(query);
  if (list.length > 0) {
    selectedPoolAddress.value = list[0].pool_address;
    await triggerAnalysis();
  }
}

async function handleUpdateBacktestParams(payload: {
  strategy: StrategyId;
  timeframe: TimeframeId;
  orderSizeUsd: number;
}): Promise<void> {
  strategy.value = payload.strategy;
  timeframe.value = payload.timeframe;
  orderSizeUsd.value = payload.orderSizeUsd;
  await triggerAnalysis();
}

async function handleUpdateLpParams(payload: {
  depositUsd: number;
  horizonDays: number;
}): Promise<void> {
  lpDepositUsd.value = payload.depositUsd;
  lpHorizonDays.value = payload.horizonDays;
  await triggerAnalysis();
}

async function loadInitial(): Promise<void> {
  const list = await fetchTrendingPools();
  if (list.length > 0) {
    // Prefer a liquid pool (>$100k reserve) as default landing target
    const preferred = list.find((p) => p.reserve_usd >= 100_000) || list[0];
    selectedPoolAddress.value = preferred.pool_address;
    await triggerAnalysis();
  }
}

function formatSpot(p: number): string {
  if (p >= 1) return p.toFixed(4);
  if (p >= 0.001) return p.toFixed(6);
  return p.toExponential(3);
}

onMounted(() => {
  void loadInitial();
});
</script>
