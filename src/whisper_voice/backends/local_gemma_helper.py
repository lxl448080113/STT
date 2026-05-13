# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""Local Gemma helper process for isolated MLX / mlx-vlm execution."""

from __future__ import annotations

import gc
import json
import sys
from pathlib import Path

from .local_gemma_shared import build_messages, post_process, resolve_prompt


class _HelperState:
    def __init__(self):
        self.model = None
        self.processor = None
        self.model_path: str | None = None

    def ensure_loaded(self, model_path: str) -> tuple[bool, str | None]:
        wanted = str(Path(model_path).expanduser())
        if (
            self.model is not None
            and self.processor is not None
            and self.model_path == wanted
        ):
            return True, None

        if self.model is not None or self.processor is not None:
            self.unload()

        try:
            from mlx_vlm import load as mlx_load

            model, processor = mlx_load(wanted)
        except Exception as e:
            self.model = None
            self.processor = None
            self.model_path = None
            return False, str(e)

        self.model = model
        self.processor = processor
        self.model_path = wanted
        return True, None

    def unload(self) -> None:
        self.model = None
        self.processor = None
        self.model_path = None
        gc.collect()
        try:
            import mlx.core as mx

            mx.clear_cache()
        except Exception:
            pass

    def fix(self, text: str, prompt: str) -> tuple[bool, str | None, str | None]:
        if self.model is None or self.processor is None:
            return False, None, "Model not loaded"

        try:
            from mlx_vlm import apply_chat_template as mlx_apply_chat_template
            from mlx_vlm import generate as mlx_generate

            messages = build_messages(text, prompt)
            formatted_prompt = mlx_apply_chat_template(
                self.processor,
                self.model.config,
                messages,
                add_generation_prompt=True,
                num_images=0,
                num_audios=0,
            )
            result = mlx_generate(
                self.model,
                self.processor,
                prompt=formatted_prompt,
                max_tokens=128,
                temperature=0.0,
                verbose=False,
            )
            raw = result.text if hasattr(result, "text") else str(result)
            cleaned = post_process(raw, original_text=text, prompt=prompt)
            return True, cleaned, None
        except Exception as e:
            return False, None, str(e)


def _send(message: dict) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    state = _HelperState()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as e:
            _send({"ok": False, "error": f"Invalid JSON: {e}"})
            continue

        msg_type = message.get("type")
        if msg_type == "shutdown":
            state.unload()
            _send({"ok": True, "type": "shutdown_done"})
            return 0

        model_path = message.get("model_path") or ""
        if not model_path:
            _send({"ok": False, "error": "model_path is required"})
            continue

        ok, err = state.ensure_loaded(model_path)
        if not ok:
            _send({"ok": False, "error": err or "Failed to load model"})
            continue

        if msg_type == "warmup":
            _send({"ok": True, "type": "warmup_done"})
            continue

        if msg_type == "fix":
            text = str(message.get("text") or "")
            prompt = resolve_prompt(str(message.get("prompt") or ""))
            ok, cleaned, err = state.fix(text, prompt)
            if not ok:
                _send({"ok": False, "error": err or "Cleanup failed"})
            else:
                _send({"ok": True, "type": "fix_done", "text": cleaned or text})
            continue

        _send({"ok": False, "error": f"Unknown message type: {msg_type}"})

    state.unload()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
