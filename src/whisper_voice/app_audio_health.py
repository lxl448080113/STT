# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""AudioHealthMixin: minimal post-wake hook for the simplified recorder."""

from .utils import log


class AudioHealthMixin:
    def _resync_audio(self):
        """Swift sends this after `NSWorkspace.didWakeNotification`."""
        log("Audio resync requested", "INFO")
        self.recorder.resync_audio("app_resync")
