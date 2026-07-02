# Interview Buddy

> 把面试官说的话实时转成文字,结合你预先准备的简历和岗位描述,
> 让大模型现场生成参考回答,显示在一个永远置顶的浮窗里。

AI interview copilot: real-time voice-to-text via faster-whisper, LLM
answer generation grounded in your resume / JD, Windows desktop overlay.
OpenAI-compatible endpoints (Claude, GPT, DeepSeek, Qwen, MiniMax…).

**Topics:** `interview` `ai` `copilot` `whisper` `faster-whisper` `llm`
`openai-compatible` `real-time` `voice-to-text` `desktop` `windows`
`speech-to-text` `resume` `面试` `求职` `面试助手`

---

## 功能

- 🎙️ **听** — WASAPI loopback 抓系统输出音频,对面说话经你的扬声器即被识别,无需戴耳机
- 📝 **记** — 本地 `faster-whisper` 离线转写,中文 / 英文都能识别,默认 0.6 秒静音判定一句结束
- 💡 **答** — 接任意 OpenAI 兼容端点的 LLM,**流式输出**到浮窗下半部分,首 token 通常 < 1 秒
- 📚 **背** — 启动时加载你的简历 (`resume.md` / `resume.pdf`) 与 JD,作为 system prompt 上下文
- ⚡ **零干扰** — 无边框半透明,可拖动、可缩放、可隐藏、可冻结当前答案面板

## 安装

**前置:** Windows 10/11,Python 3.10 – 3.14(从 [python.org](https://www.python.org/) 下载,**不要**用 Microsoft Store 的版本)。

```powershell
git clone https://github.com/3155498108/interview-buddy.git
cd interview-buddy
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

首次启动 `faster-whisper` 会自动下载 `small` 模型到 `%USERPROFILE%\.cache\huggingface\hub\`(~460 MB),需等几分钟。

## 配置

```powershell
copy config.example.json config.json
copy resume.example.md resume.md
# (可选)把招聘 JD 另存为 job_description.pdf 放到项目根
```

编辑 `config.json`:

```json
{
  "llm": {
    "base_url": "https://api.minimaxi.com/v1",
    "model": "MiniMax-M3",
    "api_key": "sk-你的密钥"
  },
  "context_files": ["resume.md", "job_description.pdf"]
}
```

或用环境变量(推荐):

```powershell
$env:LLM_API_KEY = "sk-你的密钥"
python main.py
```

> ⚠️ `config.example.json` 是模板(密钥占位符),可入库;**真实密钥放 `config.json`**(已加进 `.gitignore`)或环境变量,不要提交。

## 启动

```powershell
python main.py
```

或双击 `启动.vbs` — 不弹黑色控制台窗口。

### 默认全局快捷键

| 键 | 动作 |
|---|---|
| `Ctrl+Alt+H` | 显示/隐藏浮窗 |
| `Ctrl+Alt+←` / `→` | 浏览历史问答 |
| 按住 `F8` | 冻结当前答案面板,新问题继续进历史;松手跳到最新 |

在 `config.json → hotkeys` 改。

## 配置文件说明

| 字段 | 默认 | 说明 |
|---|---|---|
| `llm.base_url` | `https://api.minimaxi.com/v1` | OpenAI 兼容端点,可换任意服务 |
| `llm.model` | `MiniMax-M3` | 模型名 |
| `llm.system_prompt` | 中文模板 | 可覆盖成你想要的语气 / 格式 |
| `asr.model_size` | `small` | 也可 `tiny` / `base` / `medium`,越大越准越慢 |
| `audio.silence_threshold` | `0.012` | 调小更敏感(易触发),调大不易误触 |
| `audio.silence_duration_sec` | `0.6` | 静默多久算一句结束 |
| `audio.max_segment_sec` | `15.0` | 长段最多多少秒强制刷新一次 |
| `context_files` | `["resume.md","job_description.pdf"]` | 列表,缺失文件自动跳过 |
| `detector.merge_window_sec` | `4.0` | 同句的多次转写窗口合并时长 |

## 文件结构

```
interview-buddy/
├── main.py              # 入口(单实例锁、装配、快捷键)
├── config.py            # 读取 config.json + 环境变量
├── audio_capture.py     # WASAPI loopback 音频采集
├── transcriber.py       # faster-whisper + 静音检测
├── llm.py               # OpenAI 兼容流式客户端
├── pipeline.py          # 总编排:turn 合并 + 代际取消
├── overlay.py           # PyQt6 浮窗(拖动 / 缩放 / 历史 / 冻结)
├── context_loader.py    # .md / .txt / .pdf 拼成上下文
├── hotkeys.py           # 全局快捷键注册
├── config.example.json  # 配置模板
├── resume.example.md    # 简历模板
├── requirements.txt
├── README.md
├── LICENSE              # MIT
├── SECURITY.md
├── 启动.vbs             # 无控制台启动器(双击用)
└── 启动.bat
```

## 故障排查

| 现象 | 处理 |
|---|---|
| `找不到 WASAPI loopback 设备` | 把任意扬声器设为**默认输出设备** |
| 答案一直是空,启动报 `音频启动失败` | 检查默认扬声器是否有真实播放设备(耳机会被认) |
| 转写漂到繁体 | `asr.language` 保持 `"zh"`(默认) |
| 全局快捷键无效 | 部分反作弊软件会拦截 `keyboard`,改用浮窗按钮 `◀ ▶` |
| `pdfplumber` 解析的中文错位 | 必须**文本型** PDF,扫描件需先 OCR |
| 首问要等几秒才出 | `Pipeline` 启动后已预热 HTTPS,正常 < 2 秒 |

## 已知限制

- **仅 Windows**(WASAPI)
- **不抓麦克风** — 对方说话需经过你的扬声器(会议软件把对端音频走默认输出即可)
- **PDF 仅支持文本型**,扫描件需要 OCR
- **跨会话历史无持久化**
- **录音需自行取得对方同意**(见 `SECURITY.md`)

## 工作原理

```
[系统音频] → [AudioCapture:WASAPI loopback]
       ↓ 16 kHz mono float32
[Transcriber:faster-whisper + 静音检测]
       ↓ partial (1.2s/次) / final (静音 0.6s)
[Pipeline:turn 合并 + 代际取消]
       ├─ partial → Overlay.sig_live
       └─ final   → Overlay.sig_question
                       ↓ 启 LLM worker
[LLMClient:OpenAI 流式 + 限流重试]
       ↓ 逐 token
[Overlay.sig_chunk → 流式追加到答案面板]
```

`_gen` 自增保证:新问题到来时,前一个 LLM worker 静默退出,用户永远只看最新答案。

## License

[MIT](LICENSE) © 2026 Interview Buddy Contributors

## Acknowledgements

本项目在架构上参考了 [`interview-copilot`](https://github.com/jichaowang02-lang/interview-copilot) 的成熟设计,WASAPI loopback + faster-whisper + OpenAI 兼容流式 LLM 的整合方案在该项目中被验证可行,我们在此基础上增加了 PDF 上下文加载、冻结优化、几何持久化等特性。
