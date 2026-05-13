import Foundation
import SwiftUI
import UserNotifications

// MARK: - AppState

@Observable
@MainActor
final class AppState {
    var phase: AppPhase = .idle
    var durationSeconds: Double = 0.0
    var rmsLevel: Double = 0.0
    var lastText: String? = nil
    var statusText: String = "启动中…"
    // Latched so the idle state_update (sent ~1.5s after done) can't wipe "Copied!"/"Pasted!".
    var doneStatusText: String = ""
    // Latched so errors (e.g. "Update failed: git pull error") stay visible
    // in the menu until the user does something that produces new activity.
    var latchedErrorText: String = ""
    var history: [HistoryEntry] = []
    var config: AppConfig = .defaultConfig
    var connectionState: ConnectionState = .connecting
    var lastConfigUpdateResult: ConfigUpdateResult? = nil
    var configUpdateResultSerial: Int = 0

    // Called whenever phase changes. Set by OverlayWindowController.
    var onPhaseChange: ((AppPhase) -> Void)?

    private(set) var ipcClient: IPCClient?

    init() {}

    func setupIPC() {
        let client = IPCClient(appState: self)
        ipcClient = client
    }

    // MARK: - Incoming message handling

    func apply(_ message: IncomingMessage) {
        switch message {
        case .configSnapshot(let config):
            self.config = config

        case .configUpdateResult(let ok, let message):
            self.lastConfigUpdateResult = ConfigUpdateResult(ok: ok, message: message)
            self.configUpdateResultSerial += 1

        case .stateUpdate(let phase, let duration, let rms, let text, let statusText):
            let oldPhase = self.phase
            let normalizedStatus = (statusText ?? defaultStatusText(for: phase)).normalizingEllipsis
            self.phase = phase
            self.statusText = normalizedStatus
            if let text {
                self.lastText = text
            }
            self.rmsLevel = rms
            self.durationSeconds = duration

            switch phase {
            case .done:
                self.doneStatusText = normalizedStatus
            default:
                self.doneStatusText = ""
            }

            switch phase {
            case .error:
                self.latchedErrorText = normalizedStatus
            case .recording, .processing:
                // New activity replaces the stale error.
                self.latchedErrorText = ""
            case .idle, .done:
                // Preserve the latched error through the trailing idle tick.
                break
            }

            if phase != oldPhase {
                onPhaseChange?(phase)
            }

        case .historyUpdate(let entries):
            self.history = entries

        case .notification(let title, let body):
            let content = UNMutableNotificationContent()
            content.title = title.normalizingEllipsis
            content.body = body.normalizingEllipsis
            content.sound = .default
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil)
            UNUserNotificationCenter.current().add(request)
        }
    }

    private func defaultStatusText(for phase: AppPhase) -> String {
        switch phase {
        case .idle: return ""
        case .recording: return "录音中…"
        case .processing: return "识别中…"
        case .done: return "已完成"
        case .error: return "出错了"
        }
    }

    // MARK: - Computed

    var menuStatusLabel: String {
        // Intentionally stable strings during recording/processing. If this
        // label changed per state_update (10+/sec during recording), the whole
        // MenuBarView would re-render on every tick, which destroys hover
        // state: the cursor "jumps" and submenus refuse to open. Live duration
        // lives on the overlay pill, not here.
        switch phase {
        case .idle:
            if !latchedErrorText.isEmpty { return latchedErrorText }
            return statusText.isEmpty ? "就绪" : statusText
        case .recording:
            return "录音中…"
        case .processing:
            return "识别中…"
        case .done:
            return doneStatusText.isEmpty ? "已完成" : doneStatusText
        case .error:
            let text = latchedErrorText.isEmpty ? statusText : latchedErrorText
            return text.isEmpty ? "出错了" : text
        }
    }

    var menuBarIconName: String {
        switch phase {
        case .idle: return "waveform"
        case .recording: return "waveform.badge.mic"
        case .processing: return "ellipsis"
        case .done: return "checkmark.circle.fill"
        case .error: return "exclamationmark.triangle.fill"
        }
    }

    var hasHistory: Bool {
        !history.isEmpty
    }

    var historyWithAudio: [HistoryEntry] {
        history.filter { $0.audioPath != nil }
    }
}

struct ConfigUpdateResult: Sendable, Equatable {
    var ok: Bool
    var message: String?
}

// MARK: - Ellipsis normalization

private extension String {
    /// Three-dot ellipses from Python status strings get mapped to the single
    /// Unicode ellipsis so everything the user sees uses one glyph.
    var normalizingEllipsis: String {
        replacingOccurrences(of: "...", with: "…")
    }
}

// MARK: - Connection state

enum ConnectionState: Sendable {
    case connecting
    case connected
    case disconnected

    var label: String {
        switch self {
        case .connecting:   return "连接中…"
        case .connected:    return "已连接"
        case .disconnected: return "未运行"
        }
    }

    @MainActor
    var tone: Theme.Tone {
        switch self {
        case .connecting:   return .neutral
        case .connected:    return .success
        case .disconnected: return .warning
        }
    }
}
