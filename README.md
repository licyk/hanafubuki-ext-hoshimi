# Hoshimi for Hanafubuki v2

[中文](#中文) · [Latest release](https://github.com/licyk/hanafubuki-ext-hoshimi/releases/latest) · [Hoshimi](https://github.com/licyk/Hoshimi)

Hanafubuki 0.5.3 or newer is required. Install the ZIP and enable the extension. The host installs Hoshimi 0.6.40 into its extension-private Python user-site. One local model API serves all workspaces. By default the backend starts an isolated local child and registers its own Agent provider once it is healthy. Open **Hoshimi** from Home or Settings to access the native dashboard; **Open Hoshimi** opens the full local UI on an extension page. For advanced functions requiring first-party browser state, use **Open in browser**. No user login data is passed to the embedded URL. The full WebUI is a host-managed persistent extension tab: switching away retains its page, and closing the tab releases it.

- Dashboard: API address, models, channel health, masked account status, statistics and service configuration. The extension's native sign-in flow opens the provider consent in the system browser and keeps credentials and callbacks in Hoshimi; pending flows expire and are retired on cancel or stop.
- Local startup: the default is 127.0.0.1:10600. The supervisor binds literal loopback without DNS/mDNS lookups. A busy port is reported, not silently replaced. Stop/restart from the panel; auto-start and Agent registration are independent. The child uses the extension-private data directory and a parent-owned lifetime pipe; exiting the backend cannot leave its child running. Authenticated SDK requests to literal loopback IPs bypass proxies in the supervisor only. Non-loopback requests retain normal proxy routing; the Hoshimi child and user proxy settings are unchanged.
- Data: retained extension data preserves Hoshimi settings, provider accounts and usage. Management credentials are saved only after verifying them via the host keyring. The v2 keyring namespace differs; sign in again if required. Old v1 credentials are not automatically copied or deleted.
- Agent: v2 exposes revision-checked registry snapshot/write/models instead of v1 task leases. The extension stores only its generated provider ID in its own data, never adopts or changes unrelated providers, preserves the owned provider's model key and headers, and disables that provider when the gateway normally stops or automatic registration is off. Normal restart re-enables it if it was disabled by the extension. Abrupt termination of the host can leave a disconnected, durable provider record until the next activation; this is a v2 host limitation. No model traffic is proxied through the host.
- Model API key and management token are separate. Configure the model key for the Hoshimi provider in **Settings → Agent**, and refresh models. Choose Responses (default) or Chat Completions in the panel. Use the management token only for the dashboard's unlock and the full WebUI. Keep secrets out of URLs and ordinary extension settings.

The model API base URL shown by the dashboard is typically `http://127.0.0.1:10600/v1`. Connect with `GET /v1/models`, `POST /v1/responses`, `POST /v1/chat/completions`, or Anthropic-compatible `POST /v1/messages`.

## 中文

需要 Hanafubuki 0.5.3 及以上。安装 ZIP 并启用扩展；宿主在扩展私有 Python user-site 安装 Hoshimi 0.6.40。扩展在首页和全局设置提供原生管理面板，查看模型、渠道、脱敏账户和用量，控制启动、停止、重启和端口。点击「打开 Hoshimi 界面」在扩展页面内嵌完整 WebUI；依赖浏览器一方状态的高级操作，可选择「在浏览器中打开」。完整 WebUI 由宿主管理持久化扩展标签，切换页面保留状态，关闭标签释放页面。

- 默认监听 127.0.0.1:10600，端口占用时明确报错，不联系其他进程。扩展宿主进程监听字面量回环地址，不等待 DNS/mDNS 查询。服务子进程由扩展直接管理，父进程退出时生命周期管道随即释放。扩展宿主进程的 SDK 对字面量回环 IP 的鉴权请求不经过代理，非回环请求保留正常代理处理，不改变 Hoshimi 子进程或用户代理设置。
- 保留扩展私有 data/ 配置、账户、使用统计；不访问独立 Hoshimi 应用的用户目录。v2 keyring 命名空间不同，旧管理凭据不迁移、不删除，如需要请重新授权。
- 原生面板通过宿主 auth/credentials 接口打开 OAuth 浏览器并清理授权会话。管理令牌先验证才能记入系统 keyring；模型密钥在 Agent 的 Hoshimi Provider 上配置，两者互相独立。
- 自动注册使用 v2 宿主 revision-checked provider registry。只管理由扩展创建且记录 ID 的 Provider，保留其 API key、自定义请求头、用户禁用选择，不修改其他 Provider；正常停机或关闭自动注册时禁用该 Provider，重新启动后恢复。宿主异常退出可能暂留断开的 Provider 条目，下一次激活协调修复（v2 缺少旧 lease 接口）。
- 自动启动、自动注册独立控制；未自动注册时本机 API 仍可供其他客户端使用。默认协议 Responses，可改 Chat Completions。

## Development

Use the official Python SDK 0.5.3 and Hoshimi wheel. Tests create isolated temporary data, local subprocesses, a mock authenticated Host Bridge, and mock credential/provider operations. No actual user account or paid model requests are needed.

```sh
python -m pip install -r requirements.txt pytest httpx ruff jsonschema
python -m ruff check backend tests scripts
python -m pytest -q --ignore=tests/test_package.py
cd web
npm ci
bun run check
bun run test
bun run build
bun run test:bundle
cd ..
python -m pytest -q tests/test_package.py
python scripts/package.py
```

The Vite build produces a single native ESM and scoped CSS using the host's actual Vue/UI runtime. Do not commit generated `dist/`. The distribution contains `extension.json`, backend, and built frontend at the ZIP root; the updater uses `latest.json`. Git tags matching `v<manifest.version>` initiate automatic build and release.
