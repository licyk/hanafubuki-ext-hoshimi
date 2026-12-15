<script setup lang="ts">
import { computed } from "vue";
import {
  BaseTabs,
  DescriptionList,
  RefreshButton,
} from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import ResultPanel from "../../shared/ResultPanel.vue";
const { page } = defineProps<{ page: Gateway }>();
const { ui, t, usage, locale } = page;
const ranges = computed(() => [
  { value: "day", label: t("today") },
  { value: "7d", label: t("week") },
]);
const count = (value: number) => value.toLocaleString(locale.value);
const summary = computed(() => {
  const data = usage.value;
  if (!data) return [];
  return [
    { label: t("calls"), value: data.calls },
    { label: t("failures"), value: data.failed },
    { label: t("total"), value: data.input + data.output },
  ];
});
const details = computed(() => {
  const data = usage.value;
  if (!data) return [];
  return [
    { label: t("input"), value: count(data.input) },
    { label: t("output"), value: count(data.output) },
    { label: t("reasoning"), value: count(data.reasoning) },
    { label: t("cacheRead"), value: count(data.cache_read) },
    { label: t("cacheWrite"), value: count(data.cache_write) },
    { label: t("noUsage"), value: count(data.no_usage) },
  ];
});
</script>
<template>
  <div class="stack">
    <div class="line spread">
      <BaseTabs
        :model-value="ui.range"
        :items="ranges"
        :label="t('usage')"
        selection-mode="radio"
        @update:model-value="page.setRange($event === '7d' ? '7d' : 'day')"
      />
      <div class="line">
        <span v-if="usage.updated" class="caption text-secondary"
          >{{ t("updated") }}
          {{ new Date(usage.updated).toLocaleTimeString(locale) }}</span
        >
        <RefreshButton
          :label="t('refresh')"
          icon-only
          :busy="usage.busy"
          @click="usage.read()"
        />
      </div>
    </div>
    <ResultPanel :data="usage" :t="t">
      <div class="totals">
        <div
          v-for="item in summary"
          :key="item.label"
          class="surface-card block stack close"
        >
          <span class="caption text-secondary">{{ item.label }}</span><strong>{{
            count(item.value)
          }}</strong>
        </div>
      </div>
      <div class="surface-card block"><DescriptionList :rows="details" /></div>
    </ResultPanel>
  </div>
</template>
<style scoped>
.totals {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr));
  gap: var(--space-2);
}
strong {
  font: var(--type-title);
  font-variant-numeric: tabular-nums;
}
</style>
