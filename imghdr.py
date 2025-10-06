"""A small imghdr shim providing minimal ``what()`` functionality.

This is a lightweight replacement for the deprecated/removed stdlib
``imghdr`` module on Python versions where it's unavailable. It
implements basic magic-number checks for common image formats.

Only the ``what(file, h=None) -> str|None`` function is provided,
which is what Telethon and many libraries use.
"""
from __future__ import annotations

from typing import Optional

def _starts_with(h: bytes, prefix: bytes) -> bool:  # helper for readability
    return h[:len(prefix)] == prefix


def what(file, h: Optional[bytes] = None) -> Optional[str]:
    """Return a string describing the image type, or None if unknown.

    `file` may be a filename (str/path) or a file-like object. If `h`
    (initial header bytes) is provided, detection will use that.
    """
    # Accept bytes header directly
    header = h
    if header is None:
        # If file is a filename, open and read a small chunk
        try:
            if isinstance(file, (str, bytes)):
                with open(file, 'rb') as f:
                    header = f.read(64)
            else:
                # file-like object: read but restore position if possible
                pos = None
                try:
                    pos = file.tell()
                except Exception:
                    pos = None
                header = file.read(64)
                try:
                    if pos is not None:
                        file.seek(pos)
                except Exception:
                    pass
        except Exception:
            return None

    if not header:
        return None

    # JPEG
    if _starts_with(header, b'\xff\xd8\xff'):
        return 'jpeg'

    # PNG
    if _starts_with(header, b'\x89PNG\r\n\x1a\n'):
        return 'png'

    # GIF
    if _starts_with(header, b'GIF87a') or _starts_with(header, b'GIF89a'):
        return 'gif'

    # WebP: "RIFF"...."WEBP"
    if _starts_with(header, b'RIFF') and b'WEBP' in header[:16]:
        return 'webp'

    # BMP
    if _starts_with(header, b'BM'):
        return 'bmp'

    # TIFF (little/big endian)
    if _starts_with(header, b'II*\x00') or _starts_with(header, b'MM\x00*'):
        return 'tiff'

    # ICO
    if len(header) >= 4 and header[0:4] == b'\x00\x00\x01\x00':
        return 'ico'

    # SVG: starts with optional XML declaration then '<svg'
    try:
        text = header.decode('ascii', errors='ignore').lstrip()
        if text.startswith('<svg') or '<svg' in text[:64]:
            return 'svg'
    except Exception:
        pass

    return None


__all__ = ['what']
