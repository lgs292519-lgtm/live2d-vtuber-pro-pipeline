"""Auto-authenticated Google Gemini Nano Banana 3 native RGBA transparent generator.

Credential resolution order (zero user prompting, zero plaintext secrets in skills):
  1. Process environment variable: GEMINI_API_KEY
  2. Windows User Registry: HKCU\\Environment\\GEMINI_API_KEY
  3. Windows DPAPI user-encrypted file: %USERPROFILE%\\.gemini\\credentials\\gemini_banana3_key.dpapi

Usage (CLI):
  # Verify credential & API connectivity (free metadata check, prints masked key only)
  py -3.12 banana3_transparent.py --check

  # Text-to-image native transparent RGBA
  py -3.12 banana3_transparent.py --prompt "..." --out master.png --aspect 3:4 --size 1K --preview

  # Reference image-to-image / spatial-locked Live2D layer extraction
  py -3.12 banana3_transparent.py --ref face_crop_rgba.png --prompt-file prompt.txt --out layer.png --aspect 1:1

Usage (Python import):
  from banana3_transparent import get_gemini_api_key, call_banana3_transparent
"""
from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Optional, Tuple

import numpy as np
from PIL import Image

MODEL_ID = "gemini-nano-banana-3"
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DPAPI_CRED_PATH = Path.home() / ".gemini" / "credentials" / "gemini_banana3_key.dpapi"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_unprotect(blob: bytes) -> str:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    buf = ctypes.create_string_buffer(blob, len(blob))
    in_blob = _DATA_BLOB(len(blob), buf)
    out_blob = _DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
    ):
        raise RuntimeError("DPAPI CryptUnprotectData failed for current Windows user")
    try:
        raw = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return raw.decode("utf-8").strip()
    finally:
        kernel32.LocalFree(out_blob.pbData)


def get_gemini_api_key(return_source: bool = False):
    """Resolve GEMINI_API_KEY silently: env -> HKCU Registry -> DPAPI store."""
    env_val = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_val:
        return (env_val, "process_env") if return_source else env_val

    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                reg_val, _ = winreg.QueryValueEx(k, "GEMINI_API_KEY")
                reg_val = str(reg_val).strip()
                if reg_val:
                    return (reg_val, "hkcu_registry") if return_source else reg_val
        except OSError:
            pass

        if DPAPI_CRED_PATH.exists():
            val = _dpapi_unprotect(DPAPI_CRED_PATH.read_bytes())
            if val:
                return (val, "dpapi_file") if return_source else val

    raise RuntimeError(
        "GEMINI_API_KEY not found in process env, HKCU\\Environment, or "
        f"{DPAPI_CRED_PATH}. Set GEMINI_API_KEY or save it via DPAPI first."
    )


def mask_key(key: str) -> str:
    if len(key) <= 8:
        return "***"
    return f"{key[:5]}...{key[-3:]} (len={len(key)})"


def _curl_request(url: str, req_file: Optional[Path], resp_file: Path, timeout: int = 480) -> Tuple[int, str, str]:
    """Run curl.exe with URL passed via stdin config (-K -) so API key never appears in argv."""
    cmd = [
        "curl.exe",
        "-sS",
        "--http1.1",
        "--compressed",
        "--connect-timeout",
        "30",
        "--max-time",
        str(timeout),
        "-K",
        "-",
        "-o",
        str(resp_file),
        "-w",
        "%{http_code} size=%{size_download} time=%{time_total}s",
    ]
    cfg_lines = [f'url = "{url}"']
    if req_file is not None:
        cmd.extend(["-H", "Content-Type: application/json", "-X", "POST", "--data-binary", "@" + str(req_file)])
    r = subprocess.run(cmd, input="\n".join(cfg_lines) + "\n", capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def save_checkerboard_preview(rgba_png: Path, preview_png: Path) -> None:
    im = Image.open(rgba_png).convert("RGBA")
    arr = np.array(im)
    a = arr[:, :, 3]
    h, w = a.shape
    yy, xx = np.indices((h, w))
    pat = ((xx // 20) + (yy // 20)) % 2
    dk = np.where(pat[:, :, None] == 0, 32, 48).astype(np.float32)
    lt = np.where(pat[:, :, None] == 0, 215, 240).astype(np.float32)
    af = a[:, :, None].astype(np.float32) / 255.0
    rgb = arr[:, :, :3].astype(np.float32)
    vis_dk = np.clip(rgb * af + dk * (1.0 - af), 0, 255).astype(np.uint8)
    vis_lt = np.clip(rgb * af + lt * (1.0 - af), 0, 255).astype(np.uint8)
    Image.fromarray(np.hstack([vis_dk, vis_lt])).save(preview_png)


def check_connection() -> dict:
    key, source = get_gemini_api_key(return_source=True)
    tmp_resp = Path(os.environ.get("TEMP", ".")) / f"_banana3_check_{os.getpid()}.json"
    url = f"{API_BASE}/{MODEL_ID}?key={key}"
    try:
        rc, meta, err = _curl_request(url, None, tmp_resp, timeout=30)
        code = (meta.split() or [""])[0]
        model_name = None
        if rc == 0 and code == "200" and tmp_resp.exists():
            data = json.loads(tmp_resp.read_text(encoding="utf-8"))
            model_name = data.get("name") or data.get("displayName")
        return {
            "ok": rc == 0 and code == "200",
            "source": source,
            "key_masked": mask_key(key),
            "http_code": code,
            "model": model_name,
            "meta": meta,
            "stderr": err if rc != 0 else "",
        }
    finally:
        if tmp_resp.exists():
            tmp_resp.unlink()


def call_banana3_transparent(
    prompt: str,
    out_png: str | Path,
    ref_image_path: Optional[str | Path] = None,
    aspect_ratio: str = "3:4",
    image_size: str = "1K",
    max_retries: int = 4,
    preview: bool = False,
) -> dict:
    key = get_gemini_api_key()
    out_path = Path(out_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    parts = []
    if ref_image_path:
        rp = Path(ref_image_path)
        if rp.suffix.lower() == ".png":
            raw_ref = rp.read_bytes()
            mime = "image/png"
        else:
            ref_im = Image.open(rp).convert("RGB")
            ref_im.thumbnail((1024, 1024), Image.LANCZOS)
            buf = io.BytesIO()
            ref_im.save(buf, format="JPEG", quality=92)
            raw_ref = buf.getvalue()
            mime = "image/jpeg"
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(raw_ref).decode("ascii")}})
    parts.append({"text": prompt})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {
                "aspectRatio": aspect_ratio,
                "imageSize": image_size,
                "background": "TRANSPARENT",
            },
        },
    }

    req_file = out_path.with_suffix(out_path.suffix + ".req.json")
    resp_file = out_path.with_suffix(out_path.suffix + ".resp.json")
    req_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    url = f"{API_BASE}/{MODEL_ID}:generateContent?key={key}"
    last_info = ""
    try:
        for attempt in range(1, max_retries + 1):
            rc, meta, err = _curl_request(url, req_file, resp_file, timeout=480)
            code = (meta.split() or [""])[0]
            last_info = f"attempt={attempt} rc={rc} meta={meta}"
            if rc == 0 and code == "200" and resp_file.exists():
                res = json.loads(resp_file.read_text(encoding="utf-8"))
                out_parts = res.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                img_part = next((p for p in out_parts if "inlineData" in p), None)
                if img_part:
                    raw = base64.b64decode(img_part["inlineData"]["data"])
                    im = Image.open(io.BytesIO(raw)).convert("RGBA")
                    out_path.write_bytes(raw)
                    arr = np.array(im)
                    a = arr[:, :, 3]
                    ys, xs = np.where(a > 12)
                    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
                    preview_path = None
                    if preview:
                        preview_path = out_path.with_name(out_path.stem + "_preview_dark_and_light.png")
                        save_checkerboard_preview(out_path, preview_path)
                    return {
                        "ok": True,
                        "out": str(out_path),
                        "size": list(im.size),
                        "alpha0_pct": round(float((a == 0).mean() * 100.0), 2),
                        "bbox": bbox,
                        "preview": str(preview_path) if preview_path else None,
                        "attempt": attempt,
                        "meta": meta,
                    }
            else:
                snippet = ""
                if resp_file.exists():
                    snippet = resp_file.read_text(encoding="utf-8", errors="replace")[:300]
                last_info += f" err={err[:120]} body={snippet}"
            if attempt < max_retries:
                time.sleep(min(2 ** attempt, 12))
        raise RuntimeError(f"Banana 3 failed after {max_retries} attempts: {last_info}")
    finally:
        for tmp in (req_file, resp_file):
            if tmp.exists():
                tmp.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description="Google Gemini Nano Banana 3 native transparent RGBA CLI")
    ap.add_argument("--check", action="store_true", help="Verify silent credential resolution & API access (free)")
    ap.add_argument("--prompt", type=str, help="Prompt text")
    ap.add_argument("--prompt-file", type=str, help="UTF-8 prompt text file")
    ap.add_argument("--ref", type=str, default=None, help="Optional reference image path (PNG/JPEG)")
    ap.add_argument("--out", type=str, help="Output RGBA PNG path")
    ap.add_argument("--aspect", type=str, default="3:4", help="Aspect ratio (3:4 for full body, 1:1 for face)")
    ap.add_argument("--size", type=str, default="1K", help="Image size (1K or 2K)")
    ap.add_argument("--retries", type=int, default=4, help="Max retries")
    ap.add_argument("--preview", action="store_true", help="Also save dark/light checkerboard preview PNG")
    args = ap.parse_args()

    if args.check:
        res = check_connection()
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt or not args.out:
        ap.error("Provide --check, or both --prompt/--prompt-file and --out")

    res = call_banana3_transparent(
        prompt=prompt,
        out_png=args.out,
        ref_image_path=args.ref,
        aspect_ratio=args.aspect,
        image_size=args.size,
        max_retries=args.retries,
        preview=args.preview,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
