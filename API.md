# 外部调用 API

browser-analyzer 提供 HTTP 接口，供**其他项目**调用：向多个 AI 平台提问并同步返回结果。

## 启动服务

```bash
python server.py
# 默认监听 http://localhost:8080
```

## 鉴权（可选）

如需限制调用来源，启动前设置环境变量：

```bash
set BROWSER_ANALYZER_API_KEY=你的密钥        # Windows CMD
$env:BROWSER_ANALYZER_API_KEY="你的密钥"     # PowerShell
```

设置后，所有外部调用需带请求头 `X-API-Key: 你的密钥`；未设置时接口开放（不校验）。

## 接口

### 1. 列出可用平台

`GET /api/external/platforms`

```json
{ "success": true, "platforms": [ {"name":"deepseek","display_name":"DeepSeek"}, ... ] }
```

### 2. 提问（同步返回结果）

`POST /api/external/ask`

请求体（JSON）：

| 字段 | 必填 | 说明 |
|---|---|---|
| `question` | 是 | 问题文本 |
| `platforms` | 否 | 平台列表，默认全部可用平台 |
| `prompt_id` | 否 | 提示词模板 id |
| `mode` | 否 | `concat`（默认，拼接文件文本）/ `upload`（把文件上传给 AI） |
| `file_path` | 否 | 本地文件绝对路径 |
| `timeout` | 否 | 单平台回复超时秒，默认 300 |
| `max_workers` | 否 | 并发平台数，默认 `min(平台数, 4)` |

响应：

```json
{
  "success": true,
  "question": "你好",
  "results": [
    {"platform": "deepseek", "success": true,  "answer": "AI 回复内容...", "error": ""},
    {"platform": "kimi",     "success": false, "answer": "",              "error": "无回复"}
  ],
  "elapsed_ms": 12345
}
```

## 调用示例

### Python

```python
import requests

r = requests.post(
    "http://localhost:8080/api/external/ask",
    json={
        "question": "分析一下这段代码的问题",
        "platforms": ["deepseek", "kimi"],
        # "file_path": r"C:\path\to\file.txt",   # 可选
        # "mode": "upload",                       # 可选
    },
    timeout=600,
)
data = r.json()
for item in data["results"]:
    print(item["platform"], item["success"], item["answer"][:100])
```

### curl

```bash
curl -X POST http://localhost:8080/api/external/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: 你的密钥" \
  -d '{"question":"你好","platforms":["deepseek","kimi"]}'
```

### JavaScript

```javascript
const r = await fetch("http://localhost:8080/api/external/ask", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ question: "你好", platforms: ["deepseek", "kimi"] }),
});
const data = await r.json();
console.log(data.results);
```

## 说明

- 接口为**同步阻塞**：调用后会等待所有平台回复（或超时）才返回，请把客户端超时设长（如 600s）。
- 提问期间会在本机启动各平台的浏览器，请确保浏览器登录态有效；登录失效时可用面板「平台」页的「重新登录」清除数据重登。
- 并发数默认最多 4 个平台同时进行，可通过 `max_workers` 调整。
- 单平台超时由 `config.py` 的 `response_timeout`（默认 300s）控制，也可在请求里用 `timeout` 覆盖。
- 若其他项目与服务不在同一台机器，把 `localhost` 换成本机局域网 IP（需放行 8080 端口）。
