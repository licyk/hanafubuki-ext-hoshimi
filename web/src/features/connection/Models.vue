<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { BaseInput, StatusBadge } from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import CopyValue from "../../shared/CopyValue.vue";
import ResultPanel from "../../shared/ResultPanel.vue";
const { page } = defineProps<{ page: Gateway }>();
const { models, t } = page;
const query = ref("");
const limit = ref(12);
watch(query, () => (limit.value = 12));
const matches = computed(() => {
  const term = query.value.toLowerCase().trim();
  return (
    models.value?.filter((m) =>
      [m.name, m.id, m.provider].some((v) => v.toLowerCase().includes(term)),
    ) ?? []
  );
});
</script>
<template>
  <ResultPanel :data="models" :t="t">
    <div class="line spread">
      <BaseInput
        v-model="query"
        class="search"
        type="search"
        :aria-label="t('searchModel')"
        :placeholder="t('searchModel')"
      />
      <span class="caption text-secondary"
        >{{ matches.length }} {{ t("models") }}</span
      >
    </div>
    <p v-if="!matches.length" class="empty text-secondary">
      {{ t("noMatch") }}
    </p>
    <ul v-else class="card-list">
      <li
        v-for="m in matches.slice(0, limit)"
        :key="m.provider + ':' + m.id"
        class="surface-card line spread row"
      >
        <div class="stack close">
          <div class="line">
            <h3>{{ m.name }}</h3>
            <span class="caption text-secondary">{{ m.provider }}</span>
            <StatusBadge
              v-if="m.id === page.overview.value?.defaultModel"
              tone="accent"
              >{{ t("default") }}</StatusBadge
            >
          </div>
          <CopyValue
            :text="m.id"
            :label="m.id"
            :t="t"
            class="caption text-secondary"
          />
        </div>
        <div class="line">
          <StatusBadge v-if="m.unavailable" tone="warning">{{
            t("unavailable")
          }}</StatusBadge>
          <StatusBadge v-if="m.tools" tone="neutral">{{
            t("tools")
          }}</StatusBadge>
          <StatusBadge v-if="m.vision" tone="neutral">{{
            t("vision")
          }}</StatusBadge>
          <span v-if="m.context" class="caption text-secondary">{{
            m.context.toLocaleString(page.locale.value)
          }}</span>
        </div>
      </li>
    </ul>
    <button
      v-if="limit < matches.length"
      class="btn"
      type="button"
      @click="limit += 24"
    >
      {{ t("more") }} · {{ matches.length - limit }}
    </button>
  </ResultPanel>
</template>
