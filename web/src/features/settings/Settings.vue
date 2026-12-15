<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  SettingsRow,
  SettingsGroup,
  SettingsSwitch,
  InfoBar,
  BaseInput,
  BaseDropdown,
} from "@hanafubuki/extension-sdk/ui";
import ResultPanel from "../../shared/ResultPanel.vue";
import ServiceOptions from "./ServiceOptions.vue";
import type { Gateway } from "../../app/gateway";
const { page } = defineProps<{ page: Gateway }>();
const { t, ui, settings, models } = page;
const model = ref("");
const updates = ref(false);
const days = ref<number | string | null>(null);
const options = computed(() => [
  { value: "", label: t("default") },
  ...Array.from(
    new Set([model.value, ...(models.value?.map((m) => m.id) ?? [])]),
  )
    .filter(Boolean)
    .map((id) => ({ value: id, label: id })),
]);
function save() {
  void page.save({
    defaultModel: model.value,
    checkUpdates: updates.value,
    statsKeepDays: Number(days.value),
  });
}
const changed = computed(
  () =>
    model.value !== (settings.value?.defaultModel ?? "") ||
    updates.value !== settings.value?.checkUpdates ||
    Number(days.value) !== settings.value?.statsKeepDays,
);
watch(
  () => settings.value,
  (value) => {
    if (!value) return;
    model.value = value.defaultModel ?? "";
    updates.value = value.checkUpdates;
    days.value = value.statsKeepDays;
  },
  { immediate: true },
);
if (!models.value && !models.busy) void models.read();
</script>
<template>
  <div class="stack">
    <ServiceOptions :page="page" />
    <ResultPanel :data="settings" :t="t">
      <div role="group" class="stack">
        <SettingsGroup title="Hoshimi">
          <SettingsRow
            :title="t('defaultModel')"
            :description="t('defaultHelp')"
            stacked
            control-id="default-model"
          >
            <BaseDropdown
              id="default-model"
              v-model="model"
              :options="options"
              :label="t('defaultModel')"
              searchable
              editable
            />
          </SettingsRow>
          <SettingsRow :title="t('updates')"
            ><SettingsSwitch v-model="updates" :aria-label="t('updates')"
          /></SettingsRow>
          <SettingsRow
            :title="t('keepDays')"
            :description="
              settings.value?.autoClean ? undefined : t('retentionOff')
            "
            control-id="keep-days"
          >
            <BaseInput
              @keydown.enter.prevent="save"
              id="keep-days"
              v-model="days"
              type="number"
              min="1"
              step="1"
              class="number"
              required
            />
          </SettingsRow>
        </SettingsGroup>
        <InfoBar
          v-if="settings.value?.restartRequired"
          severity="warning"
          :message="t('needRestart')"
        />
        <div class="line spread">
          <p class="text-secondary caption">{{ t("authHelp") }}</p>
          <button
            type="button"
            @click="save"
            class="btn btn-primary"
            :disabled="ui.busy || !changed"
          >
            {{ t("apply") }}
          </button>
        </div>
      </div>
    </ResultPanel>
  </div>
</template>
