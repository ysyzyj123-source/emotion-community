"""Shared student nickname contract, independent of account role or context."""
import re

# Chinese characters (including CJK Unified Ideographs extensions), ASCII digits/letters.
_HAN = r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]"
_PART = rf"(?:{_HAN}{{2}}|[0-9]{{2}}|[A-Za-z]{{1,6}})"
NICKNAME_PATTERN = re.compile(rf"({_PART})的({_PART})")
NICKNAME_ERROR = "昵称格式为「左侧的右侧」，每侧须为两个汉字、两位数字，或 1–6 个英文字母，不可混填"
ADMIN_NICKNAME = "系统的管理"


def valid_nickname(value):
    return isinstance(value, str) and NICKNAME_PATTERN.fullmatch(value) is not None


def letter_code(number, width=6):
    """Fixed-width base-26, useful for valid generated private aliases."""
    chars = []
    for _ in range(width):
        number, digit = divmod(number, 26)
        chars.append(chr(ord("A") + digit))
    return "".join(reversed(chars))
