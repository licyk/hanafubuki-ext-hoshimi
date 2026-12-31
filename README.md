# Hoshimi for Hanafubuki

[中文](#中文) · [Latest release](https://github.com/licyk/hanafubuki-ext-hoshimi/releases/latest) · [Hoshimi](https://github.com/licyk/Hoshimi)

Install the ZIP in Hanafubuki 0.4.80 or later in the 0.4 series and enable the extension. One local gateway serves all workspaces and external clients. On first use, allow time for the host to install Hoshimi 0.6.40 and its WebUI. By default, the backend starts the service and registers **Hoshimi** with the built-in Agent as soon as the gateway is healthy. You can select a model without opening the dashboard. Open **Hoshimi** from Home or the WebUI tab picker to open its full WebUI once the gateway is ready. Return to the management dashboard with Back.

- **Dashboard** shows the active API address, model IDs and capabilities, channel health, masked account status and usage for today or seven days. Adjust the default model, update checks and statistics retention. Refresh or retry individual sections. Large catalogs can exceed the panel's 512 KiB management response limit. Open the full WebUI for those details.
- **Sign in** from Channels. The system browser handles provider consent. Follow the device code or manual prompt shown for your provider. Reopen the dashboard to resume a pending exchange. Cancel there to end it. Hoshimi owns provider credentials, callbacks and refresh. The extension asks the host to open sign-in links only for the declared domains.
- **Open Hoshimi** embeds the running service in a persistent WebUI tab. Switching tabs preserves the open document; the host's reload and back actions work as usual. Closing the tab only closes that WebUI, without stopping the API or withdrawing the Agent provider. When auto-start is off and the service is stopped, the dashboard stays available for manual start. Stop or restart from the dashboard. Disabling or uninstalling the extension or quitting Hanafubuki also stops the process and retires its page.
- **Startup** defaults to automatic on `127.0.0.1:10600`. Turn it off or change the port in extension settings or on the dashboard. Restart after a port change. A busy port is reported and never silently replaced. If startup fails, check dependencies, the process permission and the selected port.
- **Storage** stays in `data/` below the extension's host-managed data directory through `HOSHIMI_DATA_DIR`. Upgrades and uninstalling with data retained preserve configuration, provider accounts and usage. Deleting extension data removes these. Use **Forget** before removal if you also want to clear a remembered management token.

### Use the built-in Agent

1. Select **Hoshimi** in the model picker. Choose a model to start a new turn. The initial protocol is Responses. Switch to Chat Completions in the extension settings if your model needs it. The existing default, manual disablement and model overrides are preserved.
2. For authentication, open **Settings → Agent → Plugin management → Agent contributions**. On the Hoshimi record open **Model API key**, enter the same value as `server.model_api_key` in Hoshimi, save and refresh models. You can show, hide, copy and replace the key here. Clear and save to remove it. The dashboard receives only the credential flag, connection state and model count.
3. If waiting for the Agent, enable it. If no models are available, add a channel or check the model catalog. For failed registration, use **Retry**. A connection test asks the Agent for the model list. Refresh also reloads the dashboard catalog when visible.
4. **Auto-start** and **automatic registration** are independent. With auto-start off, start the gateway when you need it. With registration off, the external API and WebUI remain usable. Stop or restart withdraws the old endpoint. The next healthy start can bind a different port to the same provider.

### Connect a client

Copy the base URL shown by the dashboard, normally `http://127.0.0.1:10600/v1`. Use the model ID exactly as listed. Traffic, including streams and cancellation, goes directly to Hoshimi.

| Client | Setup |
| --- | --- |
| Hanafubuki Agent | Use the automatically registered provider above. You can also add a separately managed connection using its base URL. |
| OpenAI-compatible | Discover via `GET /v1/models` and use `POST /v1/responses` or `POST /v1/chat/completions`. |
| Anthropic-compatible | Use `POST /v1/messages`. If a client appends `/v1/messages` itself, give it the server origin. |

**Credentials** are independent. Configure `server.model_api_key` in Hoshimi for model clients. Use `server.access_token` only for management. Set both if other local users should not have open access. The dashboard verifies a management token before offering to remember it in the system keyring. If the keyring is unavailable you can still unlock for the running session. Sign in separately inside the WebUI when prompted. Keep secrets out of URLs, prompts and ordinary extension settings.

## 中文

在 Hanafubuki 0.4.80 及以上的 0.4 系列版本中安装发行 ZIP 并启用。整个应用共用一份本地 API 服务，无需创建实例。首次启用时，宿主会安装 Hoshimi 0.6.40 及其 WebUI。服务就绪后默认自动注册到内置 Agent，可直接选择模型。从首页或右上角 WebUI 标签入口打开 **Hoshimi**，服务就绪后直接进入完整界面，返回可管理网关。

1. **服务与面板**。默认随扩展启动，仅监听 `127.0.0.1:10600`。在扩展设置或面板关闭自动启动、调整端口，端口变更后重启生效。端口冲突时选择其他可用端口。启动失败时检查扩展依赖与进程权限。
2. **渠道与用量**。在渠道页添加或重新授权账号，在系统浏览器确认授权，按提示输入设备码或回调信息。重新进入渠道页可继续待处理的授权，也可取消。上游账号和令牌由 Hoshimi 保存并续期。面板显示脱敏状态、模型能力、今日或七天用量，支持调整默认模型、更新检查及统计保留天数。
3. **完整界面**。点击“打开 Hoshimi 界面”可进入宿主 WebUI 标签页，切换标签时保留页面状态，使用宿主的刷新、返回按钮。各分区可单独重试。管理响应超过 512 KiB 时到完整界面查看。关闭标签仅关闭该界面，不中断 API 或撤销 Agent 提供商。关闭自动启动且服务未运行时保留管理面板，可手动启动。停止、重启、停用扩展、卸载及退出应用都会收回原任务的页面。
4. **外部应用**。复制面板上的基础地址（默认 `http://127.0.0.1:10600/v1`）和模型 ID。外部程序可直接调用上表中的三个协议端点，流式输出和取消由 Hoshimi 处理。
5. **鉴权**。完整界面中分别设置模型密钥 `server.model_api_key` 和管理令牌 `server.access_token`。未配置时，对应接口可由本机其他程序访问。面板仅用管理令牌解锁管理接口，可以选择保存到系统钥匙串。钥匙串不可用时可在本次运行中使用。完整 WebUI 需要单独登录。勿将令牌放进 URL、普通设置或提示词。
6. **数据保留**。扩展使用宿主管理的扩展数据目录下的 `data/` 作为 `HOSHIMI_DATA_DIR`。升级或卸载时保留数据可留下配置、账号和用量。删除数据会一并清除这些内容。如需清除已保存的管理令牌，先在面板中选择忘记。

### 内置 Agent

1. 在模型选择器中选择 **Hoshimi** 和模型，开始新回合。默认使用 Responses。若模型需要 Chat Completions，可在扩展设置中切换。保留默认提供商、用户手动停用的选择和单个模型的覆盖设置。
2. 需要鉴权时，打开“设置 → Agent → 插件管理 → Agent 能力”，在 Hoshimi 的“模型 API 密钥”中填入与 `server.model_api_key` 一致的值，保存后刷新模型。可以显示、隐藏、复制和替换密钥。清空并保存会删除密钥。扩展面板仅看到密钥配置标志、连接状态和模型数量。
3. 等待 Agent 时请先启用 Agent。没有可用模型时添加渠道或检查模型目录。注册失败可单独重试。“测试连接”请 Agent 查询模型列表。“刷新模型”还会更新当前显示的面板目录。
4. 自动启动和自动注册可分别控制。关闭自动启动后，按需手动启动。关闭自动注册时，外部 API 和 WebUI 继续工作。停止、重启都会撤下旧地址。服务重新就绪后可以将新端口绑定到原提供商。

## Development

Use an isolated Python 3.11+ environment. Service tests launch Hoshimi on temporary loopback ports and use temporary data. They do not require a personal upstream account.

```sh
python -m pip install -r requirements.txt 'pykardia[host]==0.7.0' pytest httpx ruff ty
python -m ruff check backend tests scripts
python -m ty check backend tests scripts
python -m pytest -q
cd web
npm ci
bun run check
bun run test
bun run build
cd ..
python scripts/package.py
```

The committed `ui/` is built from `web/`. The package script writes an installable ZIP and the update feed `dist/latest.json`. The host supplies Vue, the frame SDK, theme tokens and UI components.
