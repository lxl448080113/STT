import SwiftUI
import AppKit
import UserNotifications
import Foundation

// MARK: - Shared app state (singleton for delegate bridge)

@MainActor
let sharedAppState = AppState()

// MARK: - App delegate

final class AppDelegate: NSObject, NSApplicationDelegate, @unchecked Sendable {
    private var overlayController: OverlayWindowController?
    private var wakeObserver: NSObjectProtocol?

    private func ensureServiceRunning() {
        let whPath = AppDirectories.whBin
        guard FileManager.default.isExecutableFile(atPath: whPath) else { return }

        DispatchQueue.global(qos: .userInitiated).async {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: whPath)
            process.arguments = ["start"]
            do {
                try process.run()
            } catch {
                return
            }
            process.waitUntilExit()
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let state = sharedAppState
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        ensureServiceRunning()

        Task { @MainActor in
            state.setupIPC()
            state.ipcClient?.start()

            self.overlayController = OverlayWindowController(appState: state)

            self.installSleepWakeObservers(for: state)

            OnboardingFlag.markCompleted()
        }
    }

    @MainActor
    private func installSleepWakeObservers(for state: AppState) {
        let center = NSWorkspace.shared.notificationCenter
        wakeObserver = center.addObserver(
            forName: NSWorkspace.didWakeNotification,
            object: nil,
            queue: .main
        ) { _ in
            Task { @MainActor in
                state.ipcClient?.sendAction("resync_audio")
            }
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        if let observer = wakeObserver {
            NSWorkspace.shared.notificationCenter.removeObserver(observer)
            wakeObserver = nil
        }
        sharedAppState.ipcClient?.stopSync()
    }
}

// MARK: - App entry point

@main
struct LocalWhisperUIApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    private var appState: AppState { sharedAppState }

    var body: some Scene {
        MenuBarExtra {
            MenuBarView()
                .environment(appState)
        } label: {
            Image(systemName: appState.menuBarIconName)
                .modifier(MenuBarBounce(value: appState.phase, reduceMotion: reduceMotion))
        }
        .menuBarExtraStyle(.menu)

        Settings {
            SettingsView()
                .environment(appState)
        }
        .defaultSize(width: 880, height: 640)
        .windowResizability(.contentMinSize)
    }
}

private struct MenuBarBounce<V: Equatable>: ViewModifier {
    let value: V
    let reduceMotion: Bool
    func body(content: Content) -> some View {
        if reduceMotion {
            content
        } else {
            content.symbolEffect(.bounce, value: value)
        }
    }
}
