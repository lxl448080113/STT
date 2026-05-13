import Foundation

// MARK: - App Phase

enum AppPhase: String, Codable, Sendable {
    case idle
    case recording
    case processing
    case done
    case error
}

// MARK: - Config structs

struct HotkeyConfig: Codable, Sendable, Equatable {
    var key: String
    var doubleTapThreshold: Double

    enum CodingKeys: String, CodingKey {
        case key
        case doubleTapThreshold = "double_tap_threshold"
    }
}

struct TranscriptionConfig: Codable, Sendable, Equatable {
    var engine: String
}

struct Qwen3ASRZHConfig: Codable, Sendable, Equatable {
    var modelPath: String
    var language: String
    var timeout: Double
    var idleUnloadMinutes: Int

    enum CodingKeys: String, CodingKey {
        case language, timeout
        case modelPath = "model_path"
        case idleUnloadMinutes = "idle_unload_minutes"
    }
}

struct TextEnhancementConfig: Codable, Sendable, Equatable {
    var enabled: Bool
    var modelPath: String
    var mode: String
    var idleUnloadMinutes: Int
    var autoCleanup: Bool
    var forceCleanup: Bool
    var minCleanupRecordingSeconds: Double
    var prompt: String

    enum CodingKeys: String, CodingKey {
        case enabled, mode, prompt
        case modelPath = "model_path"
        case idleUnloadMinutes = "idle_unload_minutes"
        case autoCleanup = "auto_cleanup"
        case forceCleanup = "force_cleanup"
        case minCleanupRecordingSeconds = "min_cleanup_recording_seconds"
    }
}

struct AudioConfig: Codable, Sendable, Equatable {
    var sampleRate: Int
    var minDuration: Double
    var maxDuration: Int
    var minRms: Double
    var vadEnabled: Bool
    var noiseReduction: Bool
    var normalizeAudio: Bool

    enum CodingKeys: String, CodingKey {
        case sampleRate = "sample_rate"
        case minDuration = "min_duration"
        case maxDuration = "max_duration"
        case minRms = "min_rms"
        case vadEnabled = "vad_enabled"
        case noiseReduction = "noise_reduction"
        case normalizeAudio = "normalize_audio"
    }
}

struct UIConfig: Codable, Sendable, Equatable {
    var showOverlay: Bool
    var overlayOpacity: Double
    var soundsEnabled: Bool
    var notificationsEnabled: Bool
    var autoPaste: Bool
    var copyToClipboard: Bool

    enum CodingKeys: String, CodingKey {
        case showOverlay = "show_overlay"
        case overlayOpacity = "overlay_opacity"
        case soundsEnabled = "sounds_enabled"
        case notificationsEnabled = "notifications_enabled"
        case autoPaste = "auto_paste"
        case copyToClipboard = "copy_to_clipboard"
    }
}

struct BackupConfig: Codable, Sendable, Equatable {
    var directory: String
    var historyLimit: Int

    enum CodingKeys: String, CodingKey {
        case directory
        case historyLimit = "history_limit"
    }
}

struct ReplacementsConfig: Codable, Sendable, Equatable {
    var enabled: Bool
    var rules: [String: String]
}

struct DictationConfig: Codable, Sendable, Equatable {
    var enabled: Bool
    var commands: [String: String]
}

struct AppConfig: Codable, Sendable, Equatable {
    var hotkey: HotkeyConfig
    var transcription: TranscriptionConfig
    var qwen3AsrZh: Qwen3ASRZHConfig
    var textEnhancement: TextEnhancementConfig
    var audio: AudioConfig
    var ui: UIConfig
    var backup: BackupConfig
    var replacements: ReplacementsConfig
    var dictation: DictationConfig

    enum CodingKeys: String, CodingKey {
        case hotkey
        case transcription
        case qwen3AsrZh = "qwen3_asr_zh"
        case textEnhancement = "text_enhancement"
        case audio
        case ui
        case backup
        case replacements
        case dictation
    }

    init(
        hotkey: HotkeyConfig,
        transcription: TranscriptionConfig,
        qwen3AsrZh: Qwen3ASRZHConfig,
        textEnhancement: TextEnhancementConfig,
        audio: AudioConfig,
        ui: UIConfig,
        backup: BackupConfig,
        replacements: ReplacementsConfig,
        dictation: DictationConfig
    ) {
        self.hotkey = hotkey
        self.transcription = transcription
        self.qwen3AsrZh = qwen3AsrZh
        self.textEnhancement = textEnhancement
        self.audio = audio
        self.ui = ui
        self.backup = backup
        self.replacements = replacements
        self.dictation = dictation
    }

    static var defaultConfig: AppConfig {
        AppConfig(
            hotkey: HotkeyConfig(key: "alt_r", doubleTapThreshold: 0.4),
            transcription: TranscriptionConfig(engine: "qwen3_asr_zh"),
            qwen3AsrZh: Qwen3ASRZHConfig(
                modelPath: "~/.whisper/models/qwen3-asr-1.7b-4bit",
                language: "zh",
                timeout: 0,
                idleUnloadMinutes: 5
            ),
            textEnhancement: TextEnhancementConfig(
                enabled: true,
                modelPath: "~/.whisper/models/gemma-4-e2b-4bit",
                mode: "light_cleanup",
                idleUnloadMinutes: 1,
                autoCleanup: true,
                forceCleanup: false,
                minCleanupRecordingSeconds: 10.0,
                prompt: ""
            ),
            audio: AudioConfig(
                sampleRate: 16000,
                minDuration: 0,
                maxDuration: 0,
                minRms: 0.005,
                vadEnabled: true,
                noiseReduction: true,
                normalizeAudio: true
            ),
            ui: UIConfig(
                showOverlay: true,
                overlayOpacity: 0.92,
                soundsEnabled: false,
                notificationsEnabled: false,
                autoPaste: true,
                copyToClipboard: true
            ),
            backup: BackupConfig(directory: "~/.whisper", historyLimit: 0),
            replacements: ReplacementsConfig(enabled: false, rules: [:]),
            dictation: DictationConfig(enabled: true, commands: [:])
        )
    }
}

// MARK: - History

struct HistoryEntry: Codable, Identifiable, Sendable {
    var id: String
    var text: String
    var timestamp: Double
    var audioPath: String?

    enum CodingKeys: String, CodingKey {
        case id, text, timestamp
        case audioPath = "audio_path"
    }

    var date: Date {
        Date(timeIntervalSince1970: timestamp)
    }
}

// MARK: - Incoming messages

enum IncomingMessage: Sendable {
    case configSnapshot(AppConfig)
    case configUpdateResult(ok: Bool, message: String?)
    case stateUpdate(phase: AppPhase, durationSeconds: Double, rmsLevel: Double, text: String?, statusText: String?)
    case historyUpdate([HistoryEntry])
    case notification(title: String, body: String)
}

private struct RawIncoming: Decodable {
    var type: String
    var config: AppConfig?
    var ok: Bool?
    var message: String?
    var phase: AppPhase?
    var duration_seconds: Double?
    var rms_level: Double?
    var text: String?
    var status_text: String?
    var entries: [HistoryEntry]?
}

func decodeIncomingMessage(_ data: Data) throws -> IncomingMessage {
    let raw = try JSONDecoder().decode(RawIncoming.self, from: data)
    switch raw.type {
    case "config_snapshot":
        guard let config = raw.config else {
            throw DecodingError.dataCorrupted(.init(codingPath: [], debugDescription: "Missing config in config_snapshot"))
        }
        return .configSnapshot(config)
    case "config_update_result":
        return .configUpdateResult(ok: raw.ok ?? false, message: raw.message)
    case "state_update":
        return .stateUpdate(
            phase: raw.phase ?? .idle,
            durationSeconds: raw.duration_seconds ?? 0,
            rmsLevel: raw.rms_level ?? 0,
            text: raw.text,
            statusText: raw.status_text
        )
    case "history_update":
        return .historyUpdate(raw.entries ?? [])
    case "notification":
        if let msg = try? JSONDecoder().decode(NotificationMessage.self, from: data) {
            return .notification(title: msg.title, body: msg.body)
        }
        throw DecodingError.dataCorrupted(.init(codingPath: [], debugDescription: "Malformed notification message"))
    default:
        throw DecodingError.dataCorrupted(.init(codingPath: [], debugDescription: "Unknown message type: \(raw.type)"))
    }
}

// MARK: - Notification message (Python → Swift)

struct NotificationMessage: Codable {
    let type: String
    let title: String
    let body: String
}

// MARK: - Outgoing messages

struct ActionMessage: Encodable, Sendable {
    var type = "action"
    var action: String
    var id: String?
}

struct ReplacementAddMessage: Encodable, Sendable {
    var type = "replacement_add"
    var spoken: String
    var replacement: String
}

struct ReplacementRemoveMessage: Encodable, Sendable {
    var type = "replacement_remove"
    var spoken: String
}

struct ConfigUpdateMessage: Encodable, Sendable {
    var type = "config_update"
    var section: String
    var key: String
    var value: AnyEncodable
}

struct ConfigBatchChange: Encodable, Sendable {
    var section: String
    var key: String
    var value: AnyEncodable
}

struct ConfigUpdateBatchMessage: Encodable, Sendable {
    var type = "config_update_batch"
    var changes: [ConfigBatchChange]
}

struct AnyEncodable: Encodable, @unchecked Sendable {
    private let _encode: (Encoder) throws -> Void

    init<T: Encodable>(_ value: T) {
        self._encode = value.encode
    }

    func encode(to encoder: Encoder) throws {
        try _encode(encoder)
    }
}
