<template>
  <section class="bg-[#0d1424] border border-slate-800/80 rounded-xl p-4 flex flex-col justify-between gap-3">
    <div class="flex items-start justify-between gap-2">
      <div>
        <h3 class="text-sm font-semibold text-slate-100">
          AMM Price Impact &amp; TWAP Execution Guard
        </h3>
        <p class="text-xs text-slate-400">
          Order: <span class="font-mono text-slate-200">${{ plan.order_size_usd.toLocaleString() }}</span>
          vs Pool Depth <span class="font-mono text-slate-200">${{ Math.round(plan.pool_reserve_usd).toLocaleString() }}</span>
        </p>
      </div>

      <a
        :href="plan.jupiter_swap_url"
        target="_blank"
        rel="noopener noreferrer"
        class="px-3 py-1.5 rounded-lg bg-gradient-to-r from-emerald-500 to-cyan-500 hover:opacity-95 text-slate-950 font-semibold text-xs shadow transition shrink-0"
      >
        Jupiter Swap ({{ plan.recommended_max_slippage_bps }} bps) ↗
      </a>
    </div>

    <div class="grid grid-cols-3 gap-2 text-xs font-mono">
      <div class="p-2 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">1-Shot Slippage</div>
        <div
          class="mt-0.5 text-sm font-bold"
          :class="plan.single_shot_impact_pct > 2.0 ? 'text-rose-400' : 'text-amber-300'"
        >
          {{ plan.single_shot_impact_pct.toFixed(2) }}%
        </div>
      </div>

      <div class="p-2 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Optimal TWAP</div>
        <div class="mt-0.5 text-sm font-bold text-cyan-300">
          {{ plan.recommended_twap_chunks }}× ${{ Math.round(plan.chunk_size_usd).toLocaleString() }}
        </div>
      </div>

      <div class="p-2 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Est. Execution Saved</div>
        <div class="mt-0.5 text-sm font-bold text-emerald-400">
          +${{ plan.estimated_savings_usd.toFixed(2) }}
        </div>
      </div>
    </div>

    <div class="bg-[#080d18] border border-slate-800/80 rounded-lg p-2.5">
      <div class="flex justify-between text-[10px] text-slate-400 mb-1.5">
        <span>Nonlinear Slippage Curve ($100 → $50k Swap)</span>
        <span class="font-mono text-slate-300">Max Guard: {{ (plan.recommended_max_slippage_bps / 100).toFixed(2) }}%</span>
      </div>
      <div class="grid grid-cols-9 gap-1 items-end h-16 pt-2">
        <div
          v-for="pt in plan.impact_curve"
          :key="pt.order_size_usd"
          class="flex flex-col items-center gap-1 h-full justify-end"
        >
          <div
            class="w-full rounded-t transition-all"
            :class="pt.total_execution_cost_pct > 5 ? 'bg-rose-500/80' : pt.total_execution_cost_pct > 1.5 ? 'bg-amber-400/80' : 'bg-emerald-400/80'"
            :style="{ height: `${ barHeightPct(pt.total_execution_cost_pct) }%` }"
            :title="`$${pt.order_size_usd}: ${pt.total_execution_cost_pct.toFixed(2)}% cost ($${pt.effective_loss_usd})`"
          ></div>
          <span class="text-[9px] font-mono text-slate-400">{{ shortUsd(pt.order_size_usd) }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { SlippagePlan } from '../types/quant';

interface Props {
  plan: SlippagePlan;
}

const props = defineProps<Props>();

const maxCost = computed(() => {
  const vals = props.plan.impact_curve.map((c) => c.total_execution_cost_pct);
  return Math.max(...vals, 1.0);
});

function barHeightPct(costPct: number): number {
  return Math.max(10, Math.min(100, (costPct / maxCost.value) * 100));
}

function shortUsd(v: number): string {
  return v >= 1000 ? `${v / 1000}k` : `${v}`;
}
</script>
