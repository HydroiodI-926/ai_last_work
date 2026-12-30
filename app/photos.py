"""投稿配图只在本机解码。仅保留查看用的 JPEG 和缩略图。"""
import base64
import binascii
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000


def _jpeg(image, edge):
    image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    out = BytesIO()
    image.save(out, format="JPEG", quality=88)
    return out.getvalue()


def decode_photo(encoded):
    if encoded is None:
        return None
    if not isinstance(encoded, str) or not encoded:
        raise HTTPException(400, "请重新选择图片。")
    if len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise HTTPException(413, "图片不能超过 5 MB。")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "图片不能超过 5 MB。")
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as original:
            if original.width * original.height > MAX_PIXELS:
                raise HTTPException(413, "图片超过 2000 万像素，请缩小后再上传。")
            if getattr(original, "is_animated", False):
                raise HTTPException(400, "请选择一张静态图片。")
            # 先按拍摄方向旋转，再合成白底并丢弃原始 EXIF、位置与文件名。
            original.draft("RGB", (1600, 1600))
            image = ImageOps.exif_transpose(original)
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            return _jpeg(rgb, 1600), _jpeg(rgb, 480)
    except (binascii.Error, ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(400, "无法读取图片，请选择完整的 JPG、PNG 或 WebP 文件。") from None
