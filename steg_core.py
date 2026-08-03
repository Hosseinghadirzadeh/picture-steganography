"""Portable image-steganography engine shared by the desktop and Android apps."""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import struct
import zlib
from io import BytesIO
from pathlib import Path
from typing import Iterator
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from PIL import Image, UnidentifiedImageError


LEGACY_MAGIC = b"STEGv1"
LEGACY_HEADER_FORMAT = ">6sII"
LEGACY_HEADER_SIZE = struct.calcsize(LEGACY_HEADER_FORMAT)

MAGIC = b"STEGv2"
HEADER_FORMAT = ">6sBBII16s16s12s"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
AUTH_TAG_SIZE = 32

ENCRYPTION_NONE = "none"
ENCRYPTION_STANDARD = "password-standard"
ENCRYPTION_STRONG = "password-strong"
ENCRYPTION_OPTIONS = (
    ("No encryption (hide only)", ENCRYPTION_NONE),
    ("Password encryption - Standard", ENCRYPTION_STANDARD),
    ("Password encryption - Strong", ENCRYPTION_STRONG),
)

_ALGORITHM_IDS = {
    ENCRYPTION_NONE: 0,
    ENCRYPTION_STANDARD: 1,
    ENCRYPTION_STRONG: 2,
}
_ALGORITHM_NAMES = {value: key for key, value in _ALGORITHM_IDS.items()}
_KDF_ITERATIONS = {1: 200_000, 2: 600_000}
_FLAGS = 0


class SteganographyError(Exception):
    """Raised when a message cannot be hidden or read."""


class PasswordRequiredError(SteganographyError):
    """Raised when an encrypted payload cannot be read without a password."""


def _normalize_encryption_type(encryption_type: str) -> str:
    normalized = (encryption_type or ENCRYPTION_NONE).strip().lower()
    if normalized not in _ALGORITHM_IDS:
        raise SteganographyError("The selected encryption type is not supported.")
    return normalized


def _bytes_to_bits(data: bytes) -> Iterator[int]:
    """Yield each bit in data, most-significant bit first."""
    for byte in data:
        for shift in range(7, -1, -1):
            yield (byte >> shift) & 1


def _read_sequential_bytes(channels: bytes, byte_count: int) -> bytes:
    """Read bytes from sequential least-significant RGB bits."""
    required_bits = byte_count * 8
    if required_bits > len(channels):
        raise SteganographyError("The image is too small to contain hidden data.")

    result = bytearray()
    for start in range(0, required_bits, 8):
        value = 0
        for channel in channels[start : start + 8]:
            value = (value << 1) | (channel & 1)
        result.append(value)
    return bytes(result)


def _placement_positions(
    total_channels: int, payload_bits: int, placement_key: bytes
) -> Iterator[int]:
    """Yield unique, key-derived RGB channel positions for the payload."""
    header_bits = HEADER_SIZE * 8
    available = total_channels - header_bits
    if payload_bits > available or available <= 0:
        raise SteganographyError("The image is too small to contain this data.")

    digest = hashlib.sha256(
        b"STEGv2-placement"
        + placement_key
        + total_channels.to_bytes(8, "big")
    ).digest()
    start = int.from_bytes(digest[:8], "big") % available
    step = int.from_bytes(digest[8:16], "big") % available
    step = step or 1
    while math.gcd(step, available) != 1:
        step = (step + 1) % available
        step = step or 1

    for index in range(payload_bits):
        yield header_bits + ((start + index * step) % available)


def _read_scattered_bytes(
    channels: bytes, byte_count: int, placement_key: bytes
) -> bytes:
    required_bits = byte_count * 8
    result = bytearray()
    value = 0
    bits_in_value = 0
    for position in _placement_positions(
        len(channels), required_bits, placement_key
    ):
        value = (value << 1) | (channels[position] & 1)
        bits_in_value += 1
        if bits_in_value == 8:
            result.append(value)
            value = 0
            bits_in_value = 0
    return bytes(result)


def _rotate_left(value: int, amount: int) -> int:
    return ((value << amount) & 0xFFFFFFFF) | (value >> (32 - amount))


def _quarter_round(state: list[int], a: int, b: int, c: int, d: int) -> None:
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotate_left(state[d], 16)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotate_left(state[b], 12)
    state[a] = (state[a] + state[b]) & 0xFFFFFFFF
    state[d] ^= state[a]
    state[d] = _rotate_left(state[d], 8)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] ^= state[c]
    state[b] = _rotate_left(state[b], 7)


def _chacha20_block(key: bytes, nonce: bytes, counter: int) -> bytes:
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("Invalid ChaCha20 key or nonce size.")

    constants = struct.unpack("<4I", b"expand 32-byte k")
    key_words = struct.unpack("<8I", key)
    nonce_words = struct.unpack("<3I", nonce)
    initial = list(constants + key_words + (counter & 0xFFFFFFFF,) + nonce_words)
    working = initial.copy()

    for _round in range(10):
        _quarter_round(working, 0, 4, 8, 12)
        _quarter_round(working, 1, 5, 9, 13)
        _quarter_round(working, 2, 6, 10, 14)
        _quarter_round(working, 3, 7, 11, 15)
        _quarter_round(working, 0, 5, 10, 15)
        _quarter_round(working, 1, 6, 11, 12)
        _quarter_round(working, 2, 7, 8, 13)
        _quarter_round(working, 3, 4, 9, 14)

    return struct.pack(
        "<16I",
        *((working[index] + initial[index]) & 0xFFFFFFFF for index in range(16)),
    )


def _chacha20_xor(data: bytes, key: bytes, nonce: bytes) -> bytes:
    result = bytearray()
    for block_index, offset in enumerate(range(0, len(data), 64), start=1):
        key_stream = _chacha20_block(key, nonce, block_index)
        block = data[offset : offset + 64]
        result.extend(
            value ^ key_stream[index] for index, value in enumerate(block)
        )
    return bytes(result)


def _derive_keys(password: str, salt: bytes, algorithm_id: int) -> tuple[bytes, bytes]:
    if not password:
        raise PasswordRequiredError(
            "This message is encrypted. Enter the password to read it."
        )
    iterations = _KDF_ITERATIONS.get(algorithm_id)
    if iterations is None:
        raise SteganographyError("The picture uses an unsupported encryption type.")
    material = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations, dklen=64
    )
    return material[:32], material[32:]


def _placement_key_for_plaintext(locator_seed: bytes) -> bytes:
    return hashlib.sha256(b"STEGv2-open-placement" + locator_seed).digest()


def _placement_key_for_encryption(mac_key: bytes, locator_seed: bytes) -> bytes:
    return hmac.new(
        mac_key, b"STEGv2-secret-placement" + locator_seed, hashlib.sha256
    ).digest()


def capacity_in_bytes(
    image_path: str | Path, encryption_type: str = ENCRYPTION_NONE
) -> int:
    """Return the maximum UTF-8 payload size for the selected profile."""
    normalized = _normalize_encryption_type(encryption_type)
    with Image.open(image_path) as source:
        channel_count = source.width * source.height * 3
    payload_capacity = max(0, (channel_count - HEADER_SIZE * 8) // 8)
    if normalized != ENCRYPTION_NONE:
        payload_capacity = max(0, payload_capacity - AUTH_TAG_SIZE)
    return payload_capacity


def hide_message(
    input_path: str | Path,
    output_path: str | Path,
    message: str,
    encryption_type: str = ENCRYPTION_NONE,
    password: str = "",
) -> None:
    """Hide text using keyed scattered RGB-LSB placement and optional encryption."""
    normalized = _normalize_encryption_type(encryption_type)
    algorithm_id = _ALGORITHM_IDS[normalized]
    message_bytes = message.encode("utf-8")
    checksum = zlib.crc32(message_bytes) & 0xFFFFFFFF
    locator_seed = secrets.token_bytes(16)

    if algorithm_id == 0:
        salt = b"\x00" * 16
        nonce = b"\x00" * 12
        payload_length = len(message_bytes)
        header = struct.pack(
            HEADER_FORMAT,
            MAGIC,
            algorithm_id,
            _FLAGS,
            payload_length,
            checksum,
            locator_seed,
            salt,
            nonce,
        )
        payload = message_bytes
        placement_key = _placement_key_for_plaintext(locator_seed)
    else:
        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(12)
        encryption_key, mac_key = _derive_keys(password, salt, algorithm_id)
        ciphertext = _chacha20_xor(message_bytes, encryption_key, nonce)
        payload_length = len(ciphertext) + AUTH_TAG_SIZE
        header = struct.pack(
            HEADER_FORMAT,
            MAGIC,
            algorithm_id,
            _FLAGS,
            payload_length,
            checksum,
            locator_seed,
            salt,
            nonce,
        )
        authentication_tag = hmac.new(
            mac_key, header + ciphertext, hashlib.sha256
        ).digest()
        payload = ciphertext + authentication_tag
        placement_key = _placement_key_for_encryption(mac_key, locator_seed)

    with Image.open(input_path) as source:
        rgba_image = source.convert("RGBA")

    available_bits = rgba_image.width * rgba_image.height * 3
    required_bits = HEADER_SIZE * 8 + len(payload) * 8
    if required_bits > available_bits:
        maximum = capacity_in_bytes(input_path, normalized)
        raise SteganographyError(
            f"The message needs {len(message_bytes):,} bytes, but this image can "
            f"hold only {maximum:,} bytes with the selected encryption. "
            "Choose a larger image or a shorter message."
        )

    rgb_image = rgba_image.convert("RGB")
    channels = bytearray(rgb_image.tobytes())
    for index, bit in enumerate(_bytes_to_bits(header)):
        channels[index] = (channels[index] & 0xFE) | bit
    for position, bit in zip(
        _placement_positions(len(channels), len(payload) * 8, placement_key),
        _bytes_to_bits(payload),
    ):
        channels[position] = (channels[position] & 0xFE) | bit

    encoded_rgb = Image.frombytes("RGB", rgba_image.size, bytes(channels))
    encoded_image = encoded_rgb.convert("RGBA")
    encoded_image.putalpha(rgba_image.getchannel("A"))
    encoded_image.save(output_path, format="PNG", optimize=True)


def create_share_archive(
    encoded_image_path: str | Path, archive_path: str | Path
) -> None:
    """Put an encoded PNG in a lossless package for safe file sharing."""
    encoded_path = Path(encoded_image_path)
    instructions = (
        "Send this ZIP as a File or Document, not as a photo.\n"
        "Open it directly with Picture Steganography to read the hidden information.\n"
        "If the message is encrypted, the receiver also needs its password.\n"
        "The ZIP prevents social-media image compression from changing the PNG.\n"
    )
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(encoded_path, arcname=encoded_path.name)
        archive.writestr("HOW_TO_SHARE.txt", instructions)


def _decode_legacy_channels(channels: bytes) -> str:
    header = _read_sequential_bytes(channels, LEGACY_HEADER_SIZE)
    signature, data_length, expected_checksum = struct.unpack(
        LEGACY_HEADER_FORMAT, header
    )
    if signature != LEGACY_MAGIC:
        raise SteganographyError(
            "No message created by this program was found in that picture."
        )

    maximum = max(0, len(channels) // 8 - LEGACY_HEADER_SIZE)
    if data_length > maximum:
        raise SteganographyError("The hidden data is incomplete or damaged.")

    complete_data = _read_sequential_bytes(
        channels, LEGACY_HEADER_SIZE + data_length
    )
    message_bytes = complete_data[LEGACY_HEADER_SIZE:]
    actual_checksum = zlib.crc32(message_bytes) & 0xFFFFFFFF
    if actual_checksum != expected_checksum:
        raise SteganographyError("The hidden data is damaged or has been changed.")
    return _decode_utf8(message_bytes)


def _decode_utf8(message_bytes: bytes) -> str:
    try:
        return message_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SteganographyError("The hidden message is not valid UTF-8 text.") from error


def _decode_v2_channels(channels: bytes, password: str) -> str:
    header = _read_sequential_bytes(channels, HEADER_SIZE)
    (
        signature,
        algorithm_id,
        flags,
        payload_length,
        expected_checksum,
        locator_seed,
        salt,
        nonce,
    ) = struct.unpack(HEADER_FORMAT, header)

    if signature != MAGIC or flags != _FLAGS:
        raise SteganographyError(
            "No supported hidden message was found in that picture."
        )
    if algorithm_id not in _ALGORITHM_NAMES:
        raise SteganographyError("The picture uses an unsupported encryption type.")

    maximum_payload = max(0, (len(channels) - HEADER_SIZE * 8) // 8)
    if payload_length > maximum_payload:
        raise SteganographyError("The hidden data is incomplete or damaged.")

    if algorithm_id == 0:
        placement_key = _placement_key_for_plaintext(locator_seed)
        message_bytes = _read_scattered_bytes(
            channels, payload_length, placement_key
        )
    else:
        encryption_key, mac_key = _derive_keys(password, salt, algorithm_id)
        placement_key = _placement_key_for_encryption(mac_key, locator_seed)
        payload = _read_scattered_bytes(channels, payload_length, placement_key)
        if len(payload) < AUTH_TAG_SIZE:
            raise SteganographyError("The encrypted data is incomplete or damaged.")
        ciphertext = payload[:-AUTH_TAG_SIZE]
        supplied_tag = payload[-AUTH_TAG_SIZE:]
        expected_tag = hmac.new(
            mac_key, header + ciphertext, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(supplied_tag, expected_tag):
            raise SteganographyError(
                "The password is incorrect, or the hidden data is damaged."
            )
        message_bytes = _chacha20_xor(ciphertext, encryption_key, nonce)

    actual_checksum = zlib.crc32(message_bytes) & 0xFFFFFFFF
    if actual_checksum != expected_checksum:
        raise SteganographyError(
            "The password is incorrect, or the hidden data is damaged."
        )
    return _decode_utf8(message_bytes)


def _load_channels(image_path: str | Path) -> bytes:
    path = Path(image_path)
    if path.suffix.lower() == ".zip":
        try:
            with ZipFile(path, "r") as archive:
                pictures = [
                    item
                    for item in archive.infolist()
                    if not item.is_dir() and Path(item.filename).suffix.lower() == ".png"
                ]
                if not pictures:
                    raise SteganographyError(
                        "This ZIP does not contain an encoded PNG picture."
                    )
                picture = pictures[0]
                if picture.file_size > 150 * 1024 * 1024:
                    raise SteganographyError(
                        "The encoded picture in this ZIP is unexpectedly large."
                    )
                image_bytes = archive.read(picture)
        except BadZipFile as error:
            raise SteganographyError("The selected ZIP file is damaged.") from error

        try:
            with Image.open(BytesIO(image_bytes)) as source:
                return source.convert("RGB").tobytes()
        except (OSError, UnidentifiedImageError) as error:
            raise SteganographyError(
                "The ZIP does not contain a readable encoded picture."
            ) from error

    try:
        with Image.open(path) as source:
            return source.convert("RGB").tobytes()
    except (OSError, UnidentifiedImageError) as error:
        raise SteganographyError("The selected picture could not be opened.") from error


def encryption_type_for_file(image_path: str | Path) -> str:
    """Return the stored encryption profile without decoding the message."""
    channels = _load_channels(image_path)
    signature = _read_sequential_bytes(channels, 6)
    if signature == LEGACY_MAGIC:
        return ENCRYPTION_NONE
    if signature != MAGIC:
        raise SteganographyError(
            "No message created by this program was found in that picture."
        )
    header = _read_sequential_bytes(channels, HEADER_SIZE)
    algorithm_id = struct.unpack(HEADER_FORMAT, header)[1]
    try:
        return _ALGORITHM_NAMES[algorithm_id]
    except KeyError as error:
        raise SteganographyError(
            "The picture uses an unsupported encryption type."
        ) from error


def read_message(image_path: str | Path, password: str = "") -> str:
    """Read hidden information from an encoded picture or safe ZIP package."""
    channels = _load_channels(image_path)
    signature = _read_sequential_bytes(channels, 6)
    if signature == LEGACY_MAGIC:
        return _decode_legacy_channels(channels)
    if signature == MAGIC:
        return _decode_v2_channels(channels, password)
    raise SteganographyError(
        "No message created by this program was found in that picture."
    )


__all__ = [
    "AUTH_TAG_SIZE",
    "ENCRYPTION_NONE",
    "ENCRYPTION_OPTIONS",
    "ENCRYPTION_STANDARD",
    "ENCRYPTION_STRONG",
    "HEADER_FORMAT",
    "HEADER_SIZE",
    "LEGACY_HEADER_FORMAT",
    "LEGACY_HEADER_SIZE",
    "LEGACY_MAGIC",
    "MAGIC",
    "PasswordRequiredError",
    "SteganographyError",
    "capacity_in_bytes",
    "create_share_archive",
    "encryption_type_for_file",
    "hide_message",
    "read_message",
]