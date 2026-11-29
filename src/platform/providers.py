"""
src/platform/providers.py - Provider-Abstracted AI & Media Adapter Layer
Integrates Google Gemini, Imagen, Veo, ElevenLabs, and HeyGen via REST when keys exist,
with high-fidelity local Pillow/OpenCV rendering fallback for sandbox & offline execution.
"""

from __future__ import annotations
import base64
import json
import os
import shutil
import subprocess
import textwrap
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MEDIA_DIR = PROJECT_ROOT / "data" / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def get_provider_status() -> Dict[str, Any]:
    return {
        "gemini": bool(os.environ.get("GEMINI_API_KEY")),
        "veo_imagen": bool(os.environ.get("GEMINI_API_KEY")),
        "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
        "heygen": bool(os.environ.get("HEYGEN_API_KEY")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "meta_ads": bool(os.environ.get("META_ADS_ACCESS_TOKEN")),
        "instagram": bool(os.environ.get("INSTAGRAM_ACCESS_TOKEN") or os.environ.get("META_ADS_ACCESS_TOKEN")),
        "google_ads": bool(os.environ.get("GOOGLE_ADS_DEVELOPER_TOKEN")),
        "apollo": bool(os.environ.get("APOLLO_API_KEY")),
        "resend": bool(os.environ.get("RESEND_API_KEY")),
        "smtp_email": bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USERNAME")),
        "lob": bool(os.environ.get("LOB_API_KEY")),
        "stripe": bool(os.environ.get("STRIPE_SECRET_KEY")),
    }


class GeminiProvider:
    """Google Gemini REST client with automatic deterministic fallback."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    @classmethod
    def is_configured(cls) -> bool:
        return bool(os.environ.get("GEMINI_API_KEY"))

    @classmethod
    def generate_json(
        cls,
        prompt: str,
        system_instruction: str = "",
        model: str = "gemini-2.5-flash",
        timeout_sec: float = 20.0,
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None, "sandbox"

        url = f"{cls.BASE_URL}/{model}:generateContent?key={api_key}"
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

        try:
            with httpx.Client(timeout=timeout_sec) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text), "live"
        except Exception:
            return None

    @classmethod
    def _try_heygen_avatar_video(
        cls,
        creative_id: str,
        script_text: str,
        aspect_ratio: str,
        poll_interval_sec: float = 2.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("HEYGEN_API_KEY")
        if not api_key:
            return None
        w, h = _aspect_dimensions(aspect_ratio)
        avatar_id = os.environ.get("HEYGEN_AVATAR_ID", "Daisy-inskirt-20220818")
        voice_id = os.environ.get("HEYGEN_VOICE_ID", "2d5b0e6cf36f460aa7fc47e3eee4ba54")
        headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
        payload = {
            "video_inputs": [
                {
                    "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                    "voice": {"type": "text", "input_text": script_text[:800], "voice_id": voice_id},
                }
            ],
            "dimension": {"width": w, "height": h},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post("https://api.heygen.com/v2/video/generate", headers=headers, json=payload)
                r.raise_for_status()
                video_id = r.json().get("data", {}).get("video_id")
                if not video_id:
                    return None
                for _ in range(max_polls):
                    st = client.get(
                        "https://api.heygen.com/v1/video_status.get",
                        headers={"X-Api-Key": api_key},
                        params={"video_id": video_id},
                    )
                    st.raise_for_status()
                    data = st.json().get("data", {})
                    if data.get("status") == "completed" and data.get("video_url"):
                        vid_bytes = client.get(data["video_url"]).content
                        out_path = MEDIA_DIR / f"{creative_id}_heygen.mp4"
                        out_path.write_bytes(vid_bytes)
                        return out_path
                    if data.get("status") == "failed":
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _try_veo_video(
        cls,
        creative_id: str,
        brand_name: str,
        product_name: str,
        hook: str,
        aspect_ratio: str,
        poll_interval_sec: float = 3.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/veo-2.0-generate-001:predictLongRunning?key={api_key}"
        payload = {
            "instances": [
                {
                    "prompt": f"Commercial product ad video for {brand_name} {product_name}. Visual concept: {hook}. Clean studio lighting, dynamic motion."
                }
            ],
            "parameters": {"aspectRatio": aspect_ratio if aspect_ratio in ("9:16", "16:9") else "9:16", "durationSeconds": 6},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                op_name = r.json().get("name")
                if not op_name:
                    return None
                for _ in range(max_polls):
                    poll_r = client.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={api_key}")
                    poll_r.raise_for_status()
                    op = poll_r.json()
                    if op.get("done"):
                        samples = op.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples", [])
                        if samples and samples[0].get("video", {}).get("uri"):
                            vid_uri = samples[0]["video"]["uri"]
                            sep = "&" if "?" in vid_uri else "?"
                            dl = client.get(f"{vid_uri}{sep}key={api_key}")
                            dl.raise_for_status()
                            out_path = MEDIA_DIR / f"{creative_id}_veo.mp4"
                            out_path.write_bytes(dl.content)
                            return out_path
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _mux_audio_ffmpeg(cls, video_path: Path, audio_path: Path, output_path: Path) -> bool:
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-c:v", "libx264", "-c:a", "aac", "-shortest",
                str(output_path),
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=30)
            return res.returncode == 0 and output_path.exists()
        except Exception:
            return False, "sandbox"

    @classmethod
    def generate_text(
        cls,
        prompt: str,
        system_instruction: str = "",
        model: str = "gemini-2.5-flash",
        timeout_sec: float = 20.0,
    ) -> Tuple[Optional[str], str]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None, "sandbox"

        url = f"{cls.BASE_URL}/{model}:generateContent?key={api_key}"
        payload: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.5},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

        try:
            with httpx.Client(timeout=timeout_sec) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return text, "live"
        except Exception:
            return None

    @classmethod
    def _try_heygen_avatar_video(
        cls,
        creative_id: str,
        script_text: str,
        aspect_ratio: str,
        poll_interval_sec: float = 2.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("HEYGEN_API_KEY")
        if not api_key:
            return None
        w, h = _aspect_dimensions(aspect_ratio)
        avatar_id = os.environ.get("HEYGEN_AVATAR_ID", "Daisy-inskirt-20220818")
        voice_id = os.environ.get("HEYGEN_VOICE_ID", "2d5b0e6cf36f460aa7fc47e3eee4ba54")
        headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
        payload = {
            "video_inputs": [
                {
                    "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                    "voice": {"type": "text", "input_text": script_text[:800], "voice_id": voice_id},
                }
            ],
            "dimension": {"width": w, "height": h},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post("https://api.heygen.com/v2/video/generate", headers=headers, json=payload)
                r.raise_for_status()
                video_id = r.json().get("data", {}).get("video_id")
                if not video_id:
                    return None
                for _ in range(max_polls):
                    st = client.get(
                        "https://api.heygen.com/v1/video_status.get",
                        headers={"X-Api-Key": api_key},
                        params={"video_id": video_id},
                    )
                    st.raise_for_status()
                    data = st.json().get("data", {})
                    if data.get("status") == "completed" and data.get("video_url"):
                        vid_bytes = client.get(data["video_url"]).content
                        out_path = MEDIA_DIR / f"{creative_id}_heygen.mp4"
                        out_path.write_bytes(vid_bytes)
                        return out_path
                    if data.get("status") == "failed":
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _try_veo_video(
        cls,
        creative_id: str,
        brand_name: str,
        product_name: str,
        hook: str,
        aspect_ratio: str,
        poll_interval_sec: float = 3.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/veo-2.0-generate-001:predictLongRunning?key={api_key}"
        payload = {
            "instances": [
                {
                    "prompt": f"Commercial product ad video for {brand_name} {product_name}. Visual concept: {hook}. Clean studio lighting, dynamic motion."
                }
            ],
            "parameters": {"aspectRatio": aspect_ratio if aspect_ratio in ("9:16", "16:9") else "9:16", "durationSeconds": 6},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                op_name = r.json().get("name")
                if not op_name:
                    return None
                for _ in range(max_polls):
                    poll_r = client.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={api_key}")
                    poll_r.raise_for_status()
                    op = poll_r.json()
                    if op.get("done"):
                        samples = op.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples", [])
                        if samples and samples[0].get("video", {}).get("uri"):
                            vid_uri = samples[0]["video"]["uri"]
                            sep = "&" if "?" in vid_uri else "?"
                            dl = client.get(f"{vid_uri}{sep}key={api_key}")
                            dl.raise_for_status()
                            out_path = MEDIA_DIR / f"{creative_id}_veo.mp4"
                            out_path.write_bytes(dl.content)
                            return out_path
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _mux_audio_ffmpeg(cls, video_path: Path, audio_path: Path, output_path: Path) -> bool:
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-c:v", "libx264", "-c:a", "aac", "-shortest",
                str(output_path),
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=30)
            return res.returncode == 0 and output_path.exists()
        except Exception:
            return False, "sandbox"


def _hex_to_rgb(hex_color: str, fallback: Tuple[int, int, int] = (15, 23, 42)) -> Tuple[int, int, int]:
    c = (hex_color or "").strip().lstrip("#")
    if len(c) == 6:
        try:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def _aspect_dimensions(aspect_ratio: str) -> Tuple[int, int]:
    if aspect_ratio == "9:16":
        return (540, 960)
    if aspect_ratio == "4:5":
        return (640, 800)
    return (960, 540)  # 16:9


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


class MediaProvider:
    """
    Produces real playable visual & animated video creatives:
    - Live Imagen/Veo/ElevenLabs/HeyGen API hooks when keys are present
    - Crisp multi-scene branded video (GIF/MP4) & PNG poster rendering via Pillow/OpenCV
    """

    @classmethod
    def render_ad_creative(
        cls,
        creative_id: str,
        brand_name: str,
        product_name: str,
        hook_text: str,
        cta_text: str,
        colors: List[str],
        aspect_ratio: str,
        fmt: str,
        storyboard: List[Dict[str, Any]],
        voice_script: str = "",
    ) -> Dict[str, Any]:
        w, h = _aspect_dimensions(aspect_ratio)
        bg_rgb = _hex_to_rgb(colors[0] if len(colors) > 0 else "#0F172A", (15, 23, 42))
        accent_rgb = _hex_to_rgb(colors[1] if len(colors) > 1 else "#F59E0B", (245, 158, 11))
        text_rgb = (248, 250, 252)

        provider_mode = "sandbox"
        # Optional live Imagen background generation if GEMINI_API_KEY + RENDER_LIVE_MEDIA=1
        bg_image: Optional[Image.Image] = None
        if os.environ.get("GEMINI_API_KEY") and os.environ.get("RENDER_LIVE_MEDIA") == "1":
            bg_image = cls._try_imagen_background(brand_name, product_name, hook_text)
            if bg_image is not None:
                provider_mode = "live_imagen"

        # Optional ElevenLabs voiceover synthesis
        audio_url: Optional[str] = None
        if os.environ.get("ELEVENLABS_API_KEY") and os.environ.get("RENDER_LIVE_MEDIA") == "1" and voice_script:
            audio_url = cls._try_elevenlabs_tts(creative_id, voice_script)

        # Always render crisp thumbnail PNG
        thumb_path = MEDIA_DIR / f"{creative_id}_thumb.png"
        poster = cls._compose_frame(
            w=w,
            h=h,
            bg_rgb=bg_rgb,
            accent_rgb=accent_rgb,
            text_rgb=text_rgb,
            brand_name=brand_name,
            product_name=product_name,
            headline=hook_text,
            caption=storyboard[0]["caption_overlay"] if storyboard else hook_text,
            cta_text=cta_text,
            badge=f"{fmt.upper()} • {aspect_ratio}",
            scene_idx=0,
            total_scenes=max(1, len(storyboard)),
            progress=0.35,
            bg_image=bg_image,
        )
        poster.save(thumb_path, format="PNG")

        if fmt in ("static_ad", "carousel"):
            static_path = MEDIA_DIR / f"{creative_id}.png"
            poster.save(static_path, format="PNG")
            return {
                "media_url": f"/media/{static_path.name}",
                "thumbnail_url": f"/media/{thumb_path.name}",
                "audio_url": audio_url,
                "provider_mode": provider_mode,
            }

        # For video formats (ugc_video, ctv_spot, motion_ad), render multi-scene animated WebP/GIF + MP4 fallback
        frames: List[Image.Image] = []
        scenes = storyboard or [
            {"caption_overlay": hook_text, "shot_type": "Hook Close-Up"},
            {"caption_overlay": f"Meet {product_name}", "shot_type": "Product Demo"},
            {"caption_overlay": cta_text, "shot_type": "Offer CTA"},
        ]
        n_scenes = len(scenes)
        for s_idx, scene in enumerate(scenes):
            for sub in range(4):
                prog = (s_idx * 4 + sub + 1) / float(n_scenes * 4)
                frame = cls._compose_frame(
                    w=w,
                    h=h,
                    bg_rgb=bg_rgb,
                    accent_rgb=accent_rgb,
                    text_rgb=text_rgb,
                    brand_name=brand_name,
                    product_name=product_name,
                    headline=scene.get("spoken_line", hook_text),
                    caption=scene.get("caption_overlay", hook_text),
                    cta_text=cta_text,
                    badge=f"{scene.get('shot_type', 'UGC')} • Scene {s_idx + 1}/{n_scenes}",
                    scene_idx=s_idx,
                    total_scenes=n_scenes,
                    progress=prog,
                    bg_image=bg_image,
                )
                frames.append(frame)

        # Save animated GIF (plays natively in every browser <img> with zero codec issues)
        gif_path = MEDIA_DIR / f"{creative_id}.gif"
        frames[0].save(
            gif_path,
            save_all=True,
            append_images=frames[1:],
            duration=450,
            loop=0,
            optimize=True,
        )

        # Optional live HeyGen UGC Avatar or Google Veo video generation
        live_mp4_path: Optional[Path] = None
        if os.environ.get("RENDER_LIVE_MEDIA") == "1":
            if fmt == "ugc_video" and os.environ.get("HEYGEN_API_KEY") and voice_script:
                live_mp4_path = cls._try_heygen_avatar_video(creative_id, voice_script, aspect_ratio)
                if live_mp4_path:
                    provider_mode = "live_heygen"
            if live_mp4_path is None and os.environ.get("GEMINI_API_KEY"):
                live_mp4_path = cls._try_veo_video(creative_id, brand_name, product_name, hook_text, aspect_ratio)
                if live_mp4_path:
                    provider_mode = "live_veo"

        # Also attempt MP4 export via OpenCV if desired for ad-network uploads
        mp4_path = live_mp4_path or (MEDIA_DIR / f"{creative_id}.mp4")
        if live_mp4_path is None:
            try:
                import cv2
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                writer = cv2.VideoWriter(str(mp4_path), fourcc, 2.5, (w, h))
                for fr in frames:
                    arr = cv2.cvtColor(np.array(fr), cv2.COLOR_RGB2BGR)
                    writer.write(arr)
                writer.release()
            except Exception:
                pass

        # Mux ElevenLabs voiceover audio into MP4 when ffmpeg is available
        if audio_url and mp4_path.exists() and shutil.which("ffmpeg"):
            audio_file = MEDIA_DIR / Path(audio_url).name
            if audio_file.exists():
                muxed_path = MEDIA_DIR / f"{creative_id}_muxed.mp4"
                if cls._mux_audio_ffmpeg(mp4_path, audio_file, muxed_path):
                    mp4_path = muxed_path

        return {
            "media_url": f"/media/{gif_path.name}",
            "mp4_url": f"/media/{mp4_path.name}" if mp4_path.exists() else None,
            "thumbnail_url": f"/media/{thumb_path.name}",
            "audio_url": audio_url,
            "provider_mode": provider_mode,
        }

    @classmethod
    def _compose_frame(
        cls,
        w: int,
        h: int,
        bg_rgb: Tuple[int, int, int],
        accent_rgb: Tuple[int, int, int],
        text_rgb: Tuple[int, int, int],
        brand_name: str,
        product_name: str,
        headline: str,
        caption: str,
        cta_text: str,
        badge: str,
        scene_idx: int,
        total_scenes: int,
        progress: float,
        bg_image: Optional[Image.Image] = None,
    ) -> Image.Image:
        img = Image.new("RGB", (w, h), bg_rgb)
        if bg_image is not None:
            resized = bg_image.resize((w, h))
            img = Image.blend(resized, img, 0.45)

        draw = ImageDraw.Draw(img)

        # Subtle gradient bands + geometric studio glow
        for y in range(0, h, 8):
            shift = int(20 * (y / float(h)))
            col = (
                max(0, min(255, bg_rgb[0] + shift)),
                max(0, min(255, bg_rgb[1] + shift)),
                max(0, min(255, bg_rgb[2] + shift + 10)),
            )
            draw.rectangle([(0, y), (w, y + 8)], fill=col)

        # Accent studio card
        pad = int(w * 0.08)
        card_top = int(h * 0.16)
        card_bot = int(h * 0.78)
        draw.rounded_rectangle(
            [(pad, card_top), (w - pad, card_bot)],
            radius=24,
            fill=(24, 34, 56),
            outline=accent_rgb,
            width=3,
        )

        f_brand = _load_font(max(18, int(w * 0.042)))
        f_badge = _load_font(max(14, int(w * 0.028)))
        f_title = _load_font(max(22, int(w * 0.052)))
        f_body = _load_font(max(16, int(w * 0.036)))

        # Top brand pill & badge
        draw.text((pad, int(h * 0.06)), brand_name.upper(), fill=accent_rgb, font=f_brand)
        draw.text((pad, int(h * 0.105)), badge, fill=(148, 163, 184), font=f_badge)

        # Product label inside studio card
        draw.text((pad + 24, card_top + 28), product_name, fill=accent_rgb, font=f_body)

        # Kinetic hook / caption wrapped cleanly
        wrapped = textwrap.wrap(caption or headline, width=22 if w < 650 else 34)[:5]
        y_text = card_top + 95
        for line in wrapped:
            draw.text((pad + 24, y_text), line, fill=text_rgb, font=f_title)
            y_text += int(w * 0.068)

        # Spoken sub-line preview
        sub_wrapped = textwrap.wrap(headline, width=32 if w < 650 else 48)[:3]
        y_sub = card_bot - 120
        for sline in sub_wrapped:
            draw.text((pad + 24, y_sub), sline, fill=(203, 213, 225), font=f_badge)
            y_sub += int(w * 0.042)

        # Bottom CTA button
        cta_y1 = int(h * 0.83)
        cta_y2 = int(h * 0.91)
        draw.rounded_rectangle([(pad, cta_y1), (w - pad, cta_y2)], radius=18, fill=accent_rgb)
        draw.text((pad + 28, cta_y1 + int((cta_y2 - cta_y1) * 0.28)), cta_text, fill=(15, 23, 42), font=f_body)

        # Progress bar at very bottom
        bar_y = h - 14
        draw.rectangle([(0, bar_y), (int(w * progress), h)], fill=accent_rgb)
        return img

    @classmethod
    def _try_imagen_background(cls, brand_name: str, product_name: str, hook: str) -> Optional[Image.Image]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={api_key}"
        payload = {
            "instances": [{"prompt": f"Clean studio product photography aesthetic for {brand_name} {product_name}, warm lighting, minimalist editorial ad background"}],
            "parameters": {"sampleCount": 1},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                b64 = r.json()["predictions"][0]["bytesBase64Encoded"]
                from io import BytesIO
                return Image.open(BytesIO(base64.b64decode(b64))).convert("RGB")
        except Exception:
            return None

    @classmethod
    def _try_heygen_avatar_video(
        cls,
        creative_id: str,
        script_text: str,
        aspect_ratio: str,
        poll_interval_sec: float = 2.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("HEYGEN_API_KEY")
        if not api_key:
            return None
        w, h = _aspect_dimensions(aspect_ratio)
        avatar_id = os.environ.get("HEYGEN_AVATAR_ID", "Daisy-inskirt-20220818")
        voice_id = os.environ.get("HEYGEN_VOICE_ID", "2d5b0e6cf36f460aa7fc47e3eee4ba54")
        headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
        payload = {
            "video_inputs": [
                {
                    "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                    "voice": {"type": "text", "input_text": script_text[:800], "voice_id": voice_id},
                }
            ],
            "dimension": {"width": w, "height": h},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post("https://api.heygen.com/v2/video/generate", headers=headers, json=payload)
                r.raise_for_status()
                video_id = r.json().get("data", {}).get("video_id")
                if not video_id:
                    return None
                for _ in range(max_polls):
                    st = client.get(
                        "https://api.heygen.com/v1/video_status.get",
                        headers={"X-Api-Key": api_key},
                        params={"video_id": video_id},
                    )
                    st.raise_for_status()
                    data = st.json().get("data", {})
                    if data.get("status") == "completed" and data.get("video_url"):
                        vid_bytes = client.get(data["video_url"]).content
                        out_path = MEDIA_DIR / f"{creative_id}_heygen.mp4"
                        out_path.write_bytes(vid_bytes)
                        return out_path
                    if data.get("status") == "failed":
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _try_veo_video(
        cls,
        creative_id: str,
        brand_name: str,
        product_name: str,
        hook: str,
        aspect_ratio: str,
        poll_interval_sec: float = 3.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/veo-2.0-generate-001:predictLongRunning?key={api_key}"
        payload = {
            "instances": [
                {
                    "prompt": f"Commercial product ad video for {brand_name} {product_name}. Visual concept: {hook}. Clean studio lighting, dynamic motion."
                }
            ],
            "parameters": {"aspectRatio": aspect_ratio if aspect_ratio in ("9:16", "16:9") else "9:16", "durationSeconds": 6},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                op_name = r.json().get("name")
                if not op_name:
                    return None
                for _ in range(max_polls):
                    poll_r = client.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={api_key}")
                    poll_r.raise_for_status()
                    op = poll_r.json()
                    if op.get("done"):
                        samples = op.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples", [])
                        if samples and samples[0].get("video", {}).get("uri"):
                            vid_uri = samples[0]["video"]["uri"]
                            sep = "&" if "?" in vid_uri else "?"
                            dl = client.get(f"{vid_uri}{sep}key={api_key}")
                            dl.raise_for_status()
                            out_path = MEDIA_DIR / f"{creative_id}_veo.mp4"
                            out_path.write_bytes(dl.content)
                            return out_path
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _mux_audio_ffmpeg(cls, video_path: Path, audio_path: Path, output_path: Path) -> bool:
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-c:v", "libx264", "-c:a", "aac", "-shortest",
                str(output_path),
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=30)
            return res.returncode == 0 and output_path.exists()
        except Exception:
            return False

    @classmethod
    def _try_elevenlabs_tts(cls, creative_id: str, text: str) -> Optional[str]:
        api_key = os.environ.get("ELEVENLABS_API_KEY")
        if not api_key:
            return None
        voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        try:
            with httpx.Client(timeout=20.0) as client:
                r = client.post(
                    url,
                    headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                    json={"text": text[:600], "model_id": "eleven_turbo_v2_5"},
                )
                r.raise_for_status()
                mp3_path = MEDIA_DIR / f"{creative_id}_vo.mp3"
                mp3_path.write_bytes(r.content)
                return f"/media/{mp3_path.name}"
        except Exception:
            return None

    @classmethod
    def _try_heygen_avatar_video(
        cls,
        creative_id: str,
        script_text: str,
        aspect_ratio: str,
        poll_interval_sec: float = 2.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("HEYGEN_API_KEY")
        if not api_key:
            return None
        w, h = _aspect_dimensions(aspect_ratio)
        avatar_id = os.environ.get("HEYGEN_AVATAR_ID", "Daisy-inskirt-20220818")
        voice_id = os.environ.get("HEYGEN_VOICE_ID", "2d5b0e6cf36f460aa7fc47e3eee4ba54")
        headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
        payload = {
            "video_inputs": [
                {
                    "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                    "voice": {"type": "text", "input_text": script_text[:800], "voice_id": voice_id},
                }
            ],
            "dimension": {"width": w, "height": h},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post("https://api.heygen.com/v2/video/generate", headers=headers, json=payload)
                r.raise_for_status()
                video_id = r.json().get("data", {}).get("video_id")
                if not video_id:
                    return None
                for _ in range(max_polls):
                    st = client.get(
                        "https://api.heygen.com/v1/video_status.get",
                        headers={"X-Api-Key": api_key},
                        params={"video_id": video_id},
                    )
                    st.raise_for_status()
                    data = st.json().get("data", {})
                    if data.get("status") == "completed" and data.get("video_url"):
                        vid_bytes = client.get(data["video_url"]).content
                        out_path = MEDIA_DIR / f"{creative_id}_heygen.mp4"
                        out_path.write_bytes(vid_bytes)
                        return out_path
                    if data.get("status") == "failed":
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _try_veo_video(
        cls,
        creative_id: str,
        brand_name: str,
        product_name: str,
        hook: str,
        aspect_ratio: str,
        poll_interval_sec: float = 3.0,
        max_polls: int = 15,
    ) -> Optional[Path]:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/veo-2.0-generate-001:predictLongRunning?key={api_key}"
        payload = {
            "instances": [
                {
                    "prompt": f"Commercial product ad video for {brand_name} {product_name}. Visual concept: {hook}. Clean studio lighting, dynamic motion."
                }
            ],
            "parameters": {"aspectRatio": aspect_ratio if aspect_ratio in ("9:16", "16:9") else "9:16", "durationSeconds": 6},
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                r = client.post(url, json=payload)
                r.raise_for_status()
                op_name = r.json().get("name")
                if not op_name:
                    return None
                for _ in range(max_polls):
                    poll_r = client.get(f"https://generativelanguage.googleapis.com/v1beta/{op_name}?key={api_key}")
                    poll_r.raise_for_status()
                    op = poll_r.json()
                    if op.get("done"):
                        samples = op.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples", [])
                        if samples and samples[0].get("video", {}).get("uri"):
                            vid_uri = samples[0]["video"]["uri"]
                            sep = "&" if "?" in vid_uri else "?"
                            dl = client.get(f"{vid_uri}{sep}key={api_key}")
                            dl.raise_for_status()
                            out_path = MEDIA_DIR / f"{creative_id}_veo.mp4"
                            out_path.write_bytes(dl.content)
                            return out_path
                        return None
                    time.sleep(poll_interval_sec)
        except Exception:
            return None
        return None

    @classmethod
    def _mux_audio_ffmpeg(cls, video_path: Path, audio_path: Path, output_path: Path) -> bool:
        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-c:v", "libx264", "-c:a", "aac", "-shortest",
                str(output_path),
            ]
            res = subprocess.run(cmd, capture_output=True, timeout=30)
            return res.returncode == 0 and output_path.exists()
        except Exception:
            return False
