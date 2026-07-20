"""Hide and read UTF-8 text in images using LSB steganography.

Run this file with:
    python steganography.py

Pillow is required:
    python -m pip install Pillow
"""

from __future__ import annotations

import struct
import tkinter as tk
import zlib
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from PIL import Image, UnidentifiedImageError


MAGIC = b"STEGv1"
HEADER_FORMAT = ">6sII"  # signature, data length, CRC32 checksum
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
SUPPORTED_INPUTS = [
    ("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"),
    ("PNG files", "*.png"),
    ("All files", "*.*"),
]
READABLE_INPUTS = [
    ("Encoded pictures and ZIP", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.zip"),
    ("PNG pictures", "*.png"),
    ("Safe sharing ZIP", "*.zip"),
    ("All files", "*.*"),
]


class SteganographyError(Exception):
    """Raised when a message cannot be hidden or read."""


def _bytes_to_bits(data: bytes):
    """Yield each bit in data, most-significant bit first."""
    for byte in data:
        for shift in range(7, -1, -1):
            yield (byte >> shift) & 1


def _read_bytes_from_channels(channels: bytes, byte_count: int) -> bytes:
    """Read byte_count bytes from the least-significant RGB bits."""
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
    """Hide message in input_path and save a lossless PNG."""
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
    """Put the encoded PNG in a lossless package for safe file sharing."""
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

class SteganographyApp:
    """Desktop interface exposing the two requested operations."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Picture Steganography")
        root.geometry("650x410")
        root.minsize(520, 330)

        self.page = tk.Frame(root, padx=24, pady=24)
        self.page.pack(fill="both", expand=True)
        self.message_box: ScrolledText | None = None
        self.show_menu()

    def clear_page(self) -> None:
        """Remove every widget from the current page."""
        for widget in self.page.winfo_children():
            widget.destroy()

    def add_heading(self, title: str, description: str) -> None:
        tk.Label(
            self.page,
            text=title,
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")
        tk.Label(
            self.page,
            text=description,
            font=("Segoe UI", 10),
            wraplength=590,
            justify="left",
            pady=10,
        ).pack(anchor="w")

    def show_menu(self) -> None:
        """First page: show only the two requested choices."""
        self.clear_page()
        self.message_box = None
        self.add_heading(
            "Picture Steganography",
            "Choose one option. For social media, use the safe ZIP package created by option 1.",
        )

        tk.Button(
            self.page,
            text="1 - Write information into a picture",
            command=self.choose_picture_to_hide,
            font=("Segoe UI", 12),
            padx=18,
            pady=14,
            anchor="w",
        ).pack(fill="x", pady=(16, 10))
        tk.Button(
            self.page,
            text="2 - Read information from a picture",
            command=self.choose_picture_to_read,
            font=("Segoe UI", 12),
            padx=18,
            pady=14,
            anchor="w",
        ).pack(fill="x")

    def choose_picture_to_hide(self) -> None:
        """Ask for the carrier picture before asking for the message."""
        input_path = filedialog.askopenfilename(
            title="Choose the original picture", filetypes=SUPPORTED_INPUTS
        )
        if not input_path:
            return

        try:
            maximum = capacity_in_bytes(input_path)
        except (OSError, UnidentifiedImageError) as error:
            messagebox.showerror("Could not open picture", str(error))
            return

        self.show_message_entry(input_path, maximum)

    def show_message_entry(self, input_path: str, maximum: int) -> None:
        """Second write page: collect the message after a picture is selected."""
        self.clear_page()
        self.add_heading(
            "Write information",
            "Type the information to hide, then press Enter. "
            "Use Shift+Enter if you need a new line.",
        )

        tk.Label(
            self.page,
            text=f"Selected picture: {Path(input_path).name}",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            self.page,
            text=f"Maximum message size: {maximum:,} UTF-8 bytes",
            font=("Segoe UI", 9),
            fg="#555555",
            anchor="w",
        ).pack(fill="x", pady=(2, 8))

        self.message_box = ScrolledText(
            self.page, wrap="word", height=8, font=("Segoe UI", 11)
        )
        self.message_box.pack(fill="both", expand=True)
        self.message_box.bind(
            "<Return>", lambda _event: self.save_hidden_picture(input_path)
        )
        self.message_box.bind("<Shift-Return>", self.insert_new_line)
        self.message_box.focus_set()

        buttons = tk.Frame(self.page)
        buttons.pack(fill="x", pady=(12, 0))
        tk.Button(
            buttons,
            text="Back",
            command=self.show_menu,
            font=("Segoe UI", 10),
            padx=12,
            pady=7,
        ).pack(side="left")
        tk.Button(
            buttons,
            text="Hide and save (Enter)",
            command=lambda: self.save_hidden_picture(input_path),
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=7,
        ).pack(side="right")

    def insert_new_line(self, _event: tk.Event) -> str:
        if self.message_box is not None:
            self.message_box.insert("insert", "\n")
        return "break"

    def save_hidden_picture(self, input_path: str) -> str:
        """Save when Enter or the save button is pressed."""
        if self.message_box is None:
            return "break"
        message = self.message_box.get("1.0", "end-1c")
        if not message.strip():
            messagebox.showwarning("No information", "Type some information first.")
            return "break"

        default_name = f"{Path(input_path).stem}_secret.png"
        output_path = filedialog.asksaveasfilename(
            title="Save the picture containing the hidden information",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[("PNG image", "*.png")],
        )
        if not output_path:
            return "break"

        # Enforce a lossless extension even if another one was typed.
        output_path = str(Path(output_path).with_suffix(".png"))
        try:
            hide_message(input_path, output_path, message)
        except (OSError, UnidentifiedImageError, SteganographyError) as error:
            messagebox.showerror("Could not hide information", str(error))
            return "break"

        output = Path(output_path)
        archive_path = output.with_name(f"{output.stem}_share.zip")
        try:
            create_share_archive(output, archive_path)
        except OSError as error:
            messagebox.showwarning(
                "Safe sharing package failed",
                f"The encoded PNG was saved, but its ZIP package could not be created:\n"
                f"{error}\n\nPNG location:\n{output}",
            )
            self.show_menu()
            return "break"

        messagebox.showinfo(
            "Finished",
            "The information was hidden successfully.\n\n"
            f"Encoded picture:\n{output}\n\n"
            f"Safe sharing file:\n{archive_path}\n\n"
            "For social media, send the ZIP as a File or Document. "
            "Do not send the PNG using the normal Photo option.",
        )
        self.show_menu()
        return "break"

    def choose_picture_to_read(self) -> None:
        """Ask for a picture immediately, then show its hidden message."""
        image_path = filedialog.askopenfilename(
            title="Choose an encoded picture or safe sharing ZIP",
            filetypes=READABLE_INPUTS,
        )
        if not image_path:
            return

        try:
            message = read_message(image_path)
        except (OSError, UnidentifiedImageError, SteganographyError) as error:
            messagebox.showerror("Could not read information", str(error))
            return

        self.show_read_result(image_path, message)

    def show_read_result(self, image_path: str, message: str) -> None:
        self.clear_page()
        self.add_heading(
            "Hidden information",
            f"Information read from {Path(image_path).name}:",
        )

        result = ScrolledText(
            self.page, wrap="word", height=10, font=("Segoe UI", 11)
        )
        result.pack(fill="both", expand=True, pady=(4, 12))
        result.insert("1.0", message)
        result.configure(state="disabled")

        tk.Button(
            self.page,
            text="Back to the two options",
            command=self.show_menu,
            font=("Segoe UI", 10),
            padx=12,
            pady=7,
        ).pack(anchor="w")

def main() -> None:
    root = tk.Tk()
    SteganographyApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
