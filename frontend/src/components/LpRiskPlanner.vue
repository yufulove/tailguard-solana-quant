<template>
  <section class="bg-[#0d1424] border border-slate-800/80 rounded-xl p-4 space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 class="text-sm font-semibold text-slate-100">
          LP Impermanent Loss &amp; Monte Carlo Risk Planner (2,500 Paths)
        </h3>
        <p class="text-xs text-slate-400">
          Evaluates whether pool swap fee yield compensates for Solana long-tail volatility
        </p>
      </div>

      <div class="flex items-center gap-2 text-xs font-mono">
        <select
          :value="depositUsd"
          class="bg-[#080d18] border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200"
          @change="onDepositChange"
        >
          <option :value="1000">$1,000 LP</option>
          <option :value="5000">$5,000 LP</option>
          <option :value="25000">$25,000 LP</option>
        </select>

        <select
          :value="horizonDays"
          class="bg-[#080d18] border border-slate-700 rounded-lg px-2.5 py-1.5 text-slate-200"
          @change="onHorizonChange"
        >
          <option :value="7">7 Days</option>
          <option :value="30">30 Days</option>
          <option :value="90">90 Days</option>
        </select>
      </div>
    </div>

    <div class="grid grid-cols-2 md:grid-cols-5 gap-2.5 text-xs font-mono">
      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Realized Ann. Vol</div>
        <div class="mt-0.5 text-sm font-bold text-amber-300">
          {{ lp.annualized_volatility_pct.toFixed(1) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Est. Fee APR</div>
        <div class="mt-0.5 text-sm font-bold text-emerald-400">
          {{ lp.estimated_fee_apr_pct.toFixed(1) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Beat-HODL Win Prob</div>
        <div class="mt-0.5 text-sm font-bold text-cyan-300">
          {{ lp.prob_profitable_pct.toFixed(1) }}%
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">95% VaR / CVaR Loss</div>
        <div class="mt-0.5 text-sm font-bold text-rose-400">
          -${{ Math.round(lp.var_95_usd).toLocaleString() }} / -${{ Math.round(lp.cvar_95_usd).toLocaleString() }}
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-[10px] text-slate-400 font-sans">Fee vs IL Breakeven</div>
        <div class="mt-0.5 text-sm font-bold text-slate-200">
          {{ lp.breakeven_price_drop_pct.toFixed(0) }}% ~ +{{ lp.breakeven_price_rally_pct.toFixed(0) }}%
        </div>
      </div>
    </div>

    <div class="bg-[#080d18] border border-slate-800/80 rounded-lg p-3 overflow-x-auto">
      <div class="text-[11px] text-slate-300 font-medium mb-2">
        Scenario Matrix: Spot Price Shock vs Net LP Excess Return (IL + Cumulative Fees)
      </div>
      <table class="w-full text-[11px] font-mono text-left">
        <thead>
          <tr class="text-slate-400 border-b border-slate-800">
            <th class="py-1 pr-3">Price Shock</th>
            <th
              v-for="b in lp.il_curve"
              :key="b.price_change_pct"
              class="py-1 px-2 text-right"
            >
              {{ b.price_change_pct >= 0 ? '+' : '' }}{{ b.price_change_pct }}%
            </th>
          </tr>
        </thead>
        <tbody>
          <tr class="border-b border-slate-800/50">
            <td class="py-1.5 pr-3 text-slate-400 font-sans">Impermanent Loss</td>
            <td
              v-for="b in lp.il_curve"
              :key="`il-${b.price_change_pct}`"
              class="py-1.5 px-2 text-right text-rose-400/90"
            >
              {{ b.impermanent_loss_pct.toFixed(1) }}%
            </td>
          </tr>
          <tr>
            <td class="py-1.5 pr-3 text-slate-300 font-sans font-medium">Net vs HODL</td>
            <td
              v-for="b in lp.il_curve"
              :key="`net-${b.price_change_pct}`"
              class="py-1.5 px-2 text-right font-semibold"
              :class="b.net_lp_pnl_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'"
            >
              {{ b.net_lp_pnl_pct >= 0 ? '+' : '' }}{{ b.net_lp_pnl_pct.toFixed(1) }}%
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { LpRiskResult } from '../types/quant';

interface Props {
  lp: LpRiskResult;
  depositUsd: number;
  horizonDays: number;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  (e: 'updateLp', payload: { depositUsd: number; horizonDays: number }): void;
}>();

function onDepositChange(e: Event): void {
  emit('updateLp', {
    depositUsd: Number((e.target as HTMLSelectElement).value),
    horizonDays: props.horizonDays,
  });
}

function onHorizonChange(e: Event): void {
  emit('updateLp', {
    depositUsd: props.depositUsd,
    horizonDays: Number((e.target as HTMLSelectElement).value),
  });
}
</script>
