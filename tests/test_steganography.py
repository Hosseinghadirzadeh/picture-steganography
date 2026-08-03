from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import steg_core as steganography  # noqa: E402


class SteganographyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary_directory.name)
        self.source = self.folder / "source.png"
        Image.new("RGBA", (180, 120), (28, 140, 210, 190)).save(self.source)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_unencrypted_unicode_message_survives_scattered_round_trip(self) -> None:
        encoded = self.folder / "encoded.png"
        message = "Hello! سلام - hidden information 🔐\nSecond line."

        steganography.hide_message(self.source, encoded, message)

        self.assertEqual(steganography.read_message(encoded), message)
        self.assertEqual(
            steganography.encryption_type_for_file(encoded),
            steganography.ENCRYPTION_NONE,
        )
        with Image.open(encoded) as result:
            self.assertEqual(result.format, "PNG")
            self.assertEqual(result.getchannel("A").getextrema(), (190, 190))

    def test_standard_password_encryption_round_trip(self) -> None:
        encoded = self.folder / "standard.png"
        message = "Standard encrypted message."
        password = "correct horse battery staple"

        steganography.hide_message(
            self.source,
            encoded,
            message,
            encryption_type=steganography.ENCRYPTION_STANDARD,
            password=password,
        )

        self.assertEqual(steganography.read_message(encoded, password), message)
        self.assertEqual(
            steganography.encryption_type_for_file(encoded),
            steganography.ENCRYPTION_STANDARD,
        )

    def test_strong_password_encryption_round_trip(self) -> None:
        encoded = self.folder / "strong.png"
        message = "Strong encrypted message with Unicode: رمز"
        password = "another strong password"

        steganography.hide_message(
            self.source,
            encoded,
            message,
            encryption_type=steganography.ENCRYPTION_STRONG,
            password=password,
        )

        self.assertEqual(steganography.read_message(encoded, password), message)

    def test_encrypted_message_requires_correct_password(self) -> None:
        encoded = self.folder / "protected.png"
        steganography.hide_message(
            self.source,
            encoded,
            "Protected",
            encryption_type=steganography.ENCRYPTION_STANDARD,
            password="right-password",
        )

        with self.assertRaises(steganography.PasswordRequiredError):
            steganography.read_message(encoded)
        with self.assertRaises(steganography.SteganographyError):
            steganography.read_message(encoded, "wrong-password")

    def test_safe_zip_preserves_and_reads_encrypted_png(self) -> None:
        encoded = self.folder / "encoded.png"
        archive_path = self.folder / "encoded_share.zip"
        message = "Share this package without image recompression."
        password = "zip-password"

        steganography.hide_message(
            self.source,
            encoded,
            message,
            encryption_type=steganography.ENCRYPTION_STANDARD,
            password=password,
        )
        steganography.create_share_archive(encoded, archive_path)

        self.assertEqual(steganography.read_message(archive_path, password), message)
        with ZipFile(archive_path) as archive:
            png_names = [name for name in archive.namelist() if name.endswith(".png")]
            self.assertEqual(len(png_names), 1)
            self.assertEqual(archive.read(png_names[0]), encoded.read_bytes())

    def test_legacy_v1_picture_remains_readable(self) -> None:
        encoded = self.folder / "legacy.png"
        message = "Message made by the old version."
        self._write_legacy_picture(encoded, message)

        self.assertEqual(steganography.read_message(encoded), message)
        self.assertEqual(
            steganography.encryption_type_for_file(encoded),
            steganography.ENCRYPTION_NONE,
        )

    def test_payload_positions_are_unique_and_span_rgb_layers(self) -> None:
        encoded = self.folder / "scattered.png"
        message = "Scatter this message across every RGB layer." * 3
        steganography.hide_message(self.source, encoded, message)

        with Image.open(encoded) as image:
            channels = image.convert("RGB").tobytes()
        header = steganography._read_sequential_bytes(  # noqa: SLF001
            channels, steganography.HEADER_SIZE
        )
        fields = struct.unpack(steganography.HEADER_FORMAT, header)
        payload_length, locator_seed = fields[3], fields[5]
        placement_key = steganography._placement_key_for_plaintext(  # noqa: SLF001
            locator_seed
        )
        positions = list(
            steganography._placement_positions(  # noqa: SLF001
                len(channels), payload_length * 8, placement_key
            )
        )

        self.assertEqual(len(positions), len(set(positions)))
        self.assertGreaterEqual(min(positions), steganography.HEADER_SIZE * 8)
        self.assertEqual({position % 3 for position in positions}, {0, 1, 2})
        self.assertGreater(max(positions) - min(positions), payload_length * 16)
    def test_payload_damage_is_detected(self) -> None:
        encoded = self.folder / "damaged.png"
        password = "damage-test-password"
        steganography.hide_message(
            self.source,
            encoded,
            "Authenticated content",
            encryption_type=steganography.ENCRYPTION_STANDARD,
            password=password,
        )

        with Image.open(encoded) as image:
            rgba = image.convert("RGBA")
        channels = bytearray(rgba.convert("RGB").tobytes())
        header = steganography._read_sequential_bytes(  # noqa: SLF001
            channels, steganography.HEADER_SIZE
        )
        fields = struct.unpack(steganography.HEADER_FORMAT, header)
        algorithm_id, locator_seed, salt = fields[1], fields[5], fields[6]
        _encryption_key, mac_key = steganography._derive_keys(  # noqa: SLF001
            password, salt, algorithm_id
        )
        placement_key = steganography._placement_key_for_encryption(  # noqa: SLF001
            mac_key, locator_seed
        )
        first_position = next(
            steganography._placement_positions(  # noqa: SLF001
                len(channels), 1, placement_key
            )
        )
        channels[first_position] ^= 1
        damaged_rgb = Image.frombytes("RGB", rgba.size, bytes(channels))
        damaged = damaged_rgb.convert("RGBA")
        damaged.putalpha(rgba.getchannel("A"))
        damaged.save(encoded, format="PNG")

        with self.assertRaises(steganography.SteganographyError):
            steganography.read_message(encoded, password)

    def test_ordinary_image_is_rejected(self) -> None:
        with self.assertRaises(steganography.SteganographyError):
            steganography.read_message(self.source)

    def test_capacity_accounts_for_header_and_encryption_tag(self) -> None:
        open_expected = (180 * 120 * 3 - steganography.HEADER_SIZE * 8) // 8
        encrypted_expected = open_expected - steganography.AUTH_TAG_SIZE
        self.assertEqual(
            steganography.capacity_in_bytes(self.source), open_expected
        )
        self.assertEqual(
            steganography.capacity_in_bytes(
                self.source, steganography.ENCRYPTION_STANDARD
            ),
            encrypted_expected,
        )

    def test_chacha20_matches_rfc_8439_block_vector(self) -> None:
        key = bytes(range(32))
        nonce = bytes.fromhex("000000090000004a00000000")
        expected = bytes.fromhex(
            "10f1e7e4d13b5915500fdd1fa32071c4"
            "c7d1f4c733c068030422aa9ac3d46c4e"
            "d2826446079faa0914c2d705d98b02a2"
            "b5129cd1de164eb9cbd083e8a2503c4e"
        )
        self.assertEqual(
            steganography._chacha20_block(key, nonce, 1),  # noqa: SLF001
            expected,
        )

    def _write_legacy_picture(self, destination: Path, message: str) -> None:
        message_bytes = message.encode("utf-8")
        header = struct.pack(
            steganography.LEGACY_HEADER_FORMAT,
            steganography.LEGACY_MAGIC,
            len(message_bytes),
            zlib.crc32(message_bytes) & 0xFFFFFFFF,
        )
        payload = header + message_bytes
        with Image.open(self.source) as image:
            rgba = image.convert("RGBA")
        channels = bytearray(rgba.convert("RGB").tobytes())
        for index, bit in enumerate(steganography._bytes_to_bits(payload)):  # noqa: SLF001
            channels[index] = (channels[index] & 0xFE) | bit
        encoded_rgb = Image.frombytes("RGB", rgba.size, bytes(channels))
        encoded = encoded_rgb.convert("RGBA")
        encoded.putalpha(rgba.getchannel("A"))
        encoded.save(destination, format="PNG")


if __name__ == "__main__":
    unittest.main()