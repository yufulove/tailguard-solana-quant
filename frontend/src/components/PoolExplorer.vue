<template>
  <aside class="bg-[#0d1424] border border-slate-800/80 rounded-xl p-4 flex flex-col gap-3.5 h-full">
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-sm font-semibold text-slate-100 tracking-wide uppercase">
          Solana Long-Tail Pools
        </h2>
        <p class="text-xs text-slate-400">Live DEX liquidity &amp; RWA discovery</p>
      </div>
      <button
        type="button"
        class="text-xs px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-emerald-400 border border-slate-700 transition"
        :disabled="loading"
        @click="emit('refreshTrending')"
      >
        {{ loading ? 'Syncing...' : 'Trending' }}
      </button>
    </div>

    <form class="flex gap-1.5" @submit.prevent="submitSearch">
      <input
        v-model="searchInput"
        type="text"
        placeholder="Ticker, RWA, or Solana pool addr..."
        class="w-full bg-[#070b14] border border-slate-700/80 rounded-lg px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
      />
      <button
        type="submit"
        :disabled="loading"
        class="px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 text-xs font-medium transition shrink-0"
      >
        Search
      </button>
    </form>

    <div class="flex flex-wrap gap-1.5">
      <button
        v-for="preset in presets"
        :key="preset.label"
        type="button"
        class="text-[11px] px-2 py-0.5 rounded-full bg-slate-800/90 hover:bg-slate-700 text-slate-300 border border-slate-700/70 transition"
        @click="applyPreset(preset.query)"
      >
        {{ preset.label }}
      </button>
    </div>

    <div class="flex-1 overflow-y-auto space-y-2 pr-1 max-h-[640px]">
      <div v-if="loading && pools.length === 0" class="py-10 text-center text-xs text-slate-400">
        Querying live Solana DEX pools...
      </div>

      <button
        v-for="pool in pools"
        :key="pool.pool_address"
        type="button"
        class="w-full text-left p-2.5 rounded-lg border transition group"
        :class="
          pool.pool_address === selectedAddress
            ? 'bg-emerald-500/10 border-emerald-500/60 shadow-sm shadow-emerald-950'
            : 'bg-[#090e1a] border-slate-800/80 hover:border-slate-700'
        "
        @click="emit('select', pool)"
      >
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-semibold text-slate-100 truncate">
            {{ pool.name }}
          </span>
          <span
            class="text-[10px] font-mono px-1.5 py-0.5 rounded uppercase bg-slate-800 text-cyan-300 shrink-0"
          >
            {{ pool.dex_id }}
          </span>
        </div>

        <div class="mt-1.5 flex items-center justify-between text-[11px] font-mono">
          <span class="text-slate-300">${{ formatPrice(pool.price_usd) }}</span>
          <span
            :class="pool.price_change_24h_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'"
          >
            {{ pool.price_change_24h_pct >= 0 ? '+' : '' }}{{ pool.price_change_24h_pct.toFixed(1) }}%
          </span>
        </div>

        <div class="mt-1 flex items-center justify-between text-[10px] text-slate-400 font-mono">
          <span>Liq: ${{ formatCompact(pool.reserve_usd) }}</span>
          <span>Vol: ${{ formatCompact(pool.volume_24h_usd) }}</span>
        </div>
      </button>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import type { PoolSummary } from '../types/quant';

interface Props {
  pools: PoolSummary[];
  selectedAddress: string;
  loading: boolean;
}

defineProps<Props>();

const emit = defineEmits<{
  (e: 'select', pool: PoolSummary): void;
  (e: 'search', query: string): void;
  (e: 'refreshTrending'): void;
}>();

const searchInput = ref('');

const presets = [
  { label: 'POPCAT', query: 'POPCAT' },
  { label: 'BONK', query: 'BONK' },
  { label: 'WIF', query: 'WIF' },
  { label: 'JUP', query: 'JUP' },
  { label: 'PAXG Gold RWA', query: 'PAXG' },
];

function submitSearch(): void {
  emit('search', searchInput.value);
}

function applyPreset(q: string): void {
  searchInput.value = q;
  emit('search', q);
}

function formatCompact(val: number): string {
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
  return val.toFixed(0);
}

function formatPrice(p: number): string {
  if (p >= 1) return p.toFixed(3);
  if (p >= 0.001) return p.toFixed(5);
  return p.toExponential(2);
}
</script>
