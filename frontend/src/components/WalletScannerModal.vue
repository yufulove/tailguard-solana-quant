<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
    @click.self="emit('close')"
  >
    <div class="bg-[#0d1424] border border-slate-700 rounded-2xl max-w-2xl w-full p-5 space-y-4 shadow-2xl">
      <div class="flex items-center justify-between">
        <div>
          <h3 class="text-base font-semibold text-slate-100">
            Solana Portfolio Exit-Liquidity Stress Scanner
          </h3>
          <p class="text-xs text-slate-400">
            Connect Phantom/Solflare or inspect any Solana address via live Mainnet RPC + CoinGecko pool depth
          </p>
        </div>
        <button
          type="button"
          class="text-slate-400 hover:text-slate-200 text-sm px-2 py-1"
          @click="emit('close')"
        >
          ✕
        </button>
      </div>

      <div class="flex flex-wrap gap-2">
        <input
          v-model="walletInput"
          type="text"
          placeholder="Enter Solana wallet address (Base58)..."
          class="flex-1 min-w-[240px] bg-[#070b14] border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-emerald-500"
        />
        <button
          type="button"
          :disabled="loading || !walletInput.trim()"
          class="px-3.5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs transition disabled:opacity-50"
          @click="emit('scan', walletInput)"
        >
          {{ loading ? 'Scanning RPC...' : 'Stress Test' }}
        </button>
        <button
          type="button"
          class="px-3 py-2 rounded-lg bg-purple-500/20 hover:bg-purple-500/30 text-purple-300 border border-purple-500/40 text-xs font-medium transition"
          @click="connectBrowserWallet"
        >
          Connect Phantom
        </button>
      </div>

      <div class="flex items-center gap-2 text-[11px] text-slate-400">
        <span>No wallet handy?</span>
        <button
          type="button"
          class="text-cyan-400 hover:underline font-mono"
          @click="loadSampleTreasury"
        >
          Load Solana Ecosystem Active Address ↗
        </button>
      </div>

      <div v-if="walletStatus" class="text-xs text-amber-300">{{ walletStatus }}</div>

      <div v-if="report" class="space-y-3 pt-1">
        <div class="grid grid-cols-3 gap-2.5 text-xs font-mono">
          <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800">
            <div class="text-[10px] text-slate-400 font-sans">Spot Marking Value</div>
            <div class="mt-0.5 text-sm font-bold text-slate-100">
              ${{ report.total_spot_usd.toLocaleString() }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800">
            <div class="text-[10px] text-slate-400 font-sans">Realizable Instant Exit</div>
            <div class="mt-0.5 text-sm font-bold text-emerald-400">
              ${{ report.total_realizable_usd.toLocaleString() }}
            </div>
          </div>
          <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800">
            <div class="text-[10px] text-slate-400 font-sans">Liquidity Haircut</div>
            <div class="mt-0.5 text-sm font-bold text-rose-400">
              -{{ report.portfolio_slippage_haircut_pct.toFixed(2) }}%
            </div>
          </div>
        </div>

        <div class="bg-[#080d18] border border-slate-800 rounded-lg p-3 max-h-60 overflow-y-auto">
          <div class="text-[11px] text-slate-400 mb-2 font-mono">
            Native SOL: {{ report.sol_balance }} SOL (${{ report.sol_value_usd.toLocaleString() }})
          </div>
          <table v-if="report.holdings.length > 0" class="w-full text-xs font-mono text-left">
            <thead>
              <tr class="text-slate-400 border-b border-slate-800 text-[10px]">
                <th class="py-1">Token</th>
                <th class="py-1 text-right">Spot USD</th>
                <th class="py-1 text-right">Best Pool Depth</th>
                <th class="py-1 text-right">Exit Slippage</th>
                <th class="py-1 text-right">Realizable</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="h in report.holdings"
                :key="h.mint_address"
                class="border-b border-slate-800/50"
              >
                <td class="py-1.5 font-semibold text-slate-200">{{ h.symbol }}</td>
                <td class="py-1.5 text-right">${{ h.spot_value_usd.toLocaleString() }}</td>
                <td class="py-1.5 text-right text-slate-400">${{ Math.round(h.best_pool_reserve_usd).toLocaleString() }}</td>
                <td
                  class="py-1.5 text-right"
                  :class="h.liquidation_slippage_pct > 5 ? 'text-rose-400' : 'text-amber-300'"
                >
                  -{{ h.liquidation_slippage_pct.toFixed(2) }}%
                </td>
                <td class="py-1.5 text-right text-emerald-400">${{ h.realizable_exit_usd.toLocaleString() }}</td>
              </tr>
            </tbody>
          </table>
          <p v-else class="text-xs text-slate-400 py-2">
            No liquid long-tail SPL positions above $0.50 detected in this wallet.
          </p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import type { WalletScanResponse } from '../types/quant';

interface Props {
  open: boolean;
  loading: boolean;
  report: WalletScanResponse | null;
}

defineProps<Props>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'scan', address: string): void;
}>();

const walletInput = ref('');
const walletStatus = ref('');

async function connectBrowserWallet(): Promise<void> {
  walletStatus.value = '';
  const anyWin = window as unknown as {
    solana?: { connect: () => Promise<{ publicKey: { toString: () => string } }> };
  };
  if (!anyWin.solana) {
    walletStatus.value = 'Phantom/Solflare extension not detected in this browser — paste any Solana address above.';
    return;
  }
  try {
    const resp = await anyWin.solana.connect();
    const pubkey = resp.publicKey.toString();
    walletInput.value = pubkey;
    emit('scan', pubkey);
  } catch (err) {
    walletStatus.value = err instanceof Error ? err.message : 'Wallet connection declined.';
  }
}

function loadSampleTreasury(): void {
  // Raydium / public active Solana ecosystem fee account for instant judge testing
  walletInput.value = '5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1';
  emit('scan', walletInput.value);
}
</script>
