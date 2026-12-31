<script setup lang="ts">
import { computed, onScopeDispose } from "vue";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { backendClient } from "./client";
import { BaseTabs, InfoBar, LoadingState } from "../shared/host-ui";
import { gateway, type Tab } from "./gateway";
import ServiceHeader from "../features/overview/ServiceHeader.vue";
import AgentProvider from "../features/connection/AgentProvider.vue";
import Connection from "../features/connection/Connection.vue";
import Models from "../features/connection/Models.vue";
import Channels from "../features/accounts/Channels.vue";
import Usage from "../features/usage/Usage.vue";
import Settings from "../features/settings/Settings.vue";
import ServiceOptions from "../features/settings/ServiceOptions.vue";
import ResultPanel from "../shared/ResultPanel.vue";
import { problem } from "../shared/i18n";
const { api } = defineProps<{ api: ExtensionApi }>();
const page = gateway(backendClient(api, async () => { await api.ui.openPage("service-ui"); }), document.documentElement.lang || navigator.language);
const { ui, overview, t } = page;
const tabs = computed(() => [
  { value: "models", label: t("models"), badge: page.models.value?.length },
  {
    value: "channels",
    label: t("channels"),
    badge: overview.value?.providers ?? undefined,
  },
  { value: "usage", label: t("usage") },
  { value: "settings", label: t("settings") },
]);
const components = {
  models: Models,
  channels: Channels,
  usage: Usage,
  settings: Settings,
};
onScopeDispose(page.start());
</script>
<template>
  <main class="hf-hoshimi stack">
    <ServiceHeader :page="page" />
    <InfoBar v-if="ui.offline" severity="warning" :message="t('retryLater')" />
    <InfoBar
      v-if="ui.statusError"
      severity="error"
      :message="t(ui.statusError)"
    />
    <InfoBar
      v-if="ui.error"
      severity="error"
      :message="t(ui.error)"
      :dismiss-label="t('cancel')"
      @dismiss="ui.error = null"
    />
    <InfoBar
      v-else-if="ui.notice"
      severity="success"
      :message="t(ui.notice)"
      :dismiss-label="t('cancel')"
      @dismiss="ui.notice = null"
    />
    <InfoBar
      v-if="ui.service?.issue"
      severity="error"
      :message="t(problem(ui.service.issue))"
    />
    <InfoBar
      v-if="ui.service?.restartRequired"
      severity="warning"
      :message="t('needRestart')"
    />
    <AgentProvider v-if="ui.service" :page="page" :service="ui.service" />
    <template v-if="ui.service?.state === 'ready'">
      <ResultPanel :data="overview" :t="t" :retry="page.refresh">
        <Connection v-if="overview.value" :page="page" :meta="overview.value" />
      </ResultPanel>
      <template v-if="overview.value?.authorized">
        <BaseTabs
          :items="tabs"
          :label="t('sections')"
          :model-value="ui.tab"
          @update:model-value="page.select($event as Tab)"
        />
        <Transition name="fade-through" mode="out-in">
          <component :is="components[ui.tab]" :key="ui.tab" :page="page" />
        </Transition>
      </template>
      <ServiceOptions v-else-if="!overview.busy" :page="page" />
    </template>
    <template v-else-if="ui.service">
      <LoadingState
        v-if="['starting', 'restarting', 'stopping'].includes(ui.service.state)"
        :text="t(ui.service.state)"
      />
      <InfoBar
        v-else-if="ui.service.state === 'unreachable'"
        severity="warning"
        :message="t('unreachable')"
      />
      <p v-else class="text-secondary">{{ t("stoppedHelp") }}</p>
      <ServiceOptions :page="page" />
    </template>
    <LoadingState v-else-if="!ui.offline && !ui.error" :text="t('loading')" />
  </main>
</template>
