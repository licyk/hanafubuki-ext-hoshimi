<script setup lang="ts">
import { onMounted, ref } from "vue";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { backendClient } from "./client";
import { language } from "../shared/i18n";
const { api } = defineProps<{ api: ExtensionApi }>();
const { t } = language(document.documentElement.lang || navigator.language);
const url = ref("");
const failed = ref(false);
const client = backendClient(api, async value => { url.value = value; });
onMounted(async () => {
  try {
    const { url: location } = await client.call<{url:string}>("service.webview");
    await client.openServiceWebview(location);
  } catch { failed.value = true; }
});
</script>
<template>
  <div class="hf-hoshimi service-view">
    <div class="line spread row">
      <button class="btn" type="button" @click="api.ui.openPage('gateway')">Hoshimi · {{ t("gateway") }}</button>
      <button v-if="url" class="btn" type="button" @click="api.ui.openExternal(url)">{{ t("openBrowser") }}</button>
    </div>
    <p v-if="failed">{{ t("webviewFailed") }}</p>
    <iframe v-if="url" :src="url" title="Hoshimi" sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads" referrerpolicy="no-referrer" />
  </div>
</template>
<style scoped>
.service-view { height: 100%; min-height: 60vh; display:flex; flex-direction:column; }
iframe { flex: 1; width:100%; min-height: 55vh; border: 0; }
</style>
