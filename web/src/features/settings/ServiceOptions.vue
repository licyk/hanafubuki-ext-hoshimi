<script setup lang="ts">
import { ref, watch } from "vue";
import {
  SettingsGroup,
  SettingsRow,
  SettingsSwitch,
  BaseInput,
} from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
const { page } = defineProps<{ page: Gateway }>();
const { ui, t } = page;
const automatic = ref(false);
const port = ref<number | string | null>(null);
watch(
  () => ui.service?.autoStart,
  (value) => (automatic.value = value ?? false),
  { immediate: true },
);
watch(
  () => ui.service?.configuredPort,
  (value) => (port.value = value ?? null),
  { immediate: true },
);
</script>
<template>
  <div role="group" class="stack">
    <SettingsGroup :title="t('service')">
      <SettingsRow :title="t('autoStart')" :description="t('autoHelp')">
        <SettingsSwitch v-model="automatic" :aria-label="t('autoStart')" />
      </SettingsRow>
      <SettingsRow
        :title="t('port')"
        :description="t('local')"
        control-id="gateway-port"
      >
        <BaseInput
          @keydown.enter.prevent="page.saveConnection(automatic, Number(port))"
          id="gateway-port"
          v-model="port"
          type="number"
          min="1"
          max="65535"
          step="1"
          required
          class="number"
        />
      </SettingsRow>
    </SettingsGroup>
    <div class="line right">
      <button
        type="button"
        @click="page.saveConnection(automatic, Number(port))"
        class="btn"
        :disabled="
          ui.busy ||
          (automatic === ui.service?.autoStart &&
            Number(port) === ui.service?.configuredPort)
        "
      >
        {{ t("apply") }}
      </button>
    </div>
  </div>
</template>
