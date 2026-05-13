import SwiftUI
import AppKit

// MARK: - About panel

struct AboutView: View {
    @Environment(AppState.self) private var appState
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private var version: String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
    }

    private var build: String {
        Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? ""
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.Spacing.xl) {
                hero
                productCard
                creditsCard
                authorCard
                tutorialCard
            }
            .padding(Theme.Spacing.xxl)
            .frame(maxWidth: 640)
            .frame(maxWidth: .infinity)
        }
    }

    // MARK: - Hero

    private var hero: some View {
        VStack(spacing: Theme.Spacing.m) {
            ZStack {
                Circle()
                    .fill(LinearGradient(
                        colors: [Color.accentColor.opacity(0.30), Color.accentColor.opacity(0.05)],
                        startPoint: .top,
                        endPoint: .bottom
                    ))
                    .frame(width: 120, height: 120)
                Image(systemName: "waveform.badge.mic")
                    .font(.system(size: 56, weight: .regular))
                    .foregroundStyle(.primary)
                    .symbolRenderingMode(.hierarchical)
                    .modifier(BreatheIfMotionAllowed(reduceMotion: reduceMotion))
            }
            .accessibilityHidden(true)

            VStack(spacing: Theme.Spacing.xs) {
                Text("Local Whisper")
                    .font(Theme.Typography.title)
                Text(versionLine)
                    .font(Theme.Typography.mono)
                    .foregroundStyle(.secondary)
                    .textSelection(.enabled)
            }

            Text("面向 macOS 的本地中文语音输入工具。\n围绕 Qwen3 ASR 与本地 Gemma 轻清理构建，强调速度、稳定和隐私。")
                .font(Theme.Typography.body)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .lineSpacing(3)
                .padding(.horizontal, Theme.Spacing.l)
        }
    }

    private var versionLine: String {
        if build.isEmpty || build == version {
            return "版本 \(version)"
        }
        return "版本 \(version) (\(build))"
    }

    // MARK: - Product

    private var productCard: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.m) {
            sectionLabel("产品说明", icon: "info.circle.fill")
            VStack(alignment: .leading, spacing: Theme.Spacing.s) {
                Text("这是一版精简后的 Local Whisper Lite。")
                    .font(Theme.Typography.bodyEmphasized)
                Text("当前产品主链路只保留：热键录音 → Qwen3-ASR 中文识别 → 按录音时长决定是否调用 Gemma 轻清理 → 自动插入当前输入位置。")
                    .font(Theme.Typography.body)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Text("目标是让常驻行为更简单、模型更聚焦、设置更直接。")
                    .font(Theme.Typography.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(Theme.Spacing.l + 2)
        .cardSurface()
    }

    // MARK: - Credits

    private var creditsCard: some View {
        VStack(alignment: .leading, spacing: 0) {
            sectionLabel("构建基础", icon: "shippingbox.fill")
            VStack(alignment: .leading, spacing: Theme.Spacing.m) {
                creditCategory(title: "识别链路", entries: [
                    ("Qwen3-ASR", "Alibaba Qwen", "https://github.com/QwenLM/Qwen3-ASR"),
                    ("mlx-qwen3-asr", "moona3k", "https://github.com/moona3k/mlx-qwen3-asr"),
                    ("mlx-audio", "ml-explore", "https://github.com/ml-explore/mlx-audio"),
                ])
                Divider().padding(.vertical, 2)
                creditCategory(title: "清理链路", entries: [
                    ("Gemma", "Google DeepMind", "https://ai.google.dev/gemma"),
                    ("mlx-vlm", "ml-explore", "https://github.com/ml-explore/mlx-vlm"),
                ])
                Divider().padding(.vertical, 2)
                creditCategory(title: "桌面与系统", entries: [
                    ("SwiftUI", "Apple", "https://developer.apple.com/xcode/swiftui/"),
                    ("PyObjC / Quartz", "Ronald Oussoren", "https://pyobjc.readthedocs.io/"),
                    ("sounddevice", "python-sounddevice", "https://python-sounddevice.readthedocs.io/"),
                ])
            }
        }
        .padding(Theme.Spacing.l + 2)
        .cardSurface()
    }

    private func sectionLabel(_ text: String, icon: String) -> some View {
        HStack(spacing: 6) {
            Image(systemName: icon)
                .foregroundStyle(.secondary)
                .symbolRenderingMode(.hierarchical)
            Text(text)
                .font(Theme.Typography.captionEmphasized)
                .foregroundStyle(.secondary)
                .textCase(.uppercase)
        }
        .padding(.bottom, Theme.Spacing.m)
    }

    private func creditCategory(title: String, entries: [(String, String, String)]) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title)
                .font(Theme.Typography.captionEmphasized)
                .foregroundStyle(.primary)
            ForEach(entries, id: \.0) { (name, attribution, url) in
                HStack(spacing: Theme.Spacing.s) {
                    Text(name)
                        .font(Theme.Typography.body)
                    Text("·").foregroundStyle(.tertiary)
                    Text(attribution)
                        .font(Theme.Typography.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button {
                        openExternal(url)
                    } label: {
                        Image(systemName: "arrow.up.forward.app")
                            .foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                    .help(url)
                    .accessibilityLabel("打开 \(name) 官网")
                }
            }
        }
    }

    // MARK: - Author

    private var authorCard: some View {
        HStack(spacing: Theme.Spacing.l - 2) {
            Image(systemName: "person.crop.circle")
                .font(.system(size: 36))
                .foregroundStyle(.secondary)
                .symbolRenderingMode(.hierarchical)
            VStack(alignment: .leading, spacing: 2) {
                Text("作者：Lthunder")
                    .font(Theme.Typography.bodyEmphasized)
                Text("当前界面与 Lite 版产品整理由 Lthunder 维护。")
                    .font(Theme.Typography.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Button("查看 GitHub") {
                openExternal("https://github.com/gabrimatic/local-whisper")
            }
            .buttonStyle(.link)
        }
        .padding(Theme.Spacing.l)
        .cardSurface()
    }

    // MARK: - Tutorial

    private var tutorialCard: some View {
        HStack(spacing: Theme.Spacing.m) {
            Image(systemName: "play.circle.fill")
                .font(.title2)
                .foregroundStyle(Color.accentColor)
                .symbolRenderingMode(.hierarchical)
            VStack(alignment: .leading, spacing: 2) {
                Text("重新查看引导")
                    .font(Theme.Typography.bodyEmphasized)
                Text("随时重新查看首次使用引导。")
                    .font(Theme.Typography.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Button("重新打开") {
                OnboardingPresenter.shared.present(with: appState)
            }
            .buttonStyle(.bordered)
        }
        .padding(Theme.Spacing.l - 2)
        .tintedCard(.accentColor)
    }

    private func openExternal(_ string: String) {
        guard let url = URL(string: string) else { return }
        NSWorkspace.shared.open(url)
    }
}

private struct BreatheIfMotionAllowed: ViewModifier {
    let reduceMotion: Bool
    func body(content: Content) -> some View {
        if reduceMotion {
            content
        } else {
            content.symbolEffect(.breathe)
        }
    }
}
