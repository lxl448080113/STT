import SwiftUI

// MARK: - Recording panel

struct RecordingPanel: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        ScrollView {
            Form {
                triggerSection
                audioSection
                durationSection
            }
            .formStyle(.grouped)
        }
    }

    // MARK: - Trigger

    private var triggerSection: some View {
        Section {
            Picker("Trigger key", selection: Binding(
                get: { appState.config.hotkey.key },
                set: { newValue in
                    appState.config.hotkey.key = newValue
                    appState.ipcClient?.sendConfigUpdate(section: "hotkey", key: "key", value: newValue)
                }
            )) {
                ForEach(HotkeyOption.grouped, id: \.section) { group in
                    Section(group.section) {
                        ForEach(group.options, id: \.tag) { option in
                            Text(option.label).tag(option.tag)
                        }
                    }
                }
            }

            LabeledContent("双击时间窗口") {
                HStack {
                    Slider(value: Binding(
                        get: { appState.config.hotkey.doubleTapThreshold },
                        set: { newValue in
                            appState.config.hotkey.doubleTapThreshold = newValue
                            appState.ipcClient?.sendConfigUpdate(section: "hotkey", key: "double_tap_threshold", value: newValue)
                        }
                    ), in: 0.1...1.0, step: 0.05)
                    Text(String(format: "%.2fs", appState.config.hotkey.doubleTapThreshold))
                        .monoStat(width: 48)
                }
            }
            .help("两次按键之间允许的最长间隔。超过这个时间就会被当成长按录音。")

            RestartNote()
        } header: {
            SettingsSectionHeader(symbol: "hand.tap.fill", title: "触发方式", description: "按一下开始录音，再按一次结束；如果使用长按模式，松开时结束。")
        }
    }

    // MARK: - Audio

    private var audioSection: some View {
        Section {
            Toggle("启用语音活动检测", isOn: Binding(
                get: { appState.config.audio.vadEnabled },
                set: { newValue in
                    appState.config.audio.vadEnabled = newValue
                    appState.ipcClient?.sendConfigUpdate(section: "audio", key: "vad_enabled", value: newValue)
                }
            ))
            .help("使用自适应 RMS 阈值检测语音，并裁掉前后静音。")

            Toggle("启用降噪", isOn: Binding(
                get: { appState.config.audio.noiseReduction },
                set: { newValue in
                    appState.config.audio.noiseReduction = newValue
                    appState.ipcClient?.sendConfigUpdate(section: "audio", key: "noise_reduction", value: newValue)
                }
            ))
            .help("用频谱门限法压低持续性的背景噪声。")

            Toggle("音量归一化", isOn: Binding(
                get: { appState.config.audio.normalizeAudio },
                set: { newValue in
                    appState.config.audio.normalizeAudio = newValue
                    appState.ipcClient?.sendConfigUpdate(section: "audio", key: "normalize_audio", value: newValue)
                }
            ))
            .help("把每段录音拉到相近响度，避免小声说话时识别效果变差。")
        } header: {
            SettingsSectionHeader(symbol: "waveform.path", title: "音频预处理", description: "在模型识别之前先做的音频处理。")
        }
    }

    // MARK: - Duration

    private var durationSection: some View {
        Section {
            LabeledContent("最短时长") {
                HStack {
                    Slider(value: Binding(
                        get: { appState.config.audio.minDuration },
                        set: { v in
                            appState.config.audio.minDuration = v
                            appState.ipcClient?.sendConfigUpdate(section: "audio", key: "min_duration", value: v)
                        }
                    ), in: 0...5, step: 0.5)
                    Text(String(format: "%.1fs", appState.config.audio.minDuration))
                        .monoStat(width: 44)
                }
            }
            .help("短于这个时长的录音会被当成误触丢弃。")

            LabeledContent("最小 RMS 音量") {
                HStack {
                    Slider(value: Binding(
                        get: { appState.config.audio.minRms },
                        set: { v in
                            appState.config.audio.minRms = v
                            appState.ipcClient?.sendConfigUpdate(section: "audio", key: "min_rms", value: v)
                        }
                    ), in: 0...0.05, step: 0.001)
                    Text(String(format: "%.3f", appState.config.audio.minRms))
                        .monoStat(width: 48)
                }
            }
            .help("低于这个音量阈值的录音会被丢弃。环境噪声容易误触时可以适当调高。")

            Stepper(
                "最长时长：\(appState.config.audio.maxDuration == 0 ? "不限" : "\(appState.config.audio.maxDuration) 秒")",
                value: Binding(
                    get: { appState.config.audio.maxDuration },
                    set: { v in
                        appState.config.audio.maxDuration = v
                        appState.ipcClient?.sendConfigUpdate(section: "audio", key: "max_duration", value: v)
                    }
                ),
                in: 0...600, step: 30
            )
            .help("录音超过这个时长会自动停止。0 表示不限。")
        } header: {
            SettingsSectionHeader(symbol: "ruler", title: "时长限制", description: "避免误触和忘记结束录音导致的超长会话。")
        }
    }
}

// MARK: - Hotkey options

private struct HotkeyOption {
    let label: String
    let tag: String

    struct Group {
        let section: String
        let options: [HotkeyOption]
    }

    static let grouped: [Group] = [
        Group(section: "修饰键", options: [
            HotkeyOption(label: "右 Option (⌥)",  tag: "alt_r"),
            HotkeyOption(label: "左 Option (⌥)",   tag: "alt_l"),
            HotkeyOption(label: "右 Control (⌃)", tag: "ctrl_r"),
            HotkeyOption(label: "左 Control (⌃)",  tag: "ctrl_l"),
            HotkeyOption(label: "右 Command (⌘)", tag: "cmd_r"),
            HotkeyOption(label: "左 Command (⌘)",  tag: "cmd_l"),
            HotkeyOption(label: "右 Shift (⇧)",   tag: "shift_r"),
            HotkeyOption(label: "左 Shift (⇧)",    tag: "shift_l"),
            HotkeyOption(label: "Caps Lock",         tag: "caps_lock"),
        ]),
        Group(section: "功能键", options: (1...12).map { n in
            HotkeyOption(label: "F\(n)", tag: "f\(n)")
        }),
    ]
}
