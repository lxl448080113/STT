from setuptools import setup

APP = ['src/whisper_voice/__main__.py']
DATA_FILES = []
OPTIONS = {
    'iconfile': 'src/whisper_voice/assets/LocalWhisper.icns',
    'plist': {
        'CFBundleName': 'Local Whisper',
        'CFBundleDisplayName': 'Local Whisper',
        'CFBundleIdentifier': 'com.gabrimatic.local-whisper',
        'CFBundleVersion': '1.2.0',
        'CFBundleShortVersionString': '1.2.0',
        'LSUIElement': True,
        'LSMinimumSystemVersion': '13.0',
        'NSMicrophoneUsageDescription': 'Local Whisper needs microphone access for voice transcription.',
        'NSAppleEventsUsageDescription': 'Local Whisper needs accessibility access for global hotkey detection.',
        'NSHighResolutionCapable': True,
    },
    'packages': ['whisper_voice', '_sounddevice_data'],
    'includes': [
        'rumps', 'sounddevice', 'numpy', 'requests',
        'pynput', 'pynput.keyboard', 'pynput.keyboard._darwin',
        'pynput.mouse', 'pynput.mouse._darwin',
        'pynput._util', 'pynput._util.darwin',
        'AppKit', 'Cocoa', 'Quartz',
    ],
    'resources': ['src/whisper_voice/assets'],
    'emulate_shell_environment': True,
    'site_packages': True,
}

setup(
    name='Local Whisper',
    app=APP,
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
