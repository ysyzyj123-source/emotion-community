"""Validate and normalize attachments before storage."""
import base64
import io
import uuid
import warnings
from PIL import Image, ImageOps
from .. import db
from ..models.media import CommunityMedia

IMAGE_LIMIT = 4 * 1024 * 1024
AUDIO_LIMIT = 8 * 1024 * 1024
IMAGE_MAX_SIDE = 1600


def decode_media(item, limit):
    value = item.get('data')
    if not isinstance(value, str) or len(value) > ((limit + 2) // 3) * 4:
        raise ValueError('附件体积超限')
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        raise ValueError('附件编码无效') from None
    if not raw or len(raw) > limit:
        raise ValueError('附件体积超限或为空')
    return raw


def normalize_image(raw):
    # Decode actual content, reject animation and remove metadata/hidden data.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in ('JPEG', 'PNG', 'WEBP') or getattr(image, 'n_frames', 1) != 1:
                    raise ValueError('图片仅支持静态 JPG、PNG、WebP')
                if image.width * image.height > 16000000:
                    raise ValueError('图片像素过大')
                # JPEG can be decoded at a smaller resolution directly. Resize
                # before color conversion to avoid multiple full-size pixel buffers.
                if image.format == 'JPEG':
                    image.draft('RGB', (IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
                ImageOps.exif_transpose(image, in_place=True)
                image.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE), Image.Resampling.LANCZOS,
                                reducing_gap=2.0)
                if image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info:
                    with image.convert('RGBA') as rgba:
                        clean = Image.new('RGB', image.size, 'white')
                        clean.paste(rgba, mask=rgba.getchannel('A'))
                else:
                    clean = image.convert('RGB')
                out = io.BytesIO()
                with clean:
                    clean.save(out, format='JPEG', quality=85)
                value = out.getvalue()
                if len(value) > IMAGE_LIMIT:
                    raise ValueError('处理后的图片超过 4 MB')
                return value
    except ValueError:
        raise
    except Exception:
        raise ValueError('图片文件损坏或格式不支持') from None


def audio_mime(raw, claimed):
    # Restrict to supported audio containers; serving uses fixed MIME + nosniff.
    if claimed == 'audio/webm' and raw.startswith(b'\x1aE\xdf\xa3'):
        return claimed
    if claimed == 'audio/ogg' and raw.startswith(b'OggS'):
        return claimed
    if claimed in ('audio/mp4', 'audio/x-m4a') and raw[4:8] == b'ftyp':
        return 'audio/mp4'
    if claimed in ('audio/wav', 'audio/x-wav') and raw.startswith(b'RIFF') and raw[8:12] == b'WAVE':
        return 'audio/wav'
    if claimed == 'audio/mpeg' and (raw.startswith(b'ID3') or len(raw) > 2 and raw[0] == 255 and raw[1] & 224 == 224):
        return claimed
    raise ValueError('语音格式不支持或文件损坏')


def prepare_media(items):
    if items is None:
        return []
    if not isinstance(items, list) or len(items) > 4:
        raise ValueError('最多上传 3 张图片和 1 条语音')
    prepared = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('附件格式无效')
        kind = item.get('kind')
        if kind == 'image':
            if sum(row['kind'] == kind for row in prepared) >= 3:
                raise ValueError('最多上传 3 张图片')
            raw = normalize_image(decode_media(item, IMAGE_LIMIT))
            prepared.append(dict(kind=kind, status='approved', payload=raw, mime='image/jpeg'))
        elif kind == 'audio':
            if any(row['kind'] == kind for row in prepared):
                raise ValueError('最多上传 1 条语音')
            raw = decode_media(item, AUDIO_LIMIT)
            mime = audio_mime(raw, str(item.get('mime', '')).split(';')[0])
            prepared.append(dict(kind=kind, status='approved', payload=raw, mime=mime))
        else:
            raise ValueError('附件类型无效')
    return prepared


def save_media(prepared, post_id, reply_id=None):
    for index, row in enumerate(prepared):
        db.session.add(CommunityMedia(id=uuid.uuid4().hex, post_id=post_id, reply_id=reply_id,
                                      position=index, **row))


def media_map(post_id, reply_ids=None):
    query = db.session.query(CommunityMedia.id, CommunityMedia.reply_id, CommunityMedia.kind, CommunityMedia.status).filter_by(post_id=post_id)
    query = query.filter(CommunityMedia.reply_id.is_(None)) if reply_ids is None else query.filter(CommunityMedia.reply_id.in_(reply_ids))
    result = {}
    for row in query.order_by(CommunityMedia.position).all():
        result.setdefault(row.reply_id, []).append({'id': row.id, 'kind': row.kind, 'status': row.status})
    return result


def media_summary(prepared):
    return {'rejected': sum(row['status'] == 'rejected' for row in prepared),
            'unavailable': sum(row['status'] == 'unavailable' for row in prepared)}


def post_media_map(post_ids):
    result = {}
    rows = db.session.query(CommunityMedia.post_id, CommunityMedia.id, CommunityMedia.kind, CommunityMedia.status).filter(
        CommunityMedia.post_id.in_(post_ids), CommunityMedia.reply_id.is_(None)).order_by(CommunityMedia.position)
    for row in rows:
        result.setdefault(row.post_id, []).append({'id': row.id, 'kind': row.kind, 'status': row.status})
    return result
