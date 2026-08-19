# browser-analyzer

> AI 浏览器自动提问工具 —— 用真实浏览器向多个 AI 平台免费提问，聚合结果，节省 API 调用成本。

通过 Selenium 驱动本机 Chrome，自动向 **DeepSeek / 通义千问 / Kimi / 文心一言 / 豆包 / 智谱清言** 六大 AI 平台提问并抓取回复。无需付费 API Key，直接复用你浏览器里的登录态。

---

## 核心特性

- **六大 AI 平台提问**：DeepSeek、通义千问、Kimi、文心一言、豆包、智谱清言，自动输入问题、提交、等待回复、抓取结果。
- **支持上传文件 / 图片**：`upload` 模式下可直接把本地文件上传给 AI 平台（PDF / Word / Excel / PPT / TXT / 图片等），实现带附件提问。
- **提示词管理**：增删改查、按平台关联、关键词/分类/平台筛选。
- **问答记录**：记录每次提问到完整回复，支持平台/状态筛选，支持单条删除与批量删除。
- **批量提问**：同一问题向多个平台并行发起，自动汇总。
- **浏览器复用登录态**：登录状态保存在各平台独立的浏览器 profile 中，无需重复登录。

## 工作原理

```
前端 UI (api_test.html) ──HTTP──> Flask Server (server.py) ──> Analyst (core.py)
                                                                   │
                                                         create_handler(platform)
                                                                   │
                                                     BaseHandler.execute()
                                                     ├─ 登录检测 / 等待登录
                                                     ├─ 输入问题
                                                     ├─ [可选] 上传文件/图片
                                                     ├─ 提交
                                                     └─ 等待回复(按钮状态优先)
```

- 每个平台一个独立 Handler，按平台真实页面 HTML 定位输入框 / 上传按钮 / 发送按钮 / 回复元素。
- 文件上传提供多级兜底：`send_keys` → CDP 设置文件 → 穿透 Shadow DOM → pyautogui 系统级上传。
- 回复结束以「提交按钮状态」为准，超时兜底 5 分钟。

## 目录结构

```
browser-analyzer/
├── server.py                     # Flask API 服务入口（端口 8080）
├── start_server.bat              # Windows 一键启动脚本
├── pyproject.toml                # 项目依赖与元数据
├── .gitignore                    # 忽略浏览器缓存/依赖/构建产物
├── browser_analyzer/
│   ├── core.py                   # Analyst 核心引擎（浏览器启动、反检测、调度）
│   ├── config.py                 # 全局配置（超时、Chrome、profile 等）
│   ├── platforms.py              # 六大平台选择器/URL 配置
│   ├── decision_maker.py         # 结果聚合、建议提取
│   ├── handlers/                 # 各平台处理器 + 通用基类
│   │   ├── base.py               # BaseHandler（模板方法）+ 上传/回复通用能力
│   │   ├── zhipu_handler.py      # 智谱清言
│   │   ├── kimi_handler.py       # Kimi
│   │   ├── tongyi_handler.py     # 通义千问
│   │   ├── yiyan_handler.py      # 文心一言
│   │   ├── doubao_handler.py     # 豆包
│   │   ├── deepseek_handler.py   # DeepSeek
│   │   └── textarea.py / contenteditable.py  # 通用输入框处理器
│   └── ui/
│       └── api_test.html         # Web 测试面板（提问/提示词/记录）
├── browser_profile/              # 各平台浏览器 profile（登录态，不入库）
├── tests/                        # 测试
└── data/                         # 运行时数据
```

## 环境要求

- **Python** ≥ 3.10
- **Chrome** 浏览器
- **ChromeDriver**（项目根目录已内置 `chromedriver.exe`，需与本机 Chrome 大版本匹配；如不匹配请自行下载替换，或设置环境变量 `CHROMEDRIVER_PATH`）

## 安装部署

```bash
# 1. 安装依赖
pip install -r requirements.txt
# 或
pip install selenium pandas numpy loguru flask flask-cors

# 2. 可选：文件内容解析 / 系统级上传
pip install pdfplumber python-docx openpyxl pyautogui

# 3. 启动服务
python server.py
# 或双击 start_server.bat
```

> 说明：`pyproject.toml` 中未列全运行依赖（flask/flask-cors 等），建议以上面的 `pip install` 为准。

## 快速开始

1. 启动服务：`python server.py`
2. 浏览器打开 `http://localhost:8080`（测试面板：`http://localhost:8080/api_test.html`）
3. 首次使用需在打开的浏览器中**手动登录各平台**（登录态会保存到 `browser_profile/<平台>/`，之后免登录）
4. 在面板选择平台 → 输入问题 → 提交提问

### 提问

- **拼接模式（concat）**：把文件内容解析为文本拼进问题（适合小文件）。
- **上传模式（upload）**：把文件直接上传给 AI 平台（适合 PDF/Word/Excel/图片等）。

### 上传文件 / 图片

各平台均支持带附件提问。程序会自动完成「点上传按钮 → 选上传本地文件 → 填文件路径 → 等上传完成 → 发送」的完整流程。针对不同平台实现了多级兜底（send_keys / CDP / Shadow DOM / pyautogui 系统级上传）。

> 若弹出系统文件选择对话框后无法自动填入路径，请确认已安装 `pyautogui`。

### 提示词管理

面板「提示词」页：新建/编辑/删除提示词，可关联平台与分类，支持关键词、分类、平台筛选。

### 问答记录

面板「记录」页：查看提问与各平台回复，支持按平台/状态筛选，勾选多选批量删除或单条删除。

## 配置项（config.py）

| 配置 | 默认 | 说明 |
|---|---|---|
| `response_timeout` | 300s | 回复等待超时（提交按钮状态优先，超时兜底） |
| `login_timeout` | 180s | 登录等待超时 |
| `captcha_timeout` | 60s | 验证码等待超时 |
| `headless` | False | 无头模式（默认有头，便于观察/登录） |

## 常见问题

- **登录失效**：程序检测到未登录会自动等待 180 秒，请在弹出的浏览器窗口手动登录。
- **验证码**：豆包等平台可能弹出图片验证码，需手动完成（程序会等待）。
- **文件上传没反应**：确认已装 `pyautogui`，并留意日志中「策略 1~5」的输出以定位是上传入口没点中、还是 file input 未找到。
- **回答慢导致超时**：超时已放宽到 5 分钟；如仍不够，调大 `config.py` 的 `response_timeout`。
- **浏览器窗口不是最大化**：程序会在启动后调用 `maximize_window()` 强制最大化。

## 后续规划

- 轻量化 Agent 能力（工作流 / harness 等工程化拆解步骤）
- 更多 AI 平台接入
- 更强的上传兼容性（针对各平台上传组件差异）

## 免责声明

本项目仅用于学习与自动化工具开发。请遵守各 AI 平台的服务条款，合理控制调用频率，勿用于任何违反平台规则或法律法规的场景。
