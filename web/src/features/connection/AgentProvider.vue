<script setup lang="ts">
import { computed } from "vue";
import {
  BaseDropdown,
  BaseSwitch,
  StatusBadge,
  InfoBar,
  type StatusTone,
} from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import type { Service } from "../../shared/contracts";
import type { Key } from "../../shared/i18n";

const { page, service } = defineProps<{ page: Gateway; service: Service }>();
const { ui, t } = page;
const protocols = [
  { value: "responses", label: "Responses" },
  { value: "chatCompletions", label: "Chat Completions" },
];
const statuses: Record<Service["provider"]["state"], [Key, StatusTone]> = {
  offline: ["providerOffline", "neutral"],
  waitingForAgent: ["providerWaiting", "info"],
  disabled: ["providerDisabled", "neutral"],
  ready: ["providerReady", "accent"],
  connected: ["providerConnected", "success"],
  unauthorized: ["providerUnauthorized", "warning"],
  noModels: ["providerEmpty", "warning"],
  failed: ["providerFailed", "danger"],
};
const status = computed<[Key, StatusTone]>(() =>
  !service.autoRegister
    ? ["registrationOff", "neutral"]
    : service.state !== "ready"
      ? ["providerOffline", "neutral"]
      : statuses[service.provider.state],
);
const canQuery = computed(
  () =>
    service.state === "ready" &&
    service.autoRegister &&
    !["offline", "disabled", "waitingForAgent"].includes(
      service.provider.state,
    ),
);
</script>
<template>
  <section class="surface-card stack block" :aria-label="t('builtinAgent')">
    <div class="line spread">
      <div class="line">
        <h2>{{ t("builtinAgent") }}</h2>
        <span role="status"
          ><StatusBadge dot :tone="status[1]">{{
            t(status[0])
          }}</StatusBadge></span
        >
        <span
          v-if="canQuery && service.provider.modelCount !== null"
          class="caption"
          >{{ t("models") }} · {{ service.provider.modelCount }}</span
        >
      </div>
      <label class="line"
        >{{ t("register")
        }}<BaseSwitch
          :aria-label="t('register')"
          :disabled="ui.busy"
          :model-value="service.autoRegister"
          @update:model-value="page.saveProvider({ autoRegister: $event })"
      /></label>
    </div>
    <div v-if="service.autoRegister" class="line spread">
      <div class="line">
        <BaseDropdown
          :options="protocols"
          :label="t('protocol')"
          :model-value="service.agentProtocol"
          :disabled="ui.busy"
          @update:model-value="
            page.saveProvider({
              agentProtocol: $event as Service['agentProtocol'],
            })
          "
        />
        <span v-if="canQuery" class="caption text-secondary">{{
          t(
            service.provider.credentialConfigured
              ? "credentialSet"
              : "credentialMissing",
          )
        }}</span>
      </div>
      <div class="line">
        <button
          v-if="
            service.state === 'ready' &&
            ['failed', 'offline', 'waitingForAgent'].includes(
              service.provider.state,
            )
          "
          type="button"
          class="btn btn-sm"
          :disabled="ui.busy"
          @click="page.retryProvider()"
        >
          {{ t("retry") }}
        </button>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="!canQuery || ui.busy"
          @click="page.testProvider()"
        >
          {{ t("testProvider") }}
        </button>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="!canQuery || ui.busy"
          @click="page.refreshModels()"
        >
          {{ t("refreshModels") }}
        </button>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="ui.busy"
          @click="page.agent()"
        >
          {{ t("agent") }}
        </button>
      </div>
    </div>
    <p v-else class="text-secondary">{{ t("apiIndependent") }}</p>
    <InfoBar
      v-if="canQuery && service.provider.state === 'unauthorized'"
      severity="warning"
      :message="t('fixAccess')"
    />
  </section>
</template>
