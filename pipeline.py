"""
Shorts Intelligence Analyzer — Processing Pipeline
====================================================
All analysis steps run sequentially, sending progress
messages to a queue for real-time SSE streaming.
"""

import os
import re
import time
import json
import shutil
import tempfile
import subprocess
from datetime import datetime

from utils import sanitize_filename, format_timestamp, make_logger, resize_image, ensure_dir


def run_full_pipeline(url, api_key, message_queue, output_dir):
    """
    Main entry point. Runs all 9 analysis steps in sequence.
    Sends progress via message_queue and saves results to output_dir.
    """
    start_time = time.time()
    log = make_logger(message_queue, start_time)

    # Temp working directory (cleaned up at end)
    work_dir = tempfile.mkdtemp(prefix="shorts_")
    frames_dir = ensure_dir(os.path.join(work_dir, "frames"))

    try:
        # ── Step 1: Download ──
        log("Downloading video...")
        metadata, video_path = step_download(url, work_dir, log)
        duration = metadata.get("duration_seconds", 0) or 0

        # ── Step 2: Transcribe ──
        log("Loading Whisper model (first run may download ~150 MB)...")
        transcript = step_transcribe(video_path, log)

        # ── Step 3: Extract frames ──
        log("Extracting frames from video...")
        frame_paths, frame_timestamps = step_extract_frames(video_path, frames_dir, log)

        # ── Step 4: Detect cuts ──
        log("Detecting scene cuts...")
        cuts = step_detect_cuts(video_path, duration, log)

        # ── Step 5: Audio energy ──
        log("Analyzing audio energy...")
        audio = step_audio_energy(video_path, log)

        # ── Step 6: OCR ──
        log(f"Running OCR on {len(frame_paths)} frames...")
        ocr = step_ocr(frame_paths, frame_timestamps, log)

        # ── Step 7: Claude Vision (requires valid API key) ──
        if api_key:
            from vision import validate_key
            log("Validating API key...")
            if validate_key(api_key):
                key_indices = _select_key_frames(frame_timestamps, cuts, audio, duration)
                log(f"Sending {len(key_indices)} key frames to Claude Vision...")
                vision = step_vision(frame_paths, frame_timestamps, key_indices, api_key, log)
            else:
                log("Invalid API key — skipping Vision analysis")
                vision = {"key_frames_analyzed": 0, "frame_descriptions": []}
        else:
            log("Skipping Claude Vision (no API key provided)")
            vision = {"key_frames_analyzed": 0, "frame_descriptions": []}

        # ── Step 8: Narrative structure ──
        log("Mapping narrative structure...")
        narrative = step_narrative(transcript, audio, cuts, ocr, vision, duration, log)

        # ── Step 9: Creative summary ──
        log("Generating creative summary...")
        creative_summary = step_creative_summary(narrative, cuts, ocr, audio, transcript, log)

        # ── Build output ──
        processing_time = round(time.time() - start_time, 1)

        output = {
            "metadata": metadata,
            "transcript": transcript,
            "cuts": cuts,
            "audio": audio,
            "ocr": ocr,
            "vision": vision,
            "narrative": narrative,
            "creative_summary": creative_summary,
            "analysis_metadata": {
                "analyzed_at": datetime.now().isoformat(),
                "whisper_model": "base",
                "frames_extracted": len(frame_paths),
                "frames_sent_to_vision": vision.get("key_frames_analyzed", 0),
                "processing_time_seconds": processing_time,
            },
        }

        # Save JSON
        video_id = metadata.get("video_id", "unknown")
        safe_title = sanitize_filename(metadata.get("title", "untitled"))
        json_filename = f"{video_id}_{safe_title}.json"
        json_path = os.path.join(output_dir, json_filename)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)

        # Save TXT summary
        txt_filename = f"{video_id}_summary.txt"
        txt_path = os.path.join(output_dir, txt_filename)
        _write_summary_txt(output, txt_path)

        log(f"Analysis complete! Processed in {processing_time}s")

        message_queue.put({
            "type": "done",
            "result": {
                "json_file": json_filename,
                "txt_file": txt_filename,
                "stats": {
                    "cuts_detected": cuts.get("total_cuts", 0),
                    "words_transcribed": transcript.get("word_count", 0),
                    "frames_analyzed": vision.get("key_frames_analyzed", 0),
                    "processing_time": processing_time,
                },
            },
        })

    finally:
        try:
            shutil.rmtree(work_dir)
        except Exception:
            pass


# ═══════════════════════════════════════════
# Step 1 — Download video + metadata
# ═══════════════════════════════════════════

def step_download(url, work_dir, log):
    import yt_dlp

    ydl_opts = {
        "format": "best",
        "outtmpl": os.path.join(work_dir, "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "extractor_args": {"youtube": {"player_client": ["android"]}},
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

    video_id = info.get("id", "unknown")

    # Find the downloaded file
    video_path = os.path.join(work_dir, f"{video_id}.mp4")
    if not os.path.exists(video_path):
        for fname in os.listdir(work_dir):
            if fname.startswith(video_id) and fname.endswith((".mp4", ".mkv", ".webm")):
                video_path = os.path.join(work_dir, fname)
                break

    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Downloaded video not found in {work_dir}")

    title = info.get("title", "Unknown")
    log(f"Downloaded: {title}")

    description = info.get("description", "") or ""
    hashtags = re.findall(r"#\w+", description)

    metadata = {
        "title": title,
        "video_id": video_id,
        "url": info.get("webpage_url", url),
        "channel": info.get("uploader", info.get("channel", "")),
        "channel_url": info.get("uploader_url", info.get("channel_url", "")),
        "upload_date": info.get("upload_date", ""),
        "duration_seconds": info.get("duration", 0) or 0,
        "view_count": info.get("view_count", 0) or 0,
        "like_count": info.get("like_count", 0) or 0,
        "comment_count": info.get("comment_count", 0) or 0,
        "description": description,
        "tags": info.get("tags", []) or [],
        "hashtags": hashtags,
        "thumbnail_url": info.get("thumbnail", ""),
    }

    return metadata, video_path


# ═══════════════════════════════════════════
# Step 2 — Transcribe audio with Whisper
# ═══════════════════════════════════════════

def step_transcribe(video_path, log):
    try:
        import whisper

        model = whisper.load_model("base")
        log("Transcribing audio with Whisper...")
        result = model.transcribe(video_path)

        segments = []
        for seg in result.get("segments", []):
            segments.append({
                "start": round(seg["start"], 2),
                "end": round(seg["end"], 2),
                "text": seg["text"].strip(),
            })

        full_text = result.get("text", "").strip()
        word_count = len(full_text.split()) if full_text else 0
        language = result.get("language", "unknown")

        # Pace: words per second
        last_end = segments[-1]["end"] if segments else 0
        wps = round(word_count / last_end, 2) if last_end > 0 else 0.0

        # Silence gaps > 0.5 s
        silence_gaps = []
        for i in range(1, len(segments)):
            gap = segments[i]["start"] - segments[i - 1]["end"]
            if gap > 0.5:
                silence_gaps.append({
                    "start": round(segments[i - 1]["end"], 2),
                    "end": round(segments[i]["start"], 2),
                    "duration": round(gap, 2),
                })

        log(f"Transcribed {word_count} words ({language})")

        return {
            "language": language,
            "full_text": full_text,
            "segments": segments,
            "word_count": word_count,
            "words_per_second": wps,
            "silence_gaps": silence_gaps,
        }

    except Exception as e:
        log(f"Whisper transcription failed: {e}")
        return {
            "language": "unknown",
            "full_text": "",
            "segments": [],
            "word_count": 0,
            "words_per_second": 0.0,
            "silence_gaps": [],
        }


# ═══════════════════════════════════════════
# Step 3 — Extract frames
# ═══════════════════════════════════════════

def step_extract_frames(video_path, frames_dir, log):
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", "fps=1",
        "-q:v", "2",
        os.path.join(frames_dir, "frame_%04d.jpg"),
        "-y", "-loglevel", "quiet",
    ]
    subprocess.run(cmd, capture_output=True, check=True)

    frame_files = sorted(
        f for f in os.listdir(frames_dir)
        if f.startswith("frame_") and f.endswith(".jpg")
    )

    frame_paths = []
    frame_timestamps = []

    for i, fname in enumerate(frame_files):
        path = os.path.join(frames_dir, fname)
        resize_image(path, max_width=768)
        frame_paths.append(path)
        frame_timestamps.append(float(i))  # 1 fps → frame i = second i

    log(f"Extracted {len(frame_paths)} frames")
    return frame_paths, frame_timestamps


# ═══════════════════════════════════════════
# Step 4 — Detect scene cuts
# ═══════════════════════════════════════════

def step_detect_cuts(video_path, duration, log):
    try:
        from scenedetect import detect, ContentDetector

        scene_list = detect(video_path, ContentDetector(threshold=27.0))

        cut_timestamps = []
        for i, (start, _end) in enumerate(scene_list):
            if i > 0:
                cut_timestamps.append(round(start.get_seconds(), 2))

        total_cuts = len(cut_timestamps)
        cps = round(total_cuts / duration, 2) if duration > 0 else 0.0

        # Cuts per 5-second interval
        cuts_per_5s = {}
        if duration > 0:
            for interval_start in range(0, int(duration) + 1, 5):
                interval_end = interval_start + 5
                key = f"{interval_start}s-{interval_end}s"
                count = sum(1 for t in cut_timestamps if interval_start <= t < interval_end)
                cuts_per_5s[key] = count

        log(f"Detected {total_cuts} scene cuts")

        return {
            "total_cuts": total_cuts,
            "cut_timestamps": cut_timestamps,
            "cuts_per_second": cps,
            "cuts_per_5s_interval": cuts_per_5s,
        }

    except Exception as e:
        log(f"Scene detection failed: {e}")
        return {
            "total_cuts": 0,
            "cut_timestamps": [],
            "cuts_per_second": 0.0,
            "cuts_per_5s_interval": {},
        }


# ═══════════════════════════════════════════
# Step 5 — Audio energy analysis
# ═══════════════════════════════════════════

def step_audio_energy(video_path, log):
    try:
        import librosa
        import numpy as np

        y, sr = librosa.load(video_path, sr=22050, mono=True)

        # RMS energy at 0.5 s intervals
        hop_length = int(sr * 0.5)
        rms = librosa.feature.rms(y=y, hop_length=hop_length)[0]

        rms_max = float(rms.max()) if rms.max() > 0 else 1.0
        rms_norm = rms / rms_max

        energy_timeline = [
            {"timestamp": round(i * 0.5, 1), "energy": round(float(v), 3)}
            for i, v in enumerate(rms_norm)
        ]

        avg_energy = round(float(np.mean(rms_norm)), 3)
        peak_idx = int(np.argmax(rms))
        peak_ts = round(peak_idx * 0.5, 1)

        # Energy spikes (> 1.8× average)
        mean_rms = float(np.mean(rms))
        spikes = []
        for i, val in enumerate(rms):
            if float(val) > mean_rms * 1.8 and i > 0:
                spikes.append({
                    "timestamp": round(i * 0.5, 1),
                    "magnitude": round(float(val) / mean_rms, 2),
                })

        # Music detection via spectral flatness
        spectral_flatness = librosa.feature.spectral_flatness(y=y)[0]
        avg_flatness = float(np.mean(spectral_flatness))
        music_detected = avg_flatness < 0.1

        # Speech vs music ratio (heuristic via zero-crossing rate)
        zcr = librosa.feature.zero_crossing_rate(y)[0]
        speech_frames = int(np.sum(zcr > np.median(zcr)))
        total_frames = len(zcr)
        speech_pct = int(round(speech_frames / total_frames * 100)) if total_frames > 0 else 50

        log(f"Audio: avg energy {avg_energy}, peak at {peak_ts}s, music={'yes' if music_detected else 'no'}")

        return {
            "energy_timeline": energy_timeline,
            "average_energy": avg_energy,
            "peak_energy_timestamp": peak_ts,
            "music_detected": music_detected,
            "speech_music_ratio": f"{speech_pct}% speech / {100 - speech_pct}% music",
            "energy_spikes": spikes,
        }

    except Exception as e:
        log(f"Audio analysis failed: {e}")
        return {
            "energy_timeline": [],
            "average_energy": 0.0,
            "peak_energy_timestamp": 0.0,
            "music_detected": False,
            "speech_music_ratio": "unknown",
            "energy_spikes": [],
        }


# ═══════════════════════════════════════════
# Step 6 — OCR on frames
# ═══════════════════════════════════════════

def step_ocr(frame_paths, frame_timestamps, log):
    try:
        import easyocr

        # Use GPU if available
        try:
            import torch
            use_gpu = torch.cuda.is_available()
        except Exception:
            use_gpu = False

        reader = easyocr.Reader(["en"], gpu=use_gpu, verbose=False)

        text_timeline = []
        all_unique_text = set()
        prev_texts = set()

        for path, ts in zip(frame_paths, frame_timestamps):
            try:
                detections = reader.readtext(path)
                frame_texts = []
                current_texts = set()

                for _bbox, text, confidence in detections:
                    if confidence > 0.4:
                        frame_texts.append({
                            "text": text,
                            "confidence": round(float(confidence), 2),
                        })
                        current_texts.add(text)
                        all_unique_text.add(text)

                # Only record when text changes between frames (dedup)
                if current_texts != prev_texts and frame_texts:
                    text_timeline.append({
                        "timestamp": ts,
                        "texts": frame_texts,
                    })

                prev_texts = current_texts
            except Exception:
                continue

        log(f"OCR found {len(all_unique_text)} unique text elements")

        return {
            "text_timeline": text_timeline,
            "all_unique_text": sorted(all_unique_text),
        }

    except Exception as e:
        log(f"OCR failed: {e}")
        return {
            "text_timeline": [],
            "all_unique_text": [],
        }


# ═══════════════════════════════════════════
# Step 7 — Claude Vision analysis
# ═══════════════════════════════════════════

def _select_key_frames(frame_timestamps, cuts, audio, duration):
    """Pick frames to send to Claude Vision: hook, cuts, peak energy, last."""
    if not frame_timestamps:
        return []

    indices = set()

    # First frame (hook)
    indices.add(0)

    # Frame at each cut
    for cut_time in cuts.get("cut_timestamps", []):
        closest = min(range(len(frame_timestamps)),
                      key=lambda i: abs(frame_timestamps[i] - cut_time))
        indices.add(closest)

    # Frame at peak energy
    peak_time = audio.get("peak_energy_timestamp", 0)
    closest = min(range(len(frame_timestamps)),
                  key=lambda i: abs(frame_timestamps[i] - peak_time))
    indices.add(closest)

    # Last frame
    indices.add(len(frame_timestamps) - 1)

    # Cap at 10 to limit API costs
    sorted_idx = sorted(indices)
    if len(sorted_idx) > 10:
        step = len(sorted_idx) / 10
        sorted_idx = sorted(set(sorted_idx[int(i * step)] for i in range(10)))

    return sorted_idx


def step_vision(frame_paths, frame_timestamps, key_indices, api_key, log):
    from vision import analyze_frame

    frame_descriptions = []

    for idx in key_indices:
        if idx >= len(frame_paths):
            continue

        path = frame_paths[idx]
        ts = frame_timestamps[idx]

        if idx == 0:
            ftype = "hook"
        elif idx == len(frame_paths) - 1:
            ftype = "ending"
        else:
            ftype = "key_moment"

        try:
            description = analyze_frame(path, api_key, ftype)
            frame_descriptions.append({
                "timestamp": ts,
                "frame_type": ftype,
                "description": description,
            })
            log(f"Vision: analyzed frame at {ts}s ({ftype})")
        except Exception as e:
            err = str(e).lower()
            if "authentication" in err or "api key" in err or "invalid x-api-key" in err:
                log("Claude Vision error — invalid API key. Skipping remaining frames.")
                break
            log(f"Vision: skipped frame at {ts}s — {e}")

    return {
        "key_frames_analyzed": len(frame_descriptions),
        "frame_descriptions": frame_descriptions,
    }


# ═══════════════════════════════════════════
# Step 8 — Narrative structure
# ═══════════════════════════════════════════

def step_narrative(transcript, audio, cuts, ocr, vision, duration, log):
    if duration <= 0:
        return {"hook": {}, "setup": {}, "value_build": {}, "payoff": {}}

    windows = {
        "hook":        (0, min(2, duration)),
        "setup":       (min(2, duration), duration * 0.4),
        "value_build": (duration * 0.4, duration * 0.8),
        "payoff":      (duration * 0.8, duration),
    }

    narrative = {}
    for name, (start, end) in windows.items():
        # Spoken text
        window_text = " ".join(
            seg["text"] for seg in transcript.get("segments", [])
            if seg["start"] >= start and seg["end"] <= end
        ).strip()

        # Average energy
        energies = [
            e["energy"] for e in audio.get("energy_timeline", [])
            if start <= e["timestamp"] < end
        ]
        avg_e = round(sum(energies) / len(energies), 3) if energies else 0.0

        # Cut count
        n_cuts = sum(1 for t in cuts.get("cut_timestamps", []) if start <= t < end)

        # On-screen text
        w_ocr = [
            entry["texts"] for entry in ocr.get("text_timeline", [])
            if start <= entry["timestamp"] < end
        ]

        # Vision description
        w_vis = [
            fd["description"] for fd in vision.get("frame_descriptions", [])
            if start <= fd["timestamp"] < end
        ]

        narrative[name] = {
            "time_range": f"{round(start, 1)}s - {round(end, 1)}s",
            "text_spoken": window_text,
            "average_energy": avg_e,
            "cuts": n_cuts,
            "on_screen_text": w_ocr,
            "visual_description": w_vis[0] if w_vis else "",
        }

    log("Narrative structure mapped")
    return narrative


# ═══════════════════════════════════════════
# Step 9 — Creative pattern summary
# ═══════════════════════════════════════════

def step_creative_summary(narrative, cuts, ocr, audio, transcript, log):
    # Hook type
    hook_text = narrative.get("hook", {}).get("text_spoken", "").lower()
    if "?" in hook_text:
        hook_type = "question"
    elif narrative.get("hook", {}).get("average_energy", 0) > 0.7:
        hook_type = "visual_shock"
    elif any(w in hook_text for w in ["i ", "my ", "me "]):
        hook_type = "character_intro"
    elif hook_text:
        hook_type = "statement"
    else:
        hook_type = "visual_shock"

    # Pacing (cuts in first 5 s)
    first_5s_cuts = sum(1 for t in cuts.get("cut_timestamps", []) if t < 5)
    if first_5s_cuts >= 3:
        pacing = "fast"
    elif first_5s_cuts >= 1:
        pacing = "medium"
    else:
        pacing = "slow"

    # Caption style
    all_text = ocr.get("all_unique_text", [])
    if not all_text:
        caption_style = "none"
    elif len(all_text) > 5:
        caption_style = "bouncing"
    else:
        caption_style = "static"

    # Emotional tone
    avg_energy = audio.get("average_energy", 0.5)
    if avg_energy > 0.7:
        emotional_tone = "high-energy / exciting"
    elif avg_energy > 0.4:
        emotional_tone = "moderate / engaging"
    else:
        emotional_tone = "calm / informational"

    # Narrative pattern
    full_text_lower = transcript.get("full_text", "").lower()
    total_cuts = cuts.get("total_cuts", 0)
    has_hook = bool(narrative.get("hook", {}).get("text_spoken"))
    has_payoff = bool(narrative.get("payoff", {}).get("text_spoken"))

    if total_cuts < 3 and transcript.get("word_count", 0) < 20:
        narrative_pattern = "reaction-only"
    elif any(w in full_text_lower for w in ["step", "first", "how to", "tutorial"]):
        narrative_pattern = "tutorial"
    elif has_hook and has_payoff:
        narrative_pattern = "Hook → Setup → Payoff"
    else:
        narrative_pattern = "story"

    # Production effort
    if total_cuts > 10 and len(all_text) > 3:
        production_effort = "high"
    elif total_cuts > 3 or len(all_text) > 1:
        production_effort = "medium"
    else:
        production_effort = "low"

    summary = {
        "hook_type": hook_type,
        "pacing": pacing,
        "caption_style": caption_style,
        "emotional_tone": emotional_tone,
        "narrative_pattern": narrative_pattern,
        "production_effort": production_effort,
    }

    log("Creative summary generated")
    return summary


# ═══════════════════════════════════════════
# TXT summary writer
# ═══════════════════════════════════════════

def _write_summary_txt(output, path):
    meta = output.get("metadata", {})
    cs = output.get("creative_summary", {})
    am = output.get("analysis_metadata", {})

    lines = [
        "=" * 60,
        "SHORTS INTELLIGENCE ANALYZER — SUMMARY",
        "=" * 60,
        "",
        f"Title:       {meta.get('title', 'N/A')}",
        f"Channel:     {meta.get('channel', 'N/A')}",
        f"URL:         {meta.get('url', 'N/A')}",
        f"Duration:    {meta.get('duration_seconds', 0)}s",
        f"Views:       {meta.get('view_count', 0):,}",
        f"Likes:       {meta.get('like_count', 0):,}",
        f"Comments:    {meta.get('comment_count', 0):,}",
        f"Uploaded:    {meta.get('upload_date', 'N/A')}",
        "",
        "-" * 60,
        "CREATIVE ANALYSIS",
        "-" * 60,
        "",
        f"Hook Type:         {cs.get('hook_type', 'N/A')}",
        f"Pacing:            {cs.get('pacing', 'N/A')}",
        f"Caption Style:     {cs.get('caption_style', 'N/A')}",
        f"Emotional Tone:    {cs.get('emotional_tone', 'N/A')}",
        f"Narrative Pattern: {cs.get('narrative_pattern', 'N/A')}",
        f"Production Effort: {cs.get('production_effort', 'N/A')}",
        "",
        "-" * 60,
        "PROCESSING INFO",
        "-" * 60,
        "",
        f"Analyzed At:         {am.get('analyzed_at', 'N/A')}",
        f"Whisper Model:       {am.get('whisper_model', 'N/A')}",
        f"Frames Extracted:    {am.get('frames_extracted', 0)}",
        f"Frames → Vision:     {am.get('frames_sent_to_vision', 0)}",
        f"Processing Time:     {am.get('processing_time_seconds', 0)}s",
        "",
        "=" * 60,
    ]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
