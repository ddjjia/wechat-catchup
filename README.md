# wechat-catchup

把错过的微信群讨论，读成一份五分钟的摘要。Mac 通过 TraceMemo 同步你授权的群。你在 ChatGPT 说「从我上次看完的地方继续」时，当前聊天模型才读取一段原文，按话题写成阅读卡。关掉聊天，下次还能接着读。

![虚构徒步群的阅读卡。第一个话题展开了三条原消息，第二个话题保持折叠。](docs/preview.jpg)

图里的徒步群和五条消息都是虚构的。克隆仓库后打开 [交互预览](docs/preview.html)，点「原消息」即可核对两条路线的距离、爬升和最终集合时间。预览可以离线使用，无需连接微信。

## 安装到 Mac

1. 准备一台有本地微信历史的 Mac，安装 TraceMemo，按其官方说明连接自己的微信账号。在 TraceMemo 的 API 中心开启本地 Reader 服务并取得 Reader API Token。本项目对接的是 Reader 接口版本 `1.4.0`，监听地址为 `127.0.0.1:6131`。[TraceMemo 项目与安装说明](https://github.com/Wxw-Gu/TraceMemo) · [本地 API 说明](https://github.com/Wxw-Gu/TraceMemo/blob/main/docs/agent/api-security.md)
2. 确认 `/usr/bin/python3 --version` 为 Python 3.9 或更新版本。macOS 若提示缺少命令行开发工具，可运行 `xcode-select --install`。本项目只用 Python 标准库。
3. 在终端克隆仓库，运行安装程序。在隐藏输入框粘贴 **Reader API Token**。该 Token 用于调用本机 API。

```sh
git clone https://github.com/ddjjia/wechat-catchup.git
cd wechat-catchup
./install --token
./wechat-catchup doctor
```

看到 `"ready": true` 和 `"reader_version": "1.4.0"` 即可继续。要先体验界面，可直接运行 `open docs/preview.html`。安装目录要保留，后台任务会从这里启动。

### 授权第一个群

初次安装的授权列表为空。先搜索群名，将结果里的 `group_id` 和完整群名分别填入下面的命令。

```sh
./wechat-catchup groups '群名关键词'
./wechat-catchup authorize '搜索结果里的群 ID'
./wechat-catchup sync '完整群名'
./wechat-catchup status '完整群名'
```

`status` 返回本机覆盖时间、缓存条数、上次同步时间和个人阅读进度。取消授权可运行 `./wechat-catchup revoke '完整群名'`，此后停止同步和远程读取，保留已有阅读位置。手机历史需要先迁入电脑，后续扫描才能发现。

### 接入 ChatGPT 和 iPhone

每位使用者连接自己的 Mac 与 ChatGPT 工作区。私有隧道会从 Mac 主动连接 OpenAI；ChatGPT 添加的是你工作区里的个人插件。[OpenAI 私有隧道教程](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) · [ChatGPT 自定义 MCP 连接说明](https://developers.openai.com/plugins/deploy/connect-chatgpt)

1. 在 OpenAI Platform 的 Tunnels 设置创建隧道并关联目标 ChatGPT 工作区，记下 `tunnel_id`。需要该工作区允许添加自定义 MCP 服务，并具备隧道运行权限。
2. 从官方发行页下载适合 Mac 芯片的 `tunnel-client` 并解压。本项目的启动器使用 `runtimes connect`，可先运行 `tunnel-client runtimes connect --help` 检查。若工具未加入 PATH，下一步直接输入它的绝对路径。[官方下载](https://github.com/openai/tunnel-client/releases)
3. 运行下列命令，按提示输入客户端路径、隧道 ID 和具有运行权限的 API key。这个 key 只用于隧道鉴权。摘要由当前 ChatGPT 对话模型生成。

```sh
./install --tunnel
/usr/bin/python3 connect-tunnel.py
```

4. 在 ChatGPT 的插件设置中选择 **Add custom MCP server → Tunnel**，选刚创建的隧道，名称填 `wechat-catchup`。这是单用户 stdio 服务，请在自己的工作区创建个人连接。[连接步骤](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels#connect-from-chatgpt)
5. 在同一工作区的新聊天中选中插件，发送「@wechat-catchup 查看已授权的群」。能返回群名后，再到 iPhone 的同一账号和工作区请求第一份摘要。Mac 需要在线并保持唤醒，同时运行 TraceMemo。

### 登录 Mac 后自动运行

安装程序会根据当前安装目录生成两份 LaunchAgent。只需要本机同步时装 `sync` 即可；需要手机访问时，也装 `tunnel`。下例为首次安装两项服务。

```sh
mkdir -p "$HOME/Library/LaunchAgents"
for service in sync tunnel; do
  file="local.wechat-catchup.$service.plist"
  cp "data/launchagents/$file" "$HOME/Library/LaunchAgents/$file"
  launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/$file"
done
```

同步服务默认约每五分钟扫描一次。可用 `launchctl print "gui/$(id -u)/local.wechat-catchup.sync"` 查看状态。要暂停某项，运行 `launchctl bootout "gui/$(id -u)/local.wechat-catchup.sync"`（隧道用 `tunnel`）。如要持续停用隧道，也执行 `tunnel-client runtimes stop wechat-catchup` 并把对应 plist 移出 LaunchAgents。移动安装目录后应先卸载旧任务，再运行 `./install` 生成并装载新路径。

## 日常怎么说

| 你的目的 | 可以直接发给 ChatGPT 的话 |
| --- | --- |
| 开始读某个群 | @wechat-catchup 给我一份「完整群名」的五分钟摘要。 |
| 换聊天后续读 | @wechat-catchup 从我上次看完的地方继续。 |
| 确认进度 | 这份我看完了。 |
| 看完并继续一份 | 这份看完了，再给我下一份。 |
| 核对进度 | @wechat-catchup 我在「完整群名」读到哪里了？ |
| 只收新消息 | @wechat-catchup 同步「完整群名」。 |
| 管理授权 | @wechat-catchup 搜索「关键词」，然后授权我指定的群。 |

**同步、生成摘要、确认看完各自独立。** 打开或重看同一份阅读卡，都由你确认后才推进个人进度。摘要以 650–1000 个中文字为目标，每次含标题上限 1200 字符。内容密集时，只讲完前面一段，后面的消息留给下一次。读取附件失败时，摘要会说明材料缺口。

另有正式纪要模式。明确请求 `init` 会总结本地已缓存的全部历史，`catchup` 处理尚未总结或有变更的记录。正式纪要全部批次成功提交后才更新其游标。微信客户端自己的已读／未读边界目前无法验证。

## 数据存在哪里

授权名单在 `config.json`。群消息、正式纪要和阅读进度在 `data/summaries.sqlite3`。Reader Token 和可选的隧道凭据存于仅当前用户可读的本地文件。备份时请按私人聊天数据处理这整个目录。

后台同步只向本机 Reader 取数。请求摘要时，所选原消息、可读取的图片和已有语音转写会通过你配置的连接发给 ChatGPT。工具按请求读取微信数据，通过自己的 SQLite 记录进度。

## 验证和版本

无需微信、TraceMemo 或隧道即可运行合成数据测试：

```sh
for test in tests/test_*.py; do
  /usr/bin/python3 -B "$test" || exit 1
done
```

[版本记录](CHANGELOG.md) · [MIT 许可证](LICENSE)。TraceMemo 和 tunnel-client 由各自项目单独提供。
