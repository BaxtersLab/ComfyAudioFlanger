import json
import os
from datetime import datetime
from typing import Any, Optional, Tuple

import numpy as np

try:
    import torch
except Exception:
    torch = None


class AudioFlangerWithOscillation:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "rate": (
                    "FLOAT",
                    {"default": 0.5, "min": 0.01, "max": 5.0, "step": 0.01},
                ),
                "depth": (
                    "FLOAT",
                    {"default": 0.7, "min": 0.0, "max": 1.0, "step": 0.01, "display": "slider"},
                ),
                "mix": (
                    "FLOAT",
                    {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01, "display": "slider"},
                ),
                "feedback": (
                    "FLOAT",
                    {"default": 0.2, "min": -0.95, "max": 0.95, "step": 0.01, "display": "slider"},
                ),
                "centre_delay_ms": (
                    "FLOAT",
                    {"default": 7.0, "min": 0.0, "max": 20.0, "step": 0.1, "display": "slider"},
                ),
                "static_mode": (["off", "on"],),
                "save_preset": (["no", "yes"],),
                "preset_filename": (
                    "STRING",
                    {"default": "my_flanger_preset"},
                ),
            }
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "process"
    CATEGORY = "audio/effects"

    def _extract_audio(self, audio: Any) -> Tuple[np.ndarray, int, Optional[dict], Optional[Any]]:
        """Return (waveform_np_bct, sample_rate, audio_dict_or_none, torch_device)."""
        audio_dict = audio if isinstance(audio, dict) else None
        waveform = audio_dict.get("waveform") if audio_dict is not None else audio
        sample_rate = int(audio_dict.get("sample_rate", 44100)) if audio_dict is not None else 44100

        torch_device = None
        if torch is not None and isinstance(waveform, torch.Tensor):
            try:
                torch_device = waveform.device
            except Exception:
                torch_device = None
            wf = waveform.detach()
            if not wf.is_floating_point():
                wf = wf.float()
            wf_np = wf.cpu().numpy()
        else:
            wf_np = np.asarray(waveform, dtype=np.float32)

        # Normalize to (batch, channels, samples)
        if wf_np.ndim == 1:
            wf_np = wf_np[None, None, :]
        elif wf_np.ndim == 2:
            if wf_np.shape[0] <= 8 and wf_np.shape[1] > wf_np.shape[0]:
                wf_np = wf_np[None, :, :]
            else:
                wf_np = wf_np.T[None, :, :]
        elif wf_np.ndim == 3:
            if not (wf_np.shape[1] <= 8 and wf_np.shape[2] > wf_np.shape[1]):
                wf_np = np.transpose(wf_np, (0, 2, 1))
        else:
            wf_np = wf_np.reshape(wf_np.shape[0], -1, wf_np.shape[-1])

        return wf_np.astype(np.float32, copy=False), sample_rate, audio_dict, torch_device

    def _pack_audio(self, waveform_np_bct: np.ndarray, sample_rate: int,
                    audio_dict: Optional[dict], torch_device: Optional[Any]) -> Any:
        if audio_dict is None:
            return waveform_np_bct
        if torch is not None:
            wf_t = torch.from_numpy(waveform_np_bct)
            if torch_device is not None:
                try:
                    wf_t = wf_t.to(torch_device)
                except Exception:
                    pass
            return {"waveform": wf_t, "sample_rate": int(sample_rate)}
        return {"waveform": waveform_np_bct, "sample_rate": int(sample_rate)}

    def process(
        self,
        audio,
        rate,
        depth,
        mix,
        feedback,
        centre_delay_ms,
        static_mode,
        save_preset,
        preset_filename,
        # Legacy keyword args kept for backward compat with older saved workflows.
        # Not exposed in INPUT_TYPES — ComfyUI will never pass these.
        oscillate: str = "no",
        osc_rate: float = 0.25,
        osc_rate_amount: float = 0.3,
        osc_depth_amount: float = 0.25,
    ):
        wf_bct, sample_rate, audio_dict, torch_device = self._extract_audio(audio)

        if wf_bct.size == 0:
            return (self._pack_audio(wf_bct, sample_rate, audio_dict, torch_device),)

        rate = float(rate)
        depth = float(depth)
        mix = float(mix)
        feedback = float(feedback)
        centre_delay_ms = float(centre_delay_ms)
        effective_depth = 0.0 if static_mode == "on" else depth

        out_bct = wf_bct.copy()
        for b in range(out_bct.shape[0]):
            out_bct[b] = self._apply_flanger(
                samples=wf_bct[b],
                sample_rate=sample_rate,
                rate=rate,
                depth=effective_depth,
                mix=mix,
                feedback=feedback,
                centre_delay_ms=centre_delay_ms,
            )

        if save_preset == "yes" and str(preset_filename).strip():
            self._save_preset(
                {
                    "effect": "Flanger",
                    "rate": rate,
                    "depth": depth,
                    "mix": mix,
                    "feedback": feedback,
                    "centre_delay_ms": centre_delay_ms,
                    "static_mode": static_mode,
                },
                str(preset_filename).strip(),
            )

        return (self._pack_audio(out_bct, sample_rate, audio_dict, torch_device),)

    def _apply_flanger(
        self,
        samples: np.ndarray,
        sample_rate: int,
        rate: float,
        depth: float,
        mix: float,
        feedback: float,
        centre_delay_ms: float,
    ) -> np.ndarray:
        """
        Flanger with sine LFO and linear-interpolated delay line.

        samples: (channels, T) float32
        LFO values are pre-computed as a numpy array; the feedback loop
        is the only part that must run sample-by-sample (data dependency).
        """
        samples = np.asarray(samples, dtype=np.float32)
        num_ch = int(samples.shape[0])
        num_samp = int(samples.shape[1]) if samples.ndim > 1 else int(samples.shape[0])
        if samples.ndim == 1:
            samples = samples[None, :]

        max_delay_samp = max(2, int(0.020 * sample_rate))  # 20 ms ceiling
        centre_samp = float(np.clip(centre_delay_ms / 1000.0 * sample_rate, 1.0, max_delay_samp - 1.0))
        excursion = depth * (max_delay_samp - centre_samp) / 2.0

        # Pre-compute LFO over all samples (vectorized — avoids per-sample sin())
        t = np.arange(num_samp, dtype=np.float64) / sample_rate
        lfo = np.sin(2.0 * np.pi * rate * t).astype(np.float32)
        delay_f = np.clip(centre_samp + excursion * lfo, 1.0, max_delay_samp - 1.0)
        delay_i = delay_f.astype(np.int32)
        delay_fr = (delay_f - delay_i).astype(np.float32)

        fb = float(np.clip(feedback, -0.95, 0.95))
        w_mix = float(np.clip(mix, 0.0, 1.0))
        dry_mix = 1.0 - w_mix

        output = np.empty_like(samples)

        for ch in range(num_ch):
            buf = np.zeros(max_delay_samp, dtype=np.float32)
            w = 0
            ch_in = samples[ch]
            ch_out = np.empty(num_samp, dtype=np.float32)

            for i in range(num_samp):
                d = int(delay_i[i])
                fr = float(delay_fr[i])
                r1 = (w - d) % max_delay_samp
                r2 = (w - d - 1) % max_delay_samp
                delayed = (1.0 - fr) * float(buf[r1]) + fr * float(buf[r2])

                x = float(ch_in[i])
                v = x + fb * delayed
                # inline clip — faster than np.clip for scalars
                buf[w] = v if -1.0 <= v <= 1.0 else (1.0 if v > 0.0 else -1.0)
                w = (w + 1) % max_delay_samp
                ch_out[i] = dry_mix * x + w_mix * delayed

            output[ch] = ch_out

        return output

    def _save_preset(self, data: dict, filename: str) -> None:
        try:
            preset_root: Optional[str] = None
            try:
                import folder_paths  # type: ignore
                get_out = getattr(folder_paths, "get_output_directory", None)
                if callable(get_out):
                    preset_root = str(get_out())
                else:
                    preset_root = getattr(folder_paths, "output_directory", None)
            except Exception:
                preset_root = None

            if preset_root and str(preset_root).strip():
                preset_dir = os.path.join(preset_root, "ComfyAudioFlanger", "presets")
            else:
                preset_dir = os.path.join(os.path.dirname(__file__), "presets")

            os.makedirs(preset_dir, exist_ok=True)

            data = dict(data)
            data["saved_at"] = datetime.now().isoformat()
            data["node_version"] = "1.1.0"

            filename = "".join(c for c in filename if c.isalnum() or c in (" ", "-", "_")).strip()
            if not filename:
                filename = "flanger_preset"

            path = os.path.join(preset_dir, f"{filename}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass  # keep node execution robust
