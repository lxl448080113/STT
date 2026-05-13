import Foundation
import SwiftUI

// MARK: - Transcription panel

struct TranscriptionPanel: View {
    @Environment(AppState.self) private var appState

    @State private var draft = TranscriptionDraft.from(.defaultConfig)
    @State private var baseline = TranscriptionDraft.from(.defaultConfig)
    @State private var saveState: SaveState = .clean
    @State private var promptDraft: String = ""

    private let defaultPromptTemplate = """
你是一个中文语音输入文本清理器。
你的任务是对语音识别结果做轻量清理：
- 删除明显多余的语气词
- 删除明显重复和卡顿
- 做轻微语法修正
- 保持原意
- 保持原本说话风格
- 不要扩写
- 不要总结
- 不要改成正式书面语
- 不要添加原文没有的信息
短文本没有明显问题时，尽量原样返回。
只输出清理后的文本。
"""

    var body: some View {
        ScrollView {
            Form {
                saveControlsSection
                asrSection
                textEnhancementSection
                notesSection
            }
            .formStyle(.grouped)
        }
        .onAppear {
            syncFromBackend(force: true)
        }
        .onChange(of: appState.config) { _, _ in
            syncFromBackend(force: false)
        }
        .onChange(of: appState.configUpdateResultSerial) { _, _ in
            handleConfigUpdateResult(appState.lastConfigUpdateResult)
        }
    }

    private var hasUnsavedChanges: Bool {
        draft != baseline
    }

    // MARK: - Save controls

    private var saveControlsSection: some View {
        Section {
            HStack(alignment: .center, spacing: Theme.Spacing.s) {
                StatusPill(text: saveState.label(hasUnsavedChanges: hasUnsavedChanges), tone: saveState.tone)
                Spacer()
                Button("恢复当前配置") {
                    restoreCurrentConfig()
                }
                .disabled(saveState == .saving)

                Button("取消") {
                    cancelChanges()
                }
                .disabled(!hasUnsavedChanges || saveState == .saving)

                Button("保存") {
                    saveChanges()
                }
                .buttonStyle(.borderedProminent)
                .disabled(!hasUnsavedChanges || saveState == .saving)
            }

            if case .failed(let message) = saveState {
                InlineNotice(kind: .error, text: message)
            } else if hasUnsavedChanges {
                InlineNotice(kind: .info, text: "当前改动仅保存在本地草稿中。点击“保存”后，后台才会统一加载新配置。")
            } else {
                InlineNotice(kind: .info, text: "当前页面已切换为草稿模式。Toggle、Stepper、Prompt 编辑都不会立即影响 backend。")
            }
        } header: {
            SettingsSectionHeader(
                symbol: "slider.horizontal.3",
                title: "配置保存",
                description: "先在本地修改草稿，再统一保存到后台，避免频繁 reload 导致状态抖动。"
            )
        }
    }

    // MARK: - ASR section

    private var asrSection: some View {
        Section {
            LabeledContent("识别引擎") {
                Text("Qwen3-ASR 中文")
                    .foregroundStyle(.secondary)
            }

            LabeledContent("模型路径") {
                DeferredTextField(
                    label: "~/.whisper/models/qwen3-asr-1.7b-4bit",
                    initialValue: draft.qwenModelPath
                ) { value in
                    draft.qwenModelPath = value
                    markUnsaved()
                }
                .textFieldStyle(.roundedBorder)
                .frame(maxWidth: 360)
            }

            LabeledContent("语言") {
                Text("zh")
                    .foregroundStyle(.secondary)
            }

            LabeledContent("空闲卸载") {
                Stepper(
                    "\(draft.qwenIdleUnloadMinutes) 分钟",
                    value: Binding(
                        get: { draft.qwenIdleUnloadMinutes },
                        set: { value in
                            draft.qwenIdleUnloadMinutes = value
                            markUnsaved()
                        }
                    ),
                    in: 0...240,
                    step: 5
                )
            }
            .help("0 表示识别模型会一直保留到应用退出。")
        } header: {
            SettingsSectionHeader(
                symbol: "waveform",
                title: "语音识别",
                description: "使用本地 Qwen MLX 模型目录。第一次使用会先加载模型，所以可能稍慢。"
            )
        }
    }

    // MARK: - Text enhancement section

    private var textEnhancementSection: some View {
        Section {
            Toggle("启用轻度清理", isOn: Binding(
                get: { draft.textEnhancementEnabled },
                set: { value in
                    draft.textEnhancementEnabled = value
                    markUnsaved()
                }
            ))

            if draft.textEnhancementEnabled {
                LabeledContent("模型路径") {
                    DeferredTextField(
                        label: "~/.whisper/models/gemma-4-e2b-4bit",
                        initialValue: draft.gemmaModelPath
                    ) { value in
                        draft.gemmaModelPath = value
                        markUnsaved()
                    }
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 360)
                }

                LabeledContent("模式") {
                    Text(draft.mode)
                        .foregroundStyle(.secondary)
                }

                Toggle("自动判断是否需要清理", isOn: Binding(
                    get: { draft.autoCleanup },
                    set: { value in
                        draft.autoCleanup = value
                        markUnsaved()
                    }
                ))

                Toggle("强制每次都清理", isOn: Binding(
                    get: { draft.forceCleanup },
                    set: { value in
                        draft.forceCleanup = value
                        markUnsaved()
                    }
                ))

                LabeledContent("录音时长阈值") {
                    Stepper(
                        String(format: "%.1f 秒", draft.minCleanupRecordingSeconds),
                        value: Binding(
                            get: { draft.minCleanupRecordingSeconds },
                            set: { value in
                                draft.minCleanupRecordingSeconds = value
                                markUnsaved()
                            }
                        ),
                        in: 0...600,
                        step: 0.5
                    )
                }
                .help("本次录音时长超过这个阈值时，才会自动调用 Gemma 做轻度清理。")

                LabeledContent("空闲卸载") {
                    Stepper(
                        "\(draft.gemmaIdleUnloadMinutes) 分钟",
                        value: Binding(
                            get: { draft.gemmaIdleUnloadMinutes },
                            set: { value in
                                draft.gemmaIdleUnloadMinutes = value
                                markUnsaved()
                            }
                        ),
                        in: 0...240,
                        step: 1
                    )
                }
                .help("Gemma 在最后一次清理后继续保留的分钟数。0 表示一直保留到应用退出。")

                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text("清理要求")
                            .font(.callout.weight(.medium))
                        Spacer()
                        Button("恢复默认模板") {
                            draft.prompt = defaultPromptTemplate
                            markUnsaved()
                        }
                        .buttonStyle(.borderless)
                        .font(.caption)
                    }
                    TextEditor(text: Binding(
                        get: { promptDraft },
                        set: { value in
                            promptDraft = value
                            draft.prompt = value
                            markUnsaved()
                        }
                    ))
                    .frame(minHeight: 160)
                    .overlay(
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(Color.secondary.opacity(0.2), lineWidth: 1)
                    )
                    Text("这里填写的内容会在保存后写入配置文件，并在下一次 Gemma 清理时生效。留空时，后端会使用最小默认清理策略。")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        } header: {
            SettingsSectionHeader(
                symbol: "text.badge.checkmark",
                title: "文字清理",
                description: "使用本地 Gemma 做轻度口语清理，去掉语气词和重复，不改写你的表达风格。"
            )
        }
    }

    private var notesSection: some View {
        Section {
            Text("第一次使用会稍慢，因为模型按需加载。加载完成后，连续语音输入会快很多。")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        } header: {
            SettingsSectionHeader(symbol: "bolt", title: "性能说明")
        }
    }

    // MARK: - Actions

    private func syncFromBackend(force: Bool) {
        let incoming = TranscriptionDraft.from(appState.config)
        if force {
            baseline = incoming
            draft = incoming
            promptDraft = incoming.prompt
            saveState = .clean
            return
        }
        if saveState == .saving {
            baseline = incoming
            draft = incoming
            promptDraft = incoming.prompt
            saveState = .saved
            return
        }
        if !hasUnsavedChanges {
            baseline = incoming
            draft = incoming
            promptDraft = incoming.prompt
            saveState = .clean
        }
    }

    private func markUnsaved() {
        if saveState != .saving {
            saveState = .dirty
        }
    }

    private func cancelChanges() {
        draft = baseline
        promptDraft = baseline.prompt
        saveState = .clean
    }

    private func restoreCurrentConfig() {
        let current = TranscriptionDraft.from(appState.config)
        baseline = current
        draft = current
        promptDraft = current.prompt
        saveState = .clean
    }

    private func saveChanges() {
        let changes = draft.changes(comparedTo: baseline)
        guard !changes.isEmpty else {
            saveState = .clean
            return
        }
        guard let ipc = appState.ipcClient else {
            saveState = .failed("未连接到后台，无法保存配置。")
            return
        }
        saveState = .saving
        ipc.sendConfigUpdateBatch(changes)
    }

    private func handleConfigUpdateResult(_ result: ConfigUpdateResult?) {
        guard saveState == .saving, let result else { return }
        if result.ok {
            baseline = draft
            saveState = .saved
        } else {
            saveState = .failed(result.message ?? "配置保存失败")
        }
    }
}

private struct TranscriptionDraft: Equatable {
    var qwenModelPath: String
    var qwenIdleUnloadMinutes: Int
    var textEnhancementEnabled: Bool
    var gemmaModelPath: String
    var mode: String
    var gemmaIdleUnloadMinutes: Int
    var autoCleanup: Bool
    var forceCleanup: Bool
    var minCleanupRecordingSeconds: Double
    var prompt: String

    static func from(_ config: AppConfig) -> TranscriptionDraft {
        TranscriptionDraft(
            qwenModelPath: config.qwen3AsrZh.modelPath,
            qwenIdleUnloadMinutes: config.qwen3AsrZh.idleUnloadMinutes,
            textEnhancementEnabled: config.textEnhancement.enabled,
            gemmaModelPath: config.textEnhancement.modelPath,
            mode: config.textEnhancement.mode,
            gemmaIdleUnloadMinutes: config.textEnhancement.idleUnloadMinutes,
            autoCleanup: config.textEnhancement.autoCleanup,
            forceCleanup: config.textEnhancement.forceCleanup,
            minCleanupRecordingSeconds: config.textEnhancement.minCleanupRecordingSeconds,
            prompt: config.textEnhancement.prompt
        )
    }

    func changes(comparedTo baseline: TranscriptionDraft) -> [ConfigBatchChange] {
        var changes: [ConfigBatchChange] = []
        if qwenModelPath != baseline.qwenModelPath {
            changes.append(.init(section: "qwen3_asr_zh", key: "model_path", value: AnyEncodable(qwenModelPath)))
        }
        if qwenIdleUnloadMinutes != baseline.qwenIdleUnloadMinutes {
            changes.append(.init(section: "qwen3_asr_zh", key: "idle_unload_minutes", value: AnyEncodable(qwenIdleUnloadMinutes)))
        }
        if textEnhancementEnabled != baseline.textEnhancementEnabled {
            changes.append(.init(section: "text_enhancement", key: "enabled", value: AnyEncodable(textEnhancementEnabled)))
        }
        if gemmaModelPath != baseline.gemmaModelPath {
            changes.append(.init(section: "text_enhancement", key: "model_path", value: AnyEncodable(gemmaModelPath)))
        }
        if gemmaIdleUnloadMinutes != baseline.gemmaIdleUnloadMinutes {
            changes.append(.init(section: "text_enhancement", key: "idle_unload_minutes", value: AnyEncodable(gemmaIdleUnloadMinutes)))
        }
        if autoCleanup != baseline.autoCleanup {
            changes.append(.init(section: "text_enhancement", key: "auto_cleanup", value: AnyEncodable(autoCleanup)))
        }
        if forceCleanup != baseline.forceCleanup {
            changes.append(.init(section: "text_enhancement", key: "force_cleanup", value: AnyEncodable(forceCleanup)))
        }
        if minCleanupRecordingSeconds != baseline.minCleanupRecordingSeconds {
            changes.append(.init(section: "text_enhancement", key: "min_cleanup_recording_seconds", value: AnyEncodable(minCleanupRecordingSeconds)))
        }
        if prompt != baseline.prompt {
            changes.append(.init(section: "text_enhancement", key: "prompt", value: AnyEncodable(prompt)))
        }
        return changes
    }
}

private enum SaveState: Equatable {
    case clean
    case dirty
    case saving
    case saved
    case failed(String)

    func label(hasUnsavedChanges: Bool) -> String {
        switch self {
        case .clean:
            return hasUnsavedChanges ? "未保存" : "已同步"
        case .dirty:
            return "未保存"
        case .saving:
            return "保存中"
        case .saved:
            return "已保存"
        case .failed:
            return "保存失败"
        }
    }

    var tone: Theme.Tone {
        switch self {
        case .clean:
            return .neutral
        case .dirty:
            return .warning
        case .saving:
            return .info
        case .saved:
            return .success
        case .failed:
            return .danger
        }
    }
}
