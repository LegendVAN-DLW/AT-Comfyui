# AT-Comfyui

ComfyUI 自定义节点：上传视频到指定的 HTTP 端点，返回访问地址。附带上传前体检与上传后台账两个配套节点。

## 节点

分类统一在 `AT` → `上传`。

| 类名 | 显示名 | 作用 |
|---|---|---|
| `ATVideoUploadToHost` | Upload to Host (AT) | 把视频发出去，返回地址 |
| `ATMediaProbe` | Media Probe (AT) | 上传前先查文件本身有没有问题 |
| `ATUploadLedger` | Upload Ledger (AT) | 把成功的地址追加到本地台账 |

三个节点可以单独用，也可以串起来：**体检 → 上传 → 留档**。

---

## Upload to Host (AT)

### 输入

| 参数 | 类型 | 说明 |
|---|---|---|
| `upload_url` | STRING | 上传接口地址（必填），已预填一个默认端点，可改成自己的 |
| `video` | VIDEO | 接入上游节点的视频输出，优先级最高 |
| `video_select` | COMBO | 从 `input` 或 `output` 目录中选择现有视频 |
| `video_path` | STRING | 或填写视频文件的完整路径 |
| `timeout` | INT | 上传超时秒数，默认 1800 |
| `stream_body` | BOOLEAN | 关闭时先声明内容长度（默认，更快）；开启则边读边发 |

### 输出

| 输出 | 类型 | 说明 |
|---|---|---|
| `视频URL` | STRING | 接口返回的访问地址 |
| `创建时间` | STRING | 上传完成时的 UTC 时间 |

视频来源三选一，优先级：`video` → `video_path` → `video_select`。

传输时以 512KB 分片从磁盘读取，内存占用与文件体积无关；超时时间按需调大即可。

### 出错时的提示

传输层把常见故障转成明确中文，而不是抛出原始堆栈：

| 情况 | 提示 |
|---|---|
| 地址留空 | `请填写上传地址` |
| 地址不是 http(s) | `不是有效的 http(s) 地址: ...` |
| 服务端拒绝 | `上传失败 HTTP 500 {"error": ...}` |
| 响应里没有地址 | `响应中没有地址: ...` |
| 超时 | `上传超时（N 秒内未完成）。大文件请把 timeout 调大，或改用 stream_body。` |
| 中途断开 | `上传过程中连接中断：... 请重试，或改用 stream_body 开关。` |
| 找不到文件 | `没有可发送的内容：接入视频，或填写文件路径` |

`stream_body` 两种模式都已验证：声明长度（默认，更快）与分块传输，同一文件两种模式载荷字节数完全一致。个别不接受分块传输的端点请保持默认关闭。

---

## Media Probe (AT)

上传之前先把文件查清楚，避免白跑一次。**只读本地文件，不发任何网络请求，不产生任何费用。**

| 参数 | 类型 | 说明 |
|---|---|---|
| `video` | VIDEO | 接入视频，读取其来源路径 |
| `video_select` | COMBO | 或从 `input` / `output` 目录里选一个 |
| `video_path` | STRING | 或直接填完整路径 |
| `expect_min_mb` | INT | 期望的最小体积（MB），0 表示不检查 |

| 输出 | 类型 | 说明 |
|---|---|---|
| `体检结论` | STRING | `就绪` / `需处理` / `未就绪` |
| `详细报告` | STRING | 文件、路径、体积、后缀、可读性，以及发现的问题 |
| `字节数` | INT | 文件大小 |

能发现的问题：文件为空、扩展名不是常见视频、体积小于期望（截断或占位文件）、无法读取。

---

## Upload Ledger (AT)

把上传结果追加进本地台账，方便事后翻查和对账。

| 参数 | 类型 | 说明 |
|---|---|---|
| `视频URL` | STRING | 接上传节点的 `视频URL` |
| `创建时间` | STRING | 接上传节点的 `创建时间`，留空则用当前时间 |
| `备注` | STRING | 随手记一句，可留空 |

| 输出 | 类型 | 说明 |
|---|---|---|
| `累计条数` | INT | 台账里现有的总条数 |
| `台账路径` | STRING | 台账文件位置 |

台账文件为 `at_upload_ledger.jsonl`，写在 ComfyUI 的 `output` 目录（缺失时退回临时目录）。一行一条 JSON，只追加，不改写历史。

---

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/LegendVAN-DLW/AT-Comfyui.git
```

重启 ComfyUI。节点出现在 `AT` → `上传` 分类下。

无第三方依赖，仅使用 Python 标准库。需要 ComfyUI 0.30.0+ 与 Python 3.10+。

## 兼容性说明

节点同时提供两套注册路径，两者互斥，不会重复出现：

- **新版 ComfyUI / RunningHub（前端 1.5x 起）**：走 V3 `io.Schema`，参数类型完整下发，
  不会出现 `UNKNOWN` 灰控件。
- **老版 ComfyUI（无 `comfy_api`）**：自动退回 V1 `INPUT_TYPES`，行为与从前一致。

参数顺序两套一致：`upload_url` → `video_select` → `video_path` → `timeout` → `stream_body`，
`video` 为可选插座。节点面板里只会出现一个 `Upload to Host (AT)`。

## 和 AF-Comfyui 的关系

本包与 `AF-Comfyui` 相互独立：模块名、目录名、类名、分类、显示名都不同，可以同时安装，
节点表里不会互相顶替。

## 完整性校验

`SEAL.json` 记录了各源文件的 SHA-256，加载时校验一次，启动日志会打印一行：

```
[AT] seal=ok nodes=3 ['ATMediaProbe', 'ATUploadLedger', 'ATVideoUploadToHost']
```

文件被改动时日志会写出具体是哪个文件、哈希如何变化。

这是变化检测，不是访问控制：代码运行在你自己无法完全掌控的机器上，任何人都能
修改文件，该机制保证的是改动会被发现，而非无法发生。

### 修改代码后

```bash
python reseal.py
```

在包目录内运行，重新生成 `SEAL.json`。目录名不影响校验结果。

## 环境

已在 ComfyUI 0.30.0、Python 3.12 与 3.13 上验证。

## 许可

MIT
