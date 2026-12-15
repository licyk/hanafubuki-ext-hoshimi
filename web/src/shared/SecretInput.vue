<script setup lang="ts">
import { ref, watch } from "vue";
import { BaseInput } from "@hanafubuki/extension-sdk/ui";
import type { Translate } from "./i18n";
defineProps<{ t: Translate }>();
const value = defineModel<string>({ required: true });
const shown = ref(false);
watch(value, (current) => {
  if (!current) shown.value = false;
});
</script>
<template>
  <BaseInput
    v-model="value"
    :type="shown ? 'text' : 'password'"
    autocomplete="off"
    spellcheck="false"
    autocapitalize="off"
    autocorrect="off"
  >
    <template #trailing>
      <button
        type="button"
        class="btn btn-subtle btn-sm"
        :aria-label="t(shown ? 'hideInput' : 'revealInput')"
        :title="t(shown ? 'hideInput' : 'revealInput')"
        @click="shown = !shown"
      >
        {{ t(shown ? "hide" : "show") }}
      </button>
    </template>
  </BaseInput>
</template>
