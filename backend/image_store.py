"""聊天图片落在 UPLOAD_DIR，数据库只存 id。字节不进 chat_messages，也不进 prompt。"""
import io
import os
import shutil
import warnings
from pathlib import Path

from PIL import Image, ImageOps

from db import get_conn

# 解压后超过这个像素数就拒绝，避免一张小文件展开成超大位图。
Image.MAX_IMAGE_PIXELS = 40_000_000
warnings.simplefilter('error', Image.DecompressionBombWarning)


class ImageTooLarge(ValueError):
    """像素数超过上限。"""

_FORMATS = {
    'JPEG': 'image/jpeg',
    'PNG': 'image/png',
    'WEBP': 'image/webp',
}
_MAX_EDGE = 2048


def upload_root() -> Path:
    return Path(os.environ.get('UPLOAD_DIR') or '/data/uploads')


def normalize_image(raw: bytes):
    """只收 jpeg/png/webp。重新编码以去掉 EXIF（含 GPS），长边超过 2048 就缩小。"""
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageTooLarge('图片尺寸太大') from exc
    except Exception as exc:
        raise ValueError('不是有效图片') from exc
    fmt = (img.format or '').upper()
    media = _FORMATS.get(fmt)
    if not media:
        raise ValueError('只接受 jpeg、png、webp')
    transposed = ImageOps.exif_transpose(img)
    if transposed is not None:
        img = transposed
    if max(img.size) > _MAX_EDGE:
        img.thumbnail((_MAX_EDGE, _MAX_EDGE), Image.Resampling.LANCZOS)
    if fmt == 'JPEG' and img.mode not in ('RGB', 'L'):
        img = img.convert('RGB')
    out = io.BytesIO()
    if fmt == 'JPEG':
        img.save(out, format='JPEG', quality=85, optimize=True)
    elif fmt == 'PNG':
        img.save(out, format='PNG', optimize=True)
    else:
        img.save(out, format='WEBP', quality=85)
    return out.getvalue(), media


def _character_dir(character_id: str) -> Path:
    if (not character_id or character_id in ('.', '..')
            or '/' in character_id or '\\' in character_id):
        raise ValueError('bad character id')
    root = upload_root().resolve()
    folder = (root / character_id).resolve()
    if folder.parent != root:
        raise ValueError('bad character id')
    return folder


def _image_path(character_id: str, image_id: int) -> Path:
    return _character_dir(character_id) / str(int(image_id))


def remove_character_uploads(character_id: str):
    """删角色成功之后清掉这个角色目录里的图片文件。目录不存在就跳过。"""
    try:
        folder = _character_dir(character_id)
    except ValueError:
        return
    if folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)


def store_image_turn(user_id, character_id, caption, images, assistant_msgs):
    """images 是 (字节, media_type) 列表。先落文件再写行；失败则回滚并删掉刚写的文件。"""
    written = []
    conn = get_conn()
    try:
        cur = conn.cursor()
        for index, (blob, media) in enumerate(images):
            cur.execute(
                '''INSERT INTO chat_images (user_id, character_id, media_type)
                   VALUES (%s, %s, %s) RETURNING id''',
                (user_id, character_id, media),
            )
            image_id = cur.fetchone()[0]
            path = _image_path(character_id, image_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            written.append(path)
            cur.execute(
                '''INSERT INTO chat_messages (user_id, character_id, role, zh, image_id)
                   VALUES (%s, %s, 'user', %s, %s)''',
                (user_id, character_id, caption if index == 0 else None, image_id),
            )
        for msg in assistant_msgs:
            cur.execute(
                '''INSERT INTO chat_messages (user_id, character_id, role, jp, zh)
                   VALUES (%s, %s, 'assistant', %s, %s)''',
                (user_id, character_id, msg.get('jp') or '', msg.get('zh') or ''),
            )
        conn.commit()
        cur.close()
    except Exception:
        conn.rollback()
        for path in written:
            path.unlink(missing_ok=True)
        raise
    finally:
        conn.close()


def read_owned_image(image_id, user_id):
    """返回 (字节, media_type)。不是本人的、角色不属于他、或文件不在，都返回 None。"""
    from characters import get_owned_character
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''SELECT character_id, media_type FROM chat_images
               WHERE id = %s AND user_id = %s''',
            (image_id, user_id),
        )
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row:
        return None
    character_id, media = row
    if not get_owned_character(character_id, user_id):
        return None
    path = _image_path(character_id, image_id)
    if not path.is_file():
        return None
    return path.read_bytes(), media
