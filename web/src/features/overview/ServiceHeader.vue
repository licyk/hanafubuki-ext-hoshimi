<script setup lang="ts">
import { computed } from "vue";
import { StatusBadge, RefreshButton } from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
const { page } = defineProps<{ page: Gateway }>();
const { t, ui } = page;
const active = computed(() => ui.service?.state === "ready");
const tone = computed(() =>
  active.value
    ? "success"
    : ui.service?.state === "failed"
      ? "danger"
      : ui.service?.port
        ? "warning"
        : "neutral",
);
</script>
<template>
  <header class="line spread">
    <div class="line">
      <div class="brand" aria-hidden="true">
        <svg
          viewBox="0 0 40 40"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linejoin="round"
        >
          <path
            d="M20 4C22 16 24 18 36 20C24 22 22 24 20 36C18 24 16 22 4 20C16 18 18 16 20 4Z"
          />
          <path d="M31 4v8m-4-4h8M8 28v6m-3-3h6" stroke-linecap="round" />
        </svg>
      </div>
      <div>
        <h1>Hoshimi</h1>
        <div class="caption text-secondary">
          {{ t("gateway")
          }}<span v-if="page.overview.value?.version">
            · v{{ page.overview.value.version }}</span
          >
        </div>
      </div>
      <StatusBadge
        v-if="ui.service"
        :tone="tone"
        dot
        :pulse="
          ui.service.state === 'starting' || ui.service.state === 'restarting'
        "
        >{{ t(ui.service.state) }}</StatusBadge
      >
    </div>
    <div class="line">
      <RefreshButton
        :label="t('refresh')"
        :busy="ui.refreshing"
        :disabled="ui.busy || ui.offline"
        icon-only
        @click="page.refresh()"
      />
      <template v-if="ui.service?.port">
        <button
          v-if="active"
          class="btn btn-primary"
          type="button"
          :disabled="ui.busy"
          @click="page.open()"
        >
          {{ t("open") }}
        </button>
        <button
          v-if="active || ui.service.state === 'unreachable'"
          class="btn"
          type="button"
          :disabled="ui.busy"
          @click="page.service('restart')"
        >
          {{ t("restart") }}
        </button>
        <button
          class="btn"
          type="button"
          :disabled="ui.busy || ui.service.state === 'stopping'"
          @click="page.service('stop')"
        >
          {{ t("stop") }}
        </button>
      </template>
      <button
        v-else-if="ui.service"
        class="btn btn-primary"
        type="button"
        :disabled="ui.busy || ui.offline"
        @click="page.service('start')"
      >
        {{ t("start") }}
      </button>
    </div>
  </header>
</template>
<style scoped>
.brand {
  background: var(--fill-subtle-selected);
  color: var(--accent-text);
  border-radius: var(--radius-overlay);
  padding: var(--space-2);
}
svg {
  display: block;
  width: 32px;
  height: 32px;
}
</style>
