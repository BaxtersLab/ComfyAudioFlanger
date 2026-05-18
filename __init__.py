from .ComfyAudioFlanger import AudioFlangerWithOscillation

NODE_CLASS_MAPPINGS = {
    "ComfyFlanger_AudioFlanger": AudioFlangerWithOscillation,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ComfyFlanger_AudioFlanger": "🌀 Flanger (Static) 🌀",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
