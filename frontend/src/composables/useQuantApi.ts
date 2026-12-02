import { ref } from 'vue';
import type {
  FullPoolAnalysisResponse,
  PoolSummary,
  StrategyId,
  TimeframeId,
  WalletScanResponse,
} from '../types/quant';

const API_BASE = import.meta.env.VITE_API_BASE || '';

export function useQuantApi() {
  const pools = ref<PoolSummary[]>([]);
  const analysis = ref<FullPoolAnalysisResponse | null>(null);
  const walletReport = ref<WalletScanResponse | null>(null);

  const loadingPools = ref(false);
  const loadingAnalysis = ref(false);
  const loadingWallet = ref(false);
  const errorMessage = ref<string | null>(null);

  async function fetchTrendingPools(): Promise<PoolSummary[]> {
    loadingPools.value = true;
    errorMessage.value = null;
    try {
      const resp = await fetch(`${API_BASE}/api/pools/trending?limit=12`);
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}: ${await resp.text()}`);
      }
      const data: PoolSummary[] = await resp.json();
      pools.value = data;
      return data;
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : String(err);
      return [];
    } finally {
      loadingPools.value = false;
    }
  }

  async function searchPools(query: string): Promise<PoolSummary[]> {
    loadingPools.value = true;
    errorMessage.value = null;
    try {
      const encoded = encodeURIComponent(query.trim());
      const resp = await fetch(`${API_BASE}/api/pools/search?q=${encoded}&limit=12`);
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}: ${await resp.text()}`);
      }
      const data: PoolSummary[] = await resp.json();
      pools.value = data;
      return data;
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : String(err);
      return [];
    } finally {
      loadingPools.value = false;
    }
  }

  async function runPoolAnalysis(params: {
    poolAddress: string;
    timeframe: TimeframeId;
    strategy: StrategyId;
    orderSizeUsd: number;
    lpDepositUsd: number;
    lpHorizonDays: number;
  }): Promise<void> {
    loadingAnalysis.value = true;
    errorMessage.value = null;
    try {
      const qs = `lp_deposit_usd=${params.lpDepositUsd}&lp_horizon_days=${params.lpHorizonDays}`;
      const resp = await fetch(`${API_BASE}/api/analyze?${qs}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          pool_address: params.poolAddress,
          timeframe: params.timeframe,
          strategy: params.strategy,
          order_size_usd: params.orderSizeUsd,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({ detail: resp.statusText }));
        throw new Error(body.detail || `HTTP ${resp.status}`);
      }
      analysis.value = await resp.json();
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : String(err);
    } finally {
      loadingAnalysis.value = false;
    }
  }

  async function scanWalletLiquidity(walletAddress: string): Promise<void> {
    loadingWallet.value = true;
    errorMessage.value = null;
    try {
      const clean = encodeURIComponent(walletAddress.trim());
      const resp = await fetch(`${API_BASE}/api/solana/wallet/${clean}/stress-test`);
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({ detail: resp.statusText }));
        throw new Error(body.detail || `HTTP ${resp.status}`);
      }
      walletReport.value = await resp.json();
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : String(err);
    } finally {
      loadingWallet.value = false;
    }
  }

  return {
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
  };
}
