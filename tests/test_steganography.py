from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import steganography  # noqa: E402


class SteganographyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary_directory.name)
        self.source = self.folder / "source.png"
        Image.new("RGBA", (180, 120), (28, 140, 210, 190)).save(self.source)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_unicode_message_survives_png_round_trip(self) -> None:
        encoded = self.folder / "encoded.png"
        message = "Hello! سلام - hidden information 🔐\nSecond line."

        steganography.hide_message(self.source, encoded, message)

        self.assertEqual(steganography.read_message(encoded), message)
        with Image.open(encoded) as result:
            self.assertEqual(result.format, "PNG")
            self.assertEqual(result.getchannel("A").getextrema(), (190, 190))

    def test_safe_zip_preserves_and_reads_encoded_png(self) -> None:
        encoded = self.folder / "encoded.png"
        archive_path = self.folder / "encoded_share.zip"
        message = "Share this package without image recompression."

        steganography.hide_message(self.source, encoded, message)
        steganography.create_share_archive(encoded, archive_path)

        self.assertEqual(steganography.read_message(archive_path), message)
        with ZipFile(archive_path) as archive:
            png_names = [name for name in archive.namelist() if name.endswith(".png")]
            self.assertEqual(len(png_names), 1)
            self.assertEqual(archive.read(png_names[0]), encoded.read_bytes())

    def test_ordinary_image_is_rejected(self) -> None:
        with self.assertRaises(steganography.SteganographyError):
            steganography.read_message(self.source)

    def test_capacity_matches_rgb_lsb_storage(self) -> None:
        expected = (180 * 120 * 3 // 8) - steganography.HEADER_SIZE
        self.assertEqual(steganography.capacity_in_bytes(self.source), expected)


if __name__ == "__main__":
    unittest.main()