# 🌀 ComfyAudio Flanger

A clean, musical flanger effect node for ComfyUI with static mode and preset management.

## Features

### Core Flanger Parameters
- **Rate** (0.01 - 5.0 Hz): Controls the speed of the LFO (Low Frequency Oscillator) that modulates the delay
- **Depth** (0.0 - 1.0): Controls the intensity of the delay modulation
- **Mix** (0.0 - 1.0): Blends between dry (original) and wet (flanged) signals
- **Feedback** (-0.95 - 0.95): Amount of processed signal fed back into the delay line
  - Positive values create classic flanger "jet" sweeps
  - Negative values produce more metallic, hollow tones
- **Centre Delay** (0.0 - 20.0 ms): Base delay time around which the modulation occurs

### 🎚 Static Mode
- **Static Mode** (on/off): When enabled, uses a fixed delay (no LFO sweep)
- Useful for comb-filter style tones without movement

### 💾 Preset Management
- **Save Preset** (yes/no): Save current settings to a JSON file
- **Preset Filename**: Custom name for your preset
- Presets include all parameters plus metadata (timestamp, version)
- Saved to `output/ComfyAudioFlanger/presets/` (falls back to the node's `presets/` folder if ComfyUI paths aren't available)

## Technical Details

### DSP Implementation
- Custom delay line implementation with linear interpolation for smooth modulation
- Block-wise processing (1024 samples) with parameter smoothing to prevent clicks/pops
- 70% smoothing factor between blocks for seamless parameter transitions
- Feedback limiting to prevent runaway amplification
- Sine LFO modulation (static mode uses a fixed delay)

### Audio Processing
- Supports mono and stereo audio (processes each channel independently)
- Float32 precision throughout the signal chain
- Sample rate independent (works with any sample rate)
- Clean handling of edge cases (empty audio, parameter clipping)

### Performance Optimizations
- Efficient circular buffer implementation for delay lines
- Block-wise processing reduces per-sample overhead
- NumPy-based operations for vectorized performance

## Usage Examples

### Classic Flanger
- Rate: 0.5 Hz
- Depth: 0.7
- Mix: 0.5
- Feedback: 0.2
- Centre Delay: 7 ms

### Jet Flanger
- Rate: 0.8 Hz
- Depth: 0.9
- Mix: 0.6
- Feedback: 0.6
- Centre Delay: 5 ms

### Through-Zero Flanger
- Rate: 0.3 Hz
- Depth: 1.0
- Mix: 0.7
- Feedback: -0.4 (negative for through-zero effect)
- Centre Delay: 3 ms

## Dependencies
- NumPy

Torch is used only if ComfyUI provides audio as tensors.

## Installation
Place the `ComfyAudioFlanger` folder in your ComfyUI `custom_nodes` directory and restart ComfyUI.

## Node Information
- **Category**: audio/effects
- **Input**: AUDIO
- **Output**: AUDIO
- **Display Name**: 🌀 Flanger (Static) 🌀
- **Color**: Light Blue (#ADD8E6)

## Version
1.0.2
