"""
Instagram Upload Engine
Handles login, session management, dan upload Reels
"""
import json
import os
import asyncio
import random
from pathlib import Path
from datetime import datetime
from loguru import logger

try:
    from instagrapi import Client
    from instagrapi.exceptions import LoginRequired, BadPassword, ChallengeRequired
    INSTAGRAPI_AVAILABLE = True
except ImportError:
    INSTAGRAPI_AVAILABLE = False
    logger.warning("instagrapi belum terinstall. Jalankan: pip install instagrapi")


MIN_DELAY = int(os.getenv("MIN_DELAY_SECONDS", 60))
MAX_DELAY = int(os.getenv("MAX_DELAY_SECONDS", 300))


def _get_client(session_data: str = None, proxy: str = None) -> "Client":
    """Buat instagrapi client, restore session kalau ada"""
    if not INSTAGRAPI_AVAILABLE:
        raise RuntimeError("instagrapi tidak terinstall")

    cl = Client()

    if proxy:
        cl.set_proxy(proxy)

    # Set delay bawaan biar lebih natural
    cl.delay_range = [1, 3]

    if session_data:
        try:
            settings = json.loads(session_data)
            cl.set_settings(settings)
        except Exception as e:
            logger.warning(f"Gagal restore session: {e}")

    return cl


async def login_account(username: str, password: str, proxy: str = None) -> tuple[bool, str, str]:
    """
    Login ke akun IG.
    
    Returns:
        (success: bool, session_data: str, error_message: str)
    """
    if not INSTAGRAPI_AVAILABLE:
        return False, "", "instagrapi tidak terinstall"

    try:
        cl = _get_client(proxy=proxy)

        # Run di thread pool karena instagrapi sync
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: cl.login(username, password))

        session_data = json.dumps(cl.get_settings())
        logger.info(f"Login sukses: @{username}")
        return True, session_data, ""

    except BadPassword:
        return False, "", "Password salah"
    except ChallengeRequired:
        return False, "", "Instagram minta verifikasi (challenge). Coba login manual dulu dari browser."
    except Exception as e:
        logger.error(f"Login error @{username}: {e}")
        return False, "", str(e)


async def upload_reel(
    session_data: str,
    video_path: str,
    caption: str,
    proxy: str = None,
) -> tuple[bool, str, str]:
    """
    Upload video sebagai Reel.
    
    Returns:
        (success: bool, media_id: str, error: str)
    """
    if not INSTAGRAPI_AVAILABLE:
        return False, "", "instagrapi tidak terinstall"

    if not Path(video_path).exists():
        return False, "", f"File tidak ditemukan: {video_path}"

    try:
        cl = _get_client(session_data=session_data, proxy=proxy)

        # Pastikan session masih valid
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(None, cl.get_timeline_feed)
        except LoginRequired:
            return False, "", "Session expired, perlu login ulang"

        # Upload Reel
        logger.info(f"Mulai upload Reel: {video_path}")
        media = await loop.run_in_executor(
            None,
            lambda: cl.clip_upload(
                path=video_path,
                caption=caption,
                extra_data={"is_unified_video": 1},
            )
        )

        media_id = str(media.id)
        logger.success(f"Upload sukses! Media ID: {media_id}")

        # Update session (token bisa refresh setelah aktivitas)
        new_session = json.dumps(cl.get_settings())
        return True, media_id, ""  # (success, media_id, error)

    except LoginRequired:
        return False, "", "Session expired"
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return False, "", str(e)


def get_random_delay() -> int:
    """Ambil delay acak antara MIN dan MAX"""
    return random.randint(MIN_DELAY, MAX_DELAY)


async def check_session_valid(session_data: str, proxy: str = None) -> bool:
    """Cek apakah session masih valid"""
    if not INSTAGRAPI_AVAILABLE or not session_data:
        return False
    try:
        cl = _get_client(session_data=session_data, proxy=proxy)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, cl.get_timeline_feed)
        return True
    except Exception:
        return False