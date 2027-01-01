#!/usr/bin/env python3
"""
TokenProxy Reels / Shorts Pipeline (Python 3.11+ stdlib + ffmpeg).

Generates a complete 24-second 9:16 vertical video via a single TokenProxy API key:
  1. Script & 3-scene storyboard (deepseek/deepseek-v4-flash)
  2. 3 vertical 9:16 starting keyframes in parallel (google/nano-banana-3)
  3. 3x 8s Image-to-Video clips in parallel (google/veo-3.1-lite or veo-3.1-lite-relaxed)
  4. Russian voiceover MP3 (elevenlabs/multilingual-v2 or openai/gpt-4o-mini-tts)
  5. Final MP4 assembly via local ffmpeg

Docs: https://tokenproxy.ru/docs/media-api
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("TOKENPROXY_BASE_URL", "https://tokenproxy.ru/api/v1").rstrip("/")


def api_request(
    path: str,
    api_key: str,
    payload: dict | None = None,
    timeout: int = 120,
) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "tokenproxy-reels-pipeline/1.0",
        },
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} on {path}: {err_body}") from exc


def generate_storyboard(topic: str, api_key: str, llm_model: str) -> dict:
    system_prompt = (
        "Ты режиссёр вертикальных роликов 9:16 (24 секунды, ровно 3 сцены по 8 секунд). "
        "Верни строго валидный JSON без markdown-обёртки в формате:\n"
        '{"voiceover": "текст диктора на русском на 20-24 секунды (45-60 слов)", '
        '"scenes": ['
        '{"image_prompt": "детальный визуальный промпт первого кадра 9:16 на английском", '
        '"motion_prompt": "плавное движение камеры и действие в кадре на английском"}]}'
    )
    raw = api_request(
        "/chat/completions",
        api_key,
        {
            "model": llm_model,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Тема ролика: {topic}"},
            ],
        },
    )
    content = json.loads(raw)["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    scenes = parsed.get("scenes", [])
    if len(scenes) < 3 or not parsed.get("voiceover"):
        raise ValueError(f"Unexpected storyboard JSON: {parsed}")
    return {"voiceover": str(parsed["voiceover"]).strip(), "scenes": scenes[:3]}


def run_async_media(
    model: str,
    input_payload: dict,
    api_key: str,
    poll_interval: float = 5.0,
    max_polls: int = 120,
) -> str:
    created = json.loads(api_request("/media", api_key, {"model": model, "input": input_payload}))
    job_id = created["id"]
    if created.get("status") == "completed" and created.get("result_urls"):
        return created["result_urls"][0]

    for _ in range(max_polls):
        time.sleep(poll_interval)
        state = json.loads(api_request(f"/media/{job_id}", api_key))
        status = state.get("status")
        if status == "completed" and state.get("result_urls"):
            return state["result_urls"][0]
        if status == "failed":
            raise RuntimeError(f"Media job {job_id} ({model}) failed: {state.get('error')}")
    raise TimeoutError(f"Timed out waiting for media job {job_id} ({model})")


def download_file(url: str, dest: Path) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "tokenproxy-reels-pipeline/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read())
    return dest


def synthesize_voiceover(
    text: str,
    out_path: Path,
    api_key: str,
    tts_model: str,
    voice: str,
) -> Path:
    audio_bytes = api_request(
        "/audio/speech",
        api_key,
        {
            "model": tts_model,
            "input": text,
            "voice": voice,
            "response_format": "mp3",
        },
        timeout=90,
    )
    out_path.write_bytes(audio_bytes)
    return out_path


def assemble_final_mp4(clip_paths: list[Path], voice_path: Path, out_mp4: Path) -> None:
    concat_list = out_mp4.parent / "clips.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in clip_paths) + "\n",
        encoding="utf-8",
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-i",
        str(voice_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a 24s 9:16 vertical Reel via TokenProxy API")
    parser.add_argument("--topic", required=True, help="Тема ролика на русском")
    parser.add_argument("--out-dir", default="output", help="Папка для сохранения артефактов")
    parser.add_argument("--llm-model", default="deepseek/deepseek-v4-flash")
    parser.add_argument("--image-model", default="google/nano-banana-3")
    parser.add_argument("--video-model", default="google/veo-3.1-lite")
    parser.add_argument("--tts-model", default="elevenlabs/multilingual-v2")
    parser.add_argument("--voice", default="adam", help="Голос TTS (adam/rachel/sarah или alloy/nova)")
    parser.add_argument("--duration", type=int, choices=[4, 6, 8], default=8)
    args = parser.parse_args()

    api_key = os.environ.get("TOKENPROXY_API_KEY", "").strip()
    if not api_key:
        print("Error: set TOKENPROXY_API_KEY environment variable (https://tokenproxy.ru)", file=sys.stderr)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Generating 3-scene storyboard via {args.llm_model}...")
    board = generate_storyboard(args.topic, api_key, args.llm_model)
    (out_dir / "storyboard.json").write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"      Voiceover: {board['voiceover']}")

    print(f"[2/5] Generating 3 keyframes (9:16) via {args.image_model} in parallel...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        img_futures = [
            pool.submit(
                run_async_media,
                args.image_model,
                {"prompt": scene["image_prompt"], "aspect_ratio": "9:16"},
                api_key,
                3.0,
            )
            for scene in board["scenes"]
        ]
        frame_urls = [f.result() for f in img_futures]

    print(f"[3/5] Animating 3 clips ({args.duration}s each) via {args.video_model} + voiceover via {args.tts_model}...")
    voice_path = out_dir / "voiceover.mp3"
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        tts_future = pool.submit(
            synthesize_voiceover,
            board["voiceover"],
            voice_path,
            api_key,
            args.tts_model,
            args.voice,
        )
        vid_futures = [
            pool.submit(
                run_async_media,
                args.video_model,
                {
                    "prompt": scene["motion_prompt"],
                    "duration": args.duration,
                    "aspect_ratio": "9:16",
                    "start_frame_url": frame_url,
                },
                api_key,
                6.0,
            )
            for scene, frame_url in zip(board["scenes"], frame_urls)
        ]
        tts_future.result()
        video_urls = [f.result() for f in vid_futures]

    print("[4/5] Downloading generated clips...")
    clip_paths: list[Path] = []
    for idx, url in enumerate(video_urls, start=1):
        clip_path = out_dir / f"scene_{idx}.mp4"
        download_file(url, clip_path)
        clip_paths.append(clip_path)

    final_mp4 = out_dir / "final_reel.mp4"
    print(f"[5/5] Assembling {final_mp4} via ffmpeg...")
    assemble_final_mp4(clip_paths, voice_path, final_mp4)
    print(f"Done! Final 9:16 Reel saved to {final_mp4.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
