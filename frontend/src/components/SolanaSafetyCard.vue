<template>
  <section class="bg-[#0d1424] border border-slate-800/80 rounded-xl p-4 flex flex-col justify-between gap-3">
    <div class="flex items-start justify-between gap-3">
      <div>
        <div class="flex items-center gap-2">
          <h3 class="text-sm font-semibold text-slate-100">Solana On-Chain Mint Audit</h3>
          <span
            class="text-[10px] font-bold px-2 py-0.5 rounded-full border"
            :class="tierBadgeClass"
          >
            {{ audit.risk_tier }} RISK
          </span>
        </div>
        <p class="text-xs text-slate-400 mt-0.5 font-mono">
          Mint: {{ shortMint }} · Decimals: {{ audit.decimals }}
        </p>
      </div>

      <div class="text-right">
        <div class="text-xl font-bold font-mono" :class="scoreTextClass">
          {{ audit.safety_score.toFixed(0) }}<span class="text-xs text-slate-500">/100</span>
        </div>
        <a
          :href="`https://solscan.io/token/${audit.mint_address}`"
          target="_blank"
          rel="noopener noreferrer"
          class="text-[11px] text-cyan-400 hover:underline"
        >
          Verify on Solscan ↗
        </a>
      </div>
    </div>

    <div class="grid grid-cols-2 gap-2.5 text-xs">
      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-slate-400 text-[11px]">Mint Authority</div>
        <div
          class="mt-1 font-semibold font-mono flex items-center gap-1.5"
          :class="audit.mint_authority_active ? 'text-rose-400' : 'text-emerald-400'"
        >
          <span>{{ audit.mint_authority_active ? '⚠ ACTIVE (Inflation)' : '✓ REVOKED (Immutable)' }}</span>
        </div>
      </div>

      <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80">
        <div class="text-slate-400 text-[11px]">Freeze Authority</div>
        <div
          class="mt-1 font-semibold font-mono flex items-center gap-1.5"
          :class="audit.freeze_authority_active ? 'text-rose-400' : 'text-emerald-400'"
        >
          <span>{{ audit.freeze_authority_active ? '⚠ ACTIVE (Freeze Risk)' : '✓ REVOKED (Safe)' }}</span>
        </div>
      </div>
    </div>

    <div class="p-2.5 rounded-lg bg-[#080d18] border border-slate-800/80 text-xs">
      <div class="flex items-center justify-between">
        <span class="text-slate-400 text-[11px]">Supply &amp; Top-10 Concentration</span>
        <span v-if="audit.top10_holders_pct > 0" class="font-mono text-amber-300 font-semibold">
          Top 10: {{ audit.top10_holders_pct.toFixed(1) }}%
        </span>
        <span v-else class="font-mono text-slate-400 text-[11px]">
          Supply: {{ formatSupply(audit.total_supply_ui) }}
        </span>
      </div>
      <div v-if="audit.warnings.length > 0" class="mt-1.5 space-y-1">
        <p
          v-for="(warn, idx) in audit.warnings"
          :key="idx"
          class="text-[11px] text-slate-300 leading-snug"
        >
          • {{ warn }}
        </p>
      </div>
      <p v-else class="mt-1 text-[11px] text-emerald-400/90">
        • Both Mint and Freeze authorities are permanently renounced on Solana Mainnet.
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { SolanaSafetyAudit } from '../types/quant';

interface Props {
  audit: SolanaSafetyAudit;
}

const props = defineProps<Props>();

const shortMint = computed(() => {
  const m = props.audit.mint_address;
  return m.length > 14 ? `${m.slice(0, 6)}...${m.slice(-6)}` : m;
});

const tierBadgeClass = computed(() => {
  switch (props.audit.risk_tier) {
    case 'LOW':
      return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
    case 'MODERATE':
      return 'bg-amber-500/15 text-amber-300 border-amber-500/40';
    case 'HIGH':
      return 'bg-orange-500/20 text-orange-300 border-orange-500/40';
    default:
      return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
  }
});

const scoreTextClass = computed(() => {
  if (props.audit.safety_score >= 80) return 'text-emerald-400';
  if (props.audit.safety_score >= 60) return 'text-amber-400';
  return 'text-rose-400';
});

function formatSupply(val: number): string {
  if (val >= 1_000_000_000) return `${(val / 1_000_000_000).toFixed(2)}B`;
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
  return val.toFixed(0);
}
</script>
