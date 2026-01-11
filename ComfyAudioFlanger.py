import json
import os
from datetime import datetime
from typing import Any, Optional, Tuple

import numpy as np

try:
    import torch
except Exception:  # torch should exist in ComfyUI, but keep import-safe
    torch = None


class AudioFlangerWithOscillation:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "rate": (
                    "FLOAT",
                    {
                        "default": 0.5,
                        "min": 0.01,
                        "max": 5.0,
                        "step": 0.01,
                    },
                ),
                "depth": (
                    "FLOAT",
                    {
                        "default": 0.7,
                        "min": 0.0,
                        "max": 1.0,
                        "step": 0.01,
                        "display": "slider",
                    },
                ),
                "mix": (
                    "FLOAT",
                    {
                        "default": 0.5,
                        "min": 0.0,
                        "max": 1.0,
                        "step": 0.01,
                    },
                ),
                "feedback": (
                    "FLOAT",
                    {
                        "default": 0.2,
                        "min": -0.95,
                        "max": 0.95,
                        "step": 0.01,
                    },
                ),
                "centre_delay_ms": (
                    "FLOAT",
                    {
                        "default": 7.0,
                        "min": 0.0,
                        "max": 20.0,
                        "step": 0.1,
                        "display": "slider",
                    },
                ),
                "oscillate": (["no", "yes"],),
                "osc_rate": (
                    "FLOAT",
                    {
                        "default": 0.25,
                        "min": 0.01,
                        "max": 5.0,
                        "step": 0.01,
                    },
                ),
                "osc_rate_amount": (
                    "FLOAT",
                    {
                        "default": 0.3,
                        "min": 0.0,
                        "max": 2.0,
                        "step": 0.01,
                        "display": "slider",
                    },
                ),
                "osc_depth_amount": (
                    "FLOAT",
                    {
                        "default": 0.25,
                        "min": 0.0,
                        "max": 0.8,
                        "step": 0.01,
                        "display": "slider",
                    },
                ),
                "static_mode": (["off", "on"],),
                "save_preset": (["no", "yes"],),
                "preset_filename": (
                    "STRING",
                    {
                        "default": "my_flanger_preset",
                    },
                ),
            }
        }

    RETURN_TYPES = ("AUDIO",)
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
            # Prefer (channels, samples) when plausible
            if wf_np.shape[0] <= 8 and wf_np.shape[1] > wf_np.shape[0]:
                wf_np = wf_np[None, :, :]
            else:
                wf_np = wf_np.T[None, :, :]
        elif wf_np.ndim == 3:
            # Assume either (batch, channels, samples) or (batch, samples, channels)
            if not (wf_np.shape[1] <= 8 and wf_np.shape[2] > wf_np.shape[1]):
                wf_np = np.transpose(wf_np, (0, 2, 1))
        else:
            wf_np = wf_np.reshape(wf_np.shape[0], -1, wf_np.shape[-1])

        return wf_np.astype(np.float32, copy=False), sample_rate, audio_dict, torch_device

    def _pack_audio(self, waveform_np_bct: np.ndarray, sample_rate: int, audio_dict: Optional[dict], torch_device: Optional[Any]) -> Any:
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
        oscillate,
        osc_rate,
        osc_rate_amount,
        osc_depth_amount,
        static_mode,
        save_preset,
        preset_filename,
    ):
        wf_bct, sample_rate, audio_dict, torch_device = self._extract_audio(audio)

        if wf_bct.size == 0:
            return (self._pack_audio(wf_bct, sample_rate, audio_dict, torch_device),)

        rate = float(rate)
        depth = float(depth)
        mix = float(mix)
        feedback = float(feedback)
        centre_delay_ms = float(centre_delay_ms)
        osc_rate = float(osc_rate)
        osc_rate_amount = float(osc_rate_amount)
        osc_depth_amount = float(osc_depth_amount)

        num_samples = int(wf_bct.shape[-1])
        duration = num_samples / float(sample_rate)
        block_size = 1024

        if static_mode == "on":
            mod_rate = np.full(num_samples, rate, dtype=np.float32)
            mod_depth = np.full(num_samples, depth, dtype=np.float32)
        else:
            mod_rate, mod_depth = self.generate_modulation_envelopes(
                oscillate=oscillate,
                base_rate=rate,
                base_depth=depth,
                osc_rate=osc_rate,
                osc_rate_amount=osc_rate_amount,
                osc_depth_amount=osc_depth_amount,
                duration=duration,
                num_samples=num_samples,
            )

        out_bct = wf_bct.copy()
        for b in range(out_bct.shape[0]):
            out_bct[b] = self.apply_flanger_blockwise(
                samples=wf_bct[b],
                sample_rate=sample_rate,
                mod_rate=mod_rate,
                mod_depth=mod_depth,
                mix=mix,
                feedback=feedback,
                centre_delay_ms=centre_delay_ms,
                block_size=block_size,
            )

        if save_preset == "yes" and str(preset_filename).strip():
            self.save_preset_to_json(
                {
                    "effect": "Flanger",
                    "rate": rate,
                    "depth": depth,
                    "mix": mix,
                    "feedback": feedback,
                    "centre_delay_ms": centre_delay_ms,
                    "oscillate": oscillate,
                    "osc_rate": osc_rate,
                    "osc_rate_amount": osc_rate_amount,
                    "osc_depth_amount": osc_depth_amount,
                    "static_mode": static_mode,
                },
                str(preset_filename).strip(),
            )

        return (self._pack_audio(out_bct, sample_rate, audio_dict, torch_device),)

    def generate_modulation_envelopes(
        self,
        oscillate: str,
        base_rate: float,
        base_depth: float,
        osc_rate: float,
        osc_rate_amount: float,
        osc_depth_amount: float,
        duration: float,
        num_samples: int,
    ):
        if oscillate == "yes":
            t = np.linspace(0.0, duration, num_samples, endpoint=False, dtype=np.float32)
            mod_rate = base_rate + np.sin(2 * np.pi * osc_rate * t) * osc_rate_amount
            mod_depth = base_depth + np.cos(2 * np.pi * osc_rate * t) * osc_depth_amount
            mod_rate = np.clip(mod_rate, 0.01, 5.0).astype(np.float32, copy=False)
            mod_depth = np.clip(mod_depth, 0.0, 1.0).astype(np.float32, copy=False)
        else:
            mod_rate = np.full(num_samples, base_rate, dtype=np.float32)
            mod_depth = np.full(num_samples, base_depth, dtype=np.float32)

        return mod_rate, mod_depth

    def apply_flanger_blockwise(
        self,
        samples: np.ndarray,
        sample_rate: int,
        mod_rate: np.ndarray,
        mod_depth: np.ndarray,
        mix: float,
        feedback: float,
        centre_delay_ms: float,
        block_size: int,
    ) -> np.ndarray:
        """Pure-Numpy flanger with a modulated delay line.

        `samples` is expected to be (channels, samples).
        """
        samples = np.asarray(samples, dtype=np.float32)
        output = np.zeros_like(samples, dtype=np.float32)

        num_channels = int(samples.shape[0])
        num_samples = int(samples.shape[-1])

        max_delay_samples = max(2, int((20.0 / 1000.0) * sample_rate))
        centre_delay_samples = int((centre_delay_ms / 1000.0) * sample_rate)
        centre_delay_samples = int(np.clip(centre_delay_samples, 1, max_delay_samples - 1))

        delay_buffers = [np.zeros(max_delay_samples, dtype=np.float32) for _ in range(num_channels)]
        delay_indices = [0 for _ in range(num_channels)]

        prev_rate: Optional[float] = None
        prev_depth: Optional[float] = None
        smoothing_factor = 0.7

        for i in range(0, num_samples, int(block_size)):
            start = i
            end = min(i + int(block_size), num_samples)
            block = samples[:, start:end]
            block_length = int(block.shape[-1])
            if block_length == 0:
                continue

            target_rate = float(np.mean(mod_rate[start:end]))
            target_depth = float(np.mean(mod_depth[start:end]))

            if prev_rate is not None:
                block_rate = smoothing_factor * prev_rate + (1.0 - smoothing_factor) * target_rate
                block_depth = smoothing_factor * prev_depth + (1.0 - smoothing_factor) * target_depth
            else:
                block_rate = target_rate
                block_depth = target_depth

            prev_rate = block_rate
            prev_depth = block_depth

            block_rate = float(np.clip(block_rate, 0.01, 5.0))
            block_depth = float(np.clip(block_depth, 0.0, 1.0))

            # depth controls excursion around centre delay
            delay_excursion = block_depth * (max_delay_samples - centre_delay_samples) / 2.0

            for ch in range(num_channels):
                processed_block = np.zeros(block_length, dtype=np.float32)

                for sample_idx in range(block_length):
                    global_idx = start + sample_idx
                    lfo_phase = 2.0 * np.pi * block_rate * (global_idx / float(sample_rate))
                    lfo_value = float(np.sin(lfo_phase))

                    current_delay = centre_delay_samples + delay_excursion * lfo_value
                    current_delay = float(np.clip(current_delay, 1.0, max_delay_samples - 1.0))

                    delay_int = int(current_delay)
                    delay_frac = current_delay - delay_int

                    read_idx1 = (delay_indices[ch] - delay_int) % max_delay_samples
                    read_idx2 = (delay_indices[ch] - delay_int - 1) % max_delay_samples

                    delayed_sample = (1.0 - delay_frac) * delay_buffers[ch][read_idx1] + delay_frac * delay_buffers[ch][read_idx2]

                    input_sample = float(block[ch, sample_idx])

                    delay_input = input_sample + feedback * float(delayed_sample)
                    delay_input = float(np.clip(delay_input, -1.0, 1.0))

                    delay_buffers[ch][delay_indices[ch]] = delay_input
                    delay_indices[ch] = (delay_indices[ch] + 1) % max_delay_samples

                    processed_block[sample_idx] = (1.0 - mix) * input_sample + mix * float(delayed_sample)

                output[ch, start:end] = processed_block

        return output

    def save_preset_to_json(self, data: dict, filename: str):
        try:
            preset_dir = os.path.join(os.path.dirname(__file__), "presets")
            os.makedirs(preset_dir, exist_ok=True)

            data = dict(data)
            data["saved_at"] = datetime.now().isoformat()
            data["node_version"] = "1.0.0"

            filename = "".join(c for c in filename if c.isalnum() or c in (" ", "-", "_")).strip()
            if not filename:
                filename = "flanger_preset"

            path = os.path.join(preset_dir, f"{filename}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            # keep node execution robust
            return
