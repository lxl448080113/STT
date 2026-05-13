import SwiftUI
import AppKit

// MARK: - Menu bar dropdown

struct MenuBarView: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        if appState.connectionState != .connected {
            Text(connectionLabel)
                .font(Theme.Typography.bodyEmphasized)
                .foregroundStyle(connectionTone)
        } else {
            Text(appState.menuStatusLabel)
                .font(Theme.Typography.bodyEmphasized)
                .foregroundStyle(statusColor)
        }

        Text(activeConfigSubtitle)
            .font(Theme.Typography.caption)
            .foregroundStyle(.secondary)

        Divider()

        Button("重试上一次转写") {
            appState.ipcClient?.sendAction("retry")
        }
        .disabled(!appState.hasHistory)
        .keyboardShortcut("r", modifiers: .command)

        Button("复制上一次转写") {
            appState.ipcClient?.sendAction("copy")
        }
        .disabled(!appState.hasHistory)
        .keyboardShortcut("c", modifiers: [.command, .shift])

        Divider()

        SettingsLink {
            Text("设置…")
        }
        .simultaneousGesture(TapGesture().onEnded {
            NSApp.activate(ignoringOtherApps: true)
        })
        .keyboardShortcut(",", modifiers: .command)

        Button("重启后台服务") {
            appState.ipcClient?.sendAction("restart")
        }
        .keyboardShortcut("r", modifiers: [.command, .shift])

        Button("打开服务日志") {
            let path = (NSHomeDirectory() as NSString).appendingPathComponent(".whisper/service.log")
            NSWorkspace.shared.open(URL(fileURLWithPath: path))
        }

        Divider()

        Button("退出 Local Whisper") {
            appState.ipcClient?.sendAction("quit")
            NSApplication.shared.terminate(nil)
        }
        .keyboardShortcut("q", modifiers: .command)
    }

    private var statusColor: Color {
        switch appState.phase {
        case .idle: return .secondary
        case .recording: return .red
        case .processing: return .secondary
        case .done: return .green
        case .error: return .orange
        }
    }

    private var connectionLabel: String {
        switch appState.connectionState {
        case .connecting:   return "正在连接服务…"
        case .connected:    return appState.menuStatusLabel
        case .disconnected: return "服务未运行"
        }
    }

    private var connectionTone: Color {
        switch appState.connectionState {
        case .connecting:   return .secondary
        case .connected:    return .primary
        case .disconnected: return .orange
        }
    }

    private var activeConfigSubtitle: String {
        let cleanup = appState.config.textEnhancement.enabled ? "轻清理已开启" : "轻清理已关闭"
        return "Qwen 中文识别 · \(cleanup)"
    }
}
