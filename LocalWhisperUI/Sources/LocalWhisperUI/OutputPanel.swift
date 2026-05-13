import SwiftUI

// MARK: - Output panel

struct OutputPanel: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        ScrollView {
            Form {
                overlaySection
                deliverySection
                feedbackSection
            }
            .formStyle(.grouped)
        }
    }

    // MARK: - Overlay

    private var overlaySection: some View {
        Section {
            Toggle("显示悬浮提示", isOn: Binding(
                get: { appState.config.ui.showOverlay },
                set: { v in
                    appState.config.ui.showOverlay = v
                    appState.ipcClient?.sendConfigUpdate(section: "ui", key: "show_overlay", value: v)
                }
            ))
            .help("在屏幕底部附近显示一个悬浮状态条，提示录音、识别和清理进度。")

            if appState.config.ui.showOverlay {
                LabeledContent("透明度") {
                    HStack {
                        Slider(value: Binding(
                            get: { appState.config.ui.overlayOpacity },
                            set: { v in
                                appState.config.ui.overlayOpacity = v
                                appState.ipcClient?.sendConfigUpdate(section: "ui", key: "overlay_opacity", value: v)
                            }
                        ), in: 0.3...1.0, step: 0.05)
                        Text(String(format: "%.0f%%", appState.config.ui.overlayOpacity * 100))
                            .monoStat(width: 44)
                    }
                }
            }
        } header: {
            SettingsSectionHeader(
                symbol: "rectangle.on.rectangle",
                title: "悬浮提示",
                description: "录音、识别和清理文本时在屏幕上显示的状态提示。"
            )
        }
    }

    // MARK: - Delivery (paste / clipboard)

    private var deliverySection: some View {
        Section {
            Toggle("自动粘贴到光标位置", isOn: Binding(
                get: { appState.config.ui.autoPaste },
                set: { v in
                    appState.config.ui.autoPaste = v
                    appState.ipcClient?.sendConfigUpdate(section: "ui", key: "auto_paste", value: v)
                }
            ))
            .help("把转写结果直接粘贴到当前光标所在的输入位置。")

            Toggle("同时保留到剪贴板", isOn: Binding(
                get: { appState.config.ui.copyToClipboard },
                set: { v in
                    appState.config.ui.copyToClipboard = v
                    appState.ipcClient?.sendConfigUpdate(section: "ui", key: "copy_to_clipboard", value: v)
                }
            ))
            .help("开启后，自动粘贴完成后，最新转写结果也会继续保留在剪贴板里。")
        } header: {
            SettingsSectionHeader(
                symbol: "doc.on.clipboard",
                title: "输出方式",
                description: appState.config.ui.autoPaste
                    ? "转写结果会自动粘贴到光标位置，也可以选择同时保留到剪贴板。"
                    : "转写结果只复制到剪贴板，由你手动粘贴。"
            )
        }
    }

    // MARK: - Feedback (sounds / notifications)

    private var feedbackSection: some View {
        Section {
            Toggle("播放提示音", isOn: Binding(
                get: { appState.config.ui.soundsEnabled },
                set: { v in
                    appState.config.ui.soundsEnabled = v
                    appState.ipcClient?.sendConfigUpdate(section: "ui", key: "sounds_enabled", value: v)
                }
            ))
            .help("录音开始、结束和出错时播放轻提示音。")

            Toggle("显示系统通知", isOn: Binding(
                get: { appState.config.ui.notificationsEnabled },
                set: { v in
                    appState.config.ui.notificationsEnabled = v
                    appState.ipcClient?.sendConfigUpdate(section: "ui", key: "notifications_enabled", value: v)
                }
            ))
            .help("在完成或报错时显示 macOS 系统通知。")
        } header: {
            SettingsSectionHeader(
                symbol: "bell.badge",
                title: "反馈提示",
                description: "提示音和 macOS 通知。"
            )
        }
    }

}
