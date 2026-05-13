# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""Duration-based gate for deciding whether Gemma cleanup is worth running."""

from __future__ import annotations


def should_enhance_text(
    text: str,
    recording_duration_seconds: float,
    config,
) -> tuple[bool, str]:
    """Return whether Gemma cleanup should run, plus a human-readable reason."""
    text = (text or "").strip()
    if not text:
        return False, "empty text"

    te = config.text_enhancement
    if getattr(te, "force_cleanup", False):
        return True, "forced by user setting"

    if not getattr(te, "auto_cleanup", True):
        return False, "auto cleanup disabled"

    threshold = float(getattr(te, "min_cleanup_recording_seconds", 10.0) or 0.0)
    recording_duration_seconds = max(0.0, float(recording_duration_seconds or 0.0))

    if threshold <= 0:
        return True, "duration gate disabled"

    if recording_duration_seconds > threshold:
        return True, (
            f"recording duration {recording_duration_seconds:.1f}s > {threshold:.1f}s"
        )

    return False, (
        f"recording duration {recording_duration_seconds:.1f}s <= {threshold:.1f}s"
    )
