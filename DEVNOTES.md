# DEVNOTES — ComfyAudio Flanger
> Carry this file into every future session. It is the handoff document.

---

## Current Status: CODE COMPLETE — AWAITING FIRST TEST

The node had a critical SyntaxError that prevented it from loading in ComfyUI at all.
Session 2 fixed the syntax error, cleaned up the DSP, and bumped version to 1.1.0.

---

## What This Node Does

A sine-LFO flanger effect. Signal chain:
1. Circular delay buffer (max 20 ms)
2. LFO modulates read position (rate + depth control sweep speed/width)
3. Delayed signal mixed with dry via feedback loop
4. `static_mode = on` → depth forced to 0 (fixed delay, comb-filter tone, no sweep)
5. Preset save to `ComfyAudioFlanger/presets/` in ComfyUI output dir

---

## What Changed (Session 2 — May 2026)

| File | Change |
|---|---|
| `ComfyAudioFlanger.py` | **Fixed SyntaxError** in `process()` — required params `static_mode`, `save_preset`, `preset_filename` were positioned after legacy params that had default values, making the file unparseable by Python. Moved legacy params to end of signature. Renamed `apply_flanger_blockwise` → `_apply_flanger`, removed the unnecessary outer block loop (block smoothing was a no-op since rate/depth are constant scalars). LFO now pre-computed as a full numpy array (vectorized) before the feedback loop. Per-sample feedback loop uses Python `min/max` instead of `np.clip` for scalar speed. Renamed `save_preset_to_json` → `_save_preset`. Bumped version to 1.1.0. Added `RETURN_NAMES`. |
| `__init__.py` | Added `ComfyFlanger_` key prefix, restored emoji display name. |
| `requirements.txt` | Created. |
| `DEVNOTES.md` | Created this file. |

---

## DSP Implementation

```
[input] → delay_buffer → [delayed_sample]
                              ↑
                         LFO modulates read position
                              ↓
[output] = (1 - mix) * input + mix * delayed_sample
delay_buffer[write] = clip(input + feedback * delayed_sample, -1, 1)
```

- **LFO**: `sin(2π × rate × t)` — pre-computed for all samples vectorized
- **Delay excursion**: `depth × (max_delay - centre_delay) / 2`
- **Feedback**: clamped ±0.95, written into delay buffer before advancing write pointer
- **Static mode**: sets `depth = 0.0`, LFO has no effect, fixed comb-filter delay

The feedback loop (`buf[w] = clip(x + fb * delayed)`) has a data dependency on the previous write and cannot be vectorized. Everything else (LFO, delay indexing) is pre-computed.

---

## What Still Needs Doing

### Priority 1 — Test

- [ ] **Smoke test** — confirm node loads in ComfyUI with no import errors
- [ ] **Test static_mode off** — connect audio, verify flanging sweep is audible
- [ ] **Test static_mode on** — verify fixed comb-filter tone with no sweep
- [ ] **Test save_preset** — verify JSON appears in ComfyUI output dir
- [ ] **Test feedback extremes** — try feedback=0.9 and feedback=-0.9

### Priority 2 — Performance

- [ ] **Vectorize the feedback loop** — the per-sample Python loop is the bottleneck for long audio (~2-5s for 30s mono at 44.1kHz). Options: numba JIT, Cython, or a scipy-based approximation (loses some accuracy).
- [ ] **Add load_preset input** — currently presets can be saved but not loaded back into the node from a file picker.

### Priority 3 — Polish

- [ ] **Add `display: "slider"` to `rate` and `feedback`** — currently only depth/mix/centre_delay have sliders.
- [ ] **Update preset `node_version`** — bump from `"1.0.2"` in the example preset to `"1.1.0"`.

---

## Known Risks / Watch Out For

- **The SyntaxError bug** was critical — the node never loaded before this fix. Any workflow JSON referencing the old key `AudioFlangerWithOscillation` will not find the node (new key is `ComfyFlanger_AudioFlanger`). Update workflow JSON if needed.
- **Performance on long audio** — the per-sample Python feedback loop runs ~1.3M iterations per channel for 30s at 44.1kHz. Expect 2–5s processing time for long clips. This is acceptable for a post-processing step but noticeable.
- **Preset save fallback** — if `folder_paths` isn't importable (e.g. running outside ComfyUI), presets save to `<pack>/presets/`. The path is printed to console on save.

---

## Node Key Names

| Key (in workflow JSON `type` field) | Display name |
|---|---|
| `ComfyFlanger_AudioFlanger` | 🌀 Flanger (Static) 🌀 |

---

## Session Log

| Date | What happened |
|---|---|
| ~4 months ago | Initial build. Had SyntaxError in process() — never loaded in ComfyUI. |
| 2026-05-18 | Fixed SyntaxError, cleaned up DSP (vectorized LFO, removed block loop), prefixed key, added DEVNOTES. |
