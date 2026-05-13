import SwiftUI
import AppKit

// MARK: - Onboarding view

struct OnboardingView: View {
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.l) {
            Text("欢迎使用 Local Whisper")
                .font(Theme.Typography.headline)
            Text("这是一套本地中文语音输入工具：录音后交给 Qwen3-ASR 转写，再按需用本地 Gemma 做轻度文本清理，最后插入到当前光标位置。")
                .font(Theme.Typography.body)
                .fixedSize(horizontal: false, vertical: true)

            VStack(alignment: .leading, spacing: Theme.Spacing.m) {
                Text("开始前请确认：")
                    .font(Theme.Typography.captionEmphasized)
                Text("1. 已授予麦克风权限")
                Text("2. 已授予辅助功能权限")
                Text("3. 默认热键是右侧 Option 双击开始录音，再按一次结束")
            }
            .font(Theme.Typography.caption)
            .foregroundStyle(.secondary)

            HStack {
                Spacer()
                Button("完成") {
                    finish()
                }
                .buttonStyle(.borderedProminent)
            }
        }
        .padding(Theme.Spacing.xl)
        .frame(minWidth: 520, minHeight: 320)
    }

    private func finish() {
        OnboardingFlag.markCompleted()
        dismiss()
    }
}

// MARK: - Completion flag

enum OnboardingFlag {
    private static var path: URL {
        let dir = URL(fileURLWithPath: AppDirectories.whisper)
        return dir.appendingPathComponent(".onboarded")
    }

    static var hasCompleted: Bool {
        FileManager.default.fileExists(atPath: path.path)
    }

    static func markCompleted() {
        try? FileManager.default.createDirectory(
            at: path.deletingLastPathComponent(), withIntermediateDirectories: true
        )
        try? Data().write(to: path)
    }
}

// MARK: - Window presenter

@MainActor
final class OnboardingPresenter {
    static let shared = OnboardingPresenter()

    private var window: NSWindow?

    private init() {}

    func present(with state: AppState) {
        if let existing = window {
            NSApp.setActivationPolicy(.regular)
            NSApp.activate(ignoringOtherApps: true)
            existing.makeKeyAndOrderFront(nil)
            existing.orderFrontRegardless()
            return
        }
        let hosting = NSHostingController(rootView: OnboardingView().environment(state))
        hosting.preferredContentSize = NSSize(width: 560, height: 340)
        let window = NSWindow(contentViewController: hosting)
        window.styleMask = [.titled, .closable, .fullSizeContentView]
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.title = ""
        window.isReleasedWhenClosed = false
        window.setContentSize(NSSize(width: 560, height: 340))
        window.setFrameAutosaveName("LocalWhisperOnboarding")
        if !window.setFrameUsingName("LocalWhisperOnboarding") {
            window.center()
        }
        window.level = .normal
        window.delegate = OnboardingWindowDelegate.shared
        self.window = window
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.orderFrontRegardless()
    }

    fileprivate func didClose() {
        self.window = nil
        let anotherWindowOpen = NSApp.windows.contains { win in
            win.isVisible && win.title.localizedCaseInsensitiveContains("settings")
        }
        if !anotherWindowOpen {
            NSApp.setActivationPolicy(.accessory)
        }
    }
}

@MainActor
private final class OnboardingWindowDelegate: NSObject, NSWindowDelegate {
    static let shared = OnboardingWindowDelegate()

    nonisolated func windowWillClose(_ notification: Notification) {
        Task { @MainActor in
            OnboardingFlag.markCompleted()
            OnboardingPresenter.shared.didClose()
        }
    }
}
