import SwiftUI
import AppKit

// MARK: - Settings root with sidebar

struct SettingsView: View {
    @Environment(AppState.self) private var appState
    @State private var selection: SettingsSection = .recording
    @SceneStorage("settings.selection") private var storedSelection: String = SettingsSection.recording.rawValue

    var body: some View {
        NavigationSplitView {
            sidebar
        } detail: {
            detail
                .frame(minWidth: 520, idealWidth: 600)
                .navigationTitle(selection.title)
                .navigationSubtitle(selection.subtitle)
        }
        .frame(minWidth: 780, minHeight: 540)
        .onAppear {
            if let restored = SettingsSection(rawValue: storedSelection) {
                selection = restored
            }
            Self.activateRegular()
            // Clear focus so DeferredTextFields don't swallow the Right Option
            // hotkey while the Settings window is key. Without this, double-tap
            // registers start + stop because the focused field consumes one edge.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                NSApp.keyWindow?.makeFirstResponder(nil)
            }
        }
        .onChange(of: selection) { _, newValue in
            storedSelection = newValue.rawValue
            // Drop focus when navigating between panels so a focused field
            // in one panel can't continue intercepting hotkeys.
            NSApp.keyWindow?.makeFirstResponder(nil)
        }
        .onDisappear(perform: Self.restoreAccessoryPolicy)
    }

    // MARK: - Sidebar

    private var sidebar: some View {
        List(SettingsSection.allCases, selection: $selection) { section in
            NavigationLink(value: section) {
                Label {
                    Text(section.title)
                } icon: {
                    Image(systemName: section.symbol)
                        .foregroundStyle(section.tint)
                }
            }
            .tag(section)
        }
        .listStyle(.sidebar)
        .navigationSplitViewColumnWidth(min: 190, ideal: 210, max: 260)
    }

    // MARK: - Detail panels

    @ViewBuilder
    private var detail: some View {
        switch selection {
        case .recording:    RecordingPanel().environment(appState)
        case .transcription: TranscriptionPanel().environment(appState)
        case .output:       OutputPanel().environment(appState)
        case .about:        AboutView().environment(appState)
        }
    }

    @MainActor
    private static func activateRegular() {
        // Promote to a regular app while a Settings window is on screen so
        // it appears in Cmd+Tab and macOS treats it like an app, not a
        // floating utility window. Reverted in restoreAccessoryPolicy().
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }

    @MainActor
    private static func restoreAccessoryPolicy() {
        // Defer the policy switch — SwiftUI tears the window down before this
        // fires, so checking immediately misses the case where another panel
        // is being opened in the same tick.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
            let stillOpen = NSApp.windows.contains { win in
                win.isVisible && win.identifier?.rawValue.contains("Settings") == true
            }
            if !stillOpen {
                NSApp.setActivationPolicy(.accessory)
            }
        }
    }
}

// MARK: - Sidebar sections

enum SettingsSection: String, CaseIterable, Identifiable, Hashable {
    case recording
    case transcription
    case output
    case about

    var id: String { rawValue }

    var title: String {
        switch self {
        case .recording:    return "录音"
        case .transcription: return "模型与清理"
        case .output:       return "输出"
        case .about:        return "关于"
        }
    }

    var subtitle: String {
        switch self {
        case .recording:    return "热键、麦克风、音频预处理"
        case .transcription: return "本地 Qwen 识别与 Gemma 清理"
        case .output:       return "悬浮提示与插入行为"
        case .about:        return "产品说明、构建基础与维护信息"
        }
    }

    var symbol: String {
        switch self {
        case .recording:    return "mic.fill"
        case .transcription: return "waveform"
        case .output:       return "rectangle.on.rectangle"
        case .about:        return "info.circle.fill"
        }
    }

    var accent: Theme.SectionAccent {
        switch self {
        case .recording:    return .recording
        case .transcription: return .transcription
        case .output:       return .output
        case .about:        return .about
        }
    }

    @MainActor
    var tint: Color { accent.color }
}
