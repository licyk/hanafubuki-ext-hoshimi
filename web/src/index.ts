import { defineExtension, type Disposable } from "@hanafubuki/extension-sdk";
import { defineComponent, h } from "vue";
import App from "./app/App.vue";
import ServiceView from "./app/ServiceView.vue";
import "./app/style.css";

export default defineExtension({
  activate(api) {
    const locale = () => document.documentElement.lang || navigator.language;
    const Icon = defineComponent({ setup: () => () => h("svg",
      { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 1.6 },
      [h("path", { d: "M12 2C14 9 15 10 22 12C15 14 14 15 12 22C10 15 9 14 2 12C9 10 10 9 12 2Z" })]) });
    const service = api.contribute.page({ id: "service-ui", title: "Hoshimi WebUI", home: false, titleBar: false, webuiTab: true, component: ServiceView, props: { api } });
    let slots: Disposable[] = [];
    function register() {
      slots.forEach(x => x.dispose());
      slots = [
        api.contribute.page({ id: "gateway", title: "Hoshimi", description: locale().startsWith("zh") ? "在本机管理 Hoshimi 模型接口与 Agent 连接" : "Manage your local Hoshimi model API and Agent connection",
          icon: Icon, home: true, titleBar: false, webuiTab: false, component: App, props: { api } }),
        api.contribute.slot({ id: "preferences", slot: "settings:sections", title: "Hoshimi",
          icon: Icon, order: 10, component: App, props: { api } }),
      ];
    }
    const observer = new MutationObserver(register);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    register();
    api.onDispose(() => { observer.disconnect(); slots.forEach(x => x.dispose()); service.dispose(); });
  },
});
