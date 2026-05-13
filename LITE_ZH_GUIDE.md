# Local Whisper Lite 改造说明

这版改造把项目收缩为一条最小闭环：

`热键录音 -> 本地 Qwen ASR -> 本地 Gemma 轻清理 -> 自动插入当前输入框`

## 当前保留

- 菜单栏常驻与最小设置页
- 全局热键录音
- 音频预处理
- 本地 ASR engine 抽象
- 新增 `qwen3_asr_zh` 本地模型路径入口
- 本地 Gemma 文本增强入口
- 自动粘贴与保留剪贴板
- 最后一次文本与重试

## 已删除或禁用

- TTS 已从轻量版中删除，不再初始化，也不再出现在菜单栏设置中
- `wh whisper` CLI 命令已删除
- Swift 菜单栏精简，只保留状态、重试、复制、设置、重启、日志、退出
- 设置页精简为 `Recording / Transcription / Output / About`
- onboarding 首次引导已跳过
- `setup.sh` 不再自动下载 ASR / Gemma 模型

## 模型配置

配置文件默认位于 `~/.whisper/config.toml`，关键字段如下：

```toml
[transcription]
engine = "qwen3_asr_zh"

[qwen3_asr_zh]
model_path = "~/.whisper/models/qwen3-asr-mlx-1.7b-8bit"
language = "zh"
timeout = 0
keep_alive = true
idle_unload_minutes = 30

[text_enhancement]
enabled = true
model_path = "~/.whisper/models/gemma-4-e2b-4bit"
mode = "light_cleanup"
keep_alive = true
idle_unload_minutes = 30
```

说明：

- `qwen3_asr_zh.model_path` 需要指向你自己准备好的本地 MLX 模型目录
- `text_enhancement.model_path` 需要指向你自己准备好的本地 Gemma MLX 模型目录
- 如果路径不存在，服务会给出明确错误，不会自动下载

## 运行方式

1. 安装依赖：运行项目里的 `setup.sh`
2. 自己把 Qwen 与 Gemma 模型放到本地目录
3. 修改 `~/.whisper/config.toml` 中的模型路径
4. 启动服务：`wh start`
5. 使用右侧 `Option` 双击开始录音，再次按下结束

## 性能策略

- 应用启动时不预加载 ASR 模型
- 第一次转写时懒加载 Qwen 模型，所以第一次会稍慢
- 文本增强第一次调用时懒加载 Gemma 模型，所以第一次清理也会稍慢
- 模型加载后默认保活，避免连续输入时反复加载
- 空闲超过 `idle_unload_minutes` 后可自动释放

如果你更看重速度，可以把两个模块的 `idle_unload_minutes` 保持较大，甚至设为 `0` 关闭自动释放。

## 文本增强开关

Swift 设置页 `Transcription` 面板中保留了文本增强开关：

- 开启：识别后走本地 Gemma 做轻度去口语化
- 关闭：直接输出 ASR 结果

## 模型路径不存在时

- Qwen 路径不存在：转写阶段报错，提示检查 `qwen3_asr_zh.model_path`
- Gemma 路径不存在：文本增强不可用，返回原始 ASR 文本并提示检查 `text_enhancement.model_path`

## 测试建议

- 基础链路：录音 2 到 5 秒中文短句，确认能自动插入输入框
- 清理链路：开启文本增强，说一段带“呃、嗯、然后然后”的口语句
- 回退链路：关闭文本增强，确认直接输出识别结果
- 路径错误：故意填错模型路径，确认错误提示明确且服务不崩
- 连续输入：连续录入 3 到 5 次，确认第二次开始明显更快

## 未来还能继续优化

- 已移除 Python 侧 TTS 代码和依赖
- 清理历史、统计、复杂诊断、替换词和多 backend 旧代码
- `pyproject.toml` 已进一步瘦身，移除了 TTS 依赖
- 如果需要更稳的插入方式，可以把当前 `pbcopy + Cmd+V` 方案升级为更直接的输入框写入方案
