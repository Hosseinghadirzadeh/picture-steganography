"""Portable image-steganography engine shared by the desktop and Android apps."""

from __future__ import annotations

import struct
import zlib
from io import BytesIO
from pathlib import Path
from typing import Iterator
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from PIL import Image, UnidentifiedImageError


MAGIC = b"STEGv1"
HEADER_FORMAT = ">6sII"  # signature, data length, CRC32 checksum
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)


class SteganographyError(Exception):
    """Raised when a message cannot be hidden or read."""


def _bytes_to_bits(data: bytes) -> Iterator[int]:
    """Yield each bit in data, most-significant bit first."""
    for byte in data:
        for shift in range(7, -1, -1):
            yield (byte >> shift) & 1


def _read_bytes_from_channels(channels: bytes, byte_count: int) -> bytes:
    """Read ``byte_count`` bytes from the least-significant RGB bits."""
    required_bits = byte_count * 8
    if required_bits > len(channels):
        raise SteganographyError("The image is too small to contain this data.")

    result = bytearray()
    for start in range(0, required_bits, 8):
        value = 0
        for channel in channels[start : start + 8]:
            value = (value << 1) | (channel & 1)
        result.append(value)
    return bytes(result)


def capacity_in_bytes(image_path: str | Path) -> int:
    """Return the maximum UTF-8 payload size for an image."""
    with Image.open(image_path) as source:
        pixel_count = source.width * source.height
    return max(0, (pixel_count * 3 // 8) - HEADER_SIZE)


def hide_message(
    input_path: str | Path, output_path: str | Path, message: str
) -> None:
    """Hide ``message`` in ``input_path`` and save a lossless PNG."""
    message_bytes = message.encode("utf-8")
    checksum = zlib.crc32(message_bytes) & 0xFFFFFFFF
    header = struct.pack(HEADER_FORMAT, MAGIC, len(message_bytes), checksum)
    payload = header + message_bytes

    with Image.open(input_path) as source:
        rgba_image = source.convert("RGBA")

    available_bits = rgba_image.width * rgba_image.height * 3
    required_bits = len(payload) * 8
    if required_bits > available_bits:
        maximum = max(0, available_bits // 8 - HEADER_SIZE)
        raise SteganographyError(
            f"The message needs {len(message_bytes):,} bytes, but this image can "
            f"hold only {maximum:,} bytes. Choose a larger image or a shorter message."
        )

    rgb_image = rgba_image.convert("RGB")
    channels = bytearray(rgb_image.tobytes())
    for index, bit in enumerate(_bytes_to_bits(payload)):
        channels[index] = (channels[index] & 0xFE) | bit

    encoded_rgb = Image.frombytes("RGB", rgba_image.size, bytes(channels))
    encoded_image = encoded_rgb.convert("RGBA")
    encoded_image.putalpha(rgba_image.getchannel("A"))

    # PNG is required: lossy formats such as JPEG destroy the hidden message.
    encoded_image.save(output_path, format="PNG", optimize=True)


def create_share_archive(
    encoded_image_path: str | Path, archive_path: str | Path
) -> None:
    """Put an encoded PNG in a lossless package for safe file sharing."""
    encoded_path = Path(encoded_image_path)
    instructions = (
        "Send this ZIP as a File or Document, not as a photo.\n"
        "Open it directly with Picture Steganography to read the hidden information.\n"
        "The ZIP prevents social-media image compression from changing the PNG.\n"
    )
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(encoded_path, arcname=encoded_path.name)
        archive.writestr("HOW_TO_SHARE.txt", instructions)


def _decode_channels(channels: bytes) -> str:
    """Validate and decode a message from RGB channel bytes."""
    header = _read_bytes_from_channels(channels, HEADER_SIZE)
    signature, data_length, expected_checksum = struct.unpack(HEADER_FORMAT, header)

    if signature != MAGIC:
        raise SteganographyError(
            "No message created by this program was found in that picture."
        )

    maximum = max(0, len(channels) // 8 - HEADER_SIZE)
    if data_length > maximum:
        raise SteganographyError("The hidden data is incomplete or damaged.")

    complete_data = _read_bytes_from_channels(channels, HEADER_SIZE + data_length)
    message_bytes = complete_data[HEADER_SIZE:]
    actual_checksum = zlib.crc32(message_bytes) & 0xFFFFFFFF
    if actual_checksum != expected_checksum:
        raise SteganographyError("The hidden data is damaged or has been changed.")

    try:
        return message_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SteganographyError("The hidden message is not valid UTF-8 text.") from error


def read_message(image_path: str | Path) -> str:
    """Read hidden information from an encoded picture or safe ZIP package."""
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
                channels = source.convert("RGB").tobytes()
        except (OSError, UnidentifiedImageError) as error:
            raise SteganographyError(
                "The ZIP does not contain a readable encoded picture."
            ) from error
    else:
        with Image.open(path) as source:
            channels = source.convert("RGB").tobytes()

    return _decode_channels(channels)


__all__ = [
    "HEADER_FORMAT",
    "HEADER_SIZE",
    "MAGIC",
    "SteganographyError",
    "capacity_in_bytes",
    "create_share_archive",
    "hide_message",
    "read_message",
]