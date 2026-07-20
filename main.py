"""Android interface for Picture Steganography, built with Kivy."""

from __future__ import annotations

__version__ = "1.0.0"

import os
import re
import shutil
import threading
from pathlib import Path
from typing import Callable

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.utils import platform

from steg_core import (
    SteganographyError,
    capacity_in_bytes,
    create_share_archive,
    hide_message,
    read_message,
)


ANDROID = platform == "android"
OPEN_HIDE_REQUEST = 4101
OPEN_READ_REQUEST = 4102
SAVE_PNG_REQUEST = 4103
SAVE_ZIP_REQUEST = 4104

if ANDROID:
    from android import activity, mActivity
    from jnius import autoclass


class RootManager(ScreenManager):
    """Top-level navigation container."""


class MenuScreen(Screen):
    """Initial two-choice screen."""


class WriteScreen(Screen):
    """Message entry and output screen."""


class ReadScreen(Screen):
    """Decoded-message screen."""


KV = r"""
#:import dp kivy.metrics.dp

<PrimaryButton@Button>:
    size_hint_y: None
    height: dp(56)
    background_normal: ""
    background_down: ""
    background_color: (0.08, 0.45, 0.34, 1) if not self.disabled else (0.45, 0.5, 0.48, 1)
    color: 1, 1, 1, 1
    font_size: "17sp"

<SecondaryButton@Button>:
    size_hint_y: None
    height: dp(50)
    background_normal: ""
    background_down: ""
    background_color: 0.18, 0.22, 0.25, 1
    color: 1, 1, 1, 1
    font_size: "15sp"

<HeadingLabel@Label>:
    size_hint_y: None
    height: dp(58)
    color: 0.08, 0.12, 0.15, 1
    font_size: "25sp"
    bold: True
    halign: "left"
    valign: "middle"
    text_size: self.width, self.height

<BodyLabel@Label>:
    size_hint_y: None
    height: max(dp(52), self.texture_size[1] + dp(14))
    color: 0.18, 0.22, 0.25, 1
    font_size: "15sp"
    halign: "left"
    valign: "middle"
    text_size: self.width, None

<MenuScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(22)
        spacing: dp(14)
        canvas.before:
            Color:
                rgba: 0.96, 0.97, 0.98, 1
            Rectangle:
                pos: self.pos
                size: self.size
        Widget:
            size_hint_y: 0.18
        HeadingLabel:
            text: "Picture Steganography"
        BodyLabel:
            text: "Choose an action. Use the safe ZIP when sending an encoded picture through social media."
        Widget:
            size_hint_y: 0.08
        PrimaryButton:
            text: "1 - Write information into a picture"
            disabled: app.busy
            on_release: app.choose_source("hide")
        PrimaryButton:
            text: "2 - Read information from a picture"
            disabled: app.busy
            on_release: app.choose_source("read")
        Widget:
            size_hint_y: 0.28
        BodyLabel:
            text: app.status_text
            color: 0.08, 0.45, 0.34, 1

<WriteScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(18)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: 0.96, 0.97, 0.98, 1
            Rectangle:
                pos: self.pos
                size: self.size
        HeadingLabel:
            text: "Hide information"
        BodyLabel:
            id: selected_image
            text: "Choose an image first."
        TextInput:
            id: message
            hint_text: "Type the information to hide"
            multiline: True
            font_size: "17sp"
            padding: dp(12), dp(12)
            background_color: 1, 1, 1, 1
            disabled: app.busy
        PrimaryButton:
            text: "Hide information"
            disabled: app.busy
            on_release: app.encode_message()
        BoxLayout:
            size_hint_y: None
            height: dp(50)
            spacing: dp(8)
            SecondaryButton:
                text: "Save encoded PNG"
                disabled: not app.outputs_ready or app.busy
                on_release: app.save_generated("png")
            SecondaryButton:
                text: "Save safe ZIP"
                disabled: not app.outputs_ready or app.busy
                on_release: app.save_generated("zip")
        SecondaryButton:
            text: "Back to menu"
            disabled: app.busy
            on_release: app.show_menu()

<ReadScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(18)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: 0.96, 0.97, 0.98, 1
            Rectangle:
                pos: self.pos
                size: self.size
        HeadingLabel:
            text: "Hidden information"
        BodyLabel:
            id: selected_file
            text: "No file selected."
        TextInput:
            id: result
            readonly: True
            multiline: True
            font_size: "17sp"
            padding: dp(12), dp(12)
            background_color: 1, 1, 1, 1
        PrimaryButton:
            text: "Choose another picture or ZIP"
            disabled: app.busy
            on_release: app.choose_source("read")
        SecondaryButton:
            text: "Back to menu"
            disabled: app.busy
            on_release: app.show_menu()

RootManager:
    MenuScreen:
        name: "menu"
    WriteScreen:
        name: "write"
    ReadScreen:
        name: "read"
"""


class PictureSteganographyAndroidApp(App):
    """Touch-friendly Android application using the system document picker."""

    busy = BooleanProperty(False)
    outputs_ready = BooleanProperty(False)
    status_text = StringProperty("")

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.title = "Picture Steganography"
        self.pending_operation = ""
        self.selected_input: Path | None = None
        self.generated_png: Path | None = None
        self.generated_zip: Path | None = None
        self.pending_exports: dict[int, Path] = {}

    def build(self) -> RootManager:
        return Builder.load_string(KV)

    def on_start(self) -> None:
        if ANDROID:
            activity.bind(on_activity_result=self._on_activity_result)

    def on_stop(self) -> None:
        if ANDROID:
            activity.unbind(on_activity_result=self._on_activity_result)

    def show_menu(self) -> None:
        self.root.current = "menu"
        self.status_text = ""
        self.busy = False

    def choose_source(self, operation: str) -> None:
        """Open Android's document picker for an image or safe ZIP."""
        self.pending_operation = operation
        if ANDROID:
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("image/*" if operation == "hide" else "*/*")
            request = OPEN_HIDE_REQUEST if operation == "hide" else OPEN_READ_REQUEST
            mActivity.startActivityForResult(intent, request)
            return

        self._choose_source_on_desktop(operation)

    def _choose_source_on_desktop(self, operation: str) -> None:
        """Development fallback for running the Kivy interface on a computer."""
        import tkinter as tk
        from tkinter import filedialog

        picker = tk.Tk()
        picker.withdraw()
        if operation == "hide":
            types = [("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp")]
        else:
            types = [("Encoded image or ZIP", "*.png *.jpg *.jpeg *.bmp *.zip")]
        filename = filedialog.askopenfilename(filetypes=types)
        picker.destroy()
        if filename:
            self._use_selected_file(Path(filename), operation)

    def _on_activity_result(self, request_code, result_code, intent) -> None:
        """Receive a URI selected by Android's Storage Access Framework."""
        Activity = autoclass("android.app.Activity")
        if result_code != Activity.RESULT_OK or intent is None:
            return

        uri = intent.getData()
        if uri is None:
            self.show_error("Android did not return a usable file.")
            return

        if request_code in (OPEN_HIDE_REQUEST, OPEN_READ_REQUEST):
            operation = "hide" if request_code == OPEN_HIDE_REQUEST else "read"
            self.busy = True
            self.status_text = "Opening the selected file..."
            self._run_background(
                lambda: self._copy_uri_to_private(uri),
                lambda path: self._use_selected_file(path, operation),
            )
            return

        source = self.pending_exports.pop(request_code, None)
        if source is not None:
            self.busy = True
            self._run_background(
                lambda: self._copy_private_to_uri(source, uri),
                lambda _unused: self._export_finished(source.name),
            )

    def _display_name_for_uri(self, uri) -> str:
        resolver = mActivity.getContentResolver()
        OpenableColumns = autoclass("android.provider.OpenableColumns")
        cursor = resolver.query(uri, None, None, None, None)
        name = "selected_file"
        try:
            if cursor is not None and cursor.moveToFirst():
                index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if index >= 0:
                    value = cursor.getString(index)
                    if value:
                        name = str(value)
        finally:
            if cursor is not None:
                cursor.close()

        name = Path(name).name
        return re.sub(r"[^A-Za-z0-9._ -]", "_", name) or "selected_file"

    def _copy_uri_to_private(self, uri) -> Path:
        resolver = mActivity.getContentResolver()
        display_name = self._display_name_for_uri(uri)
        mime_type = str(resolver.getType(uri) or "")
        if "." not in display_name and "zip" in mime_type.lower():
            display_name += ".zip"

        target_folder = Path(self.user_data_dir) / "selected"
        target_folder.mkdir(parents=True, exist_ok=True)
        target = target_folder / display_name
        descriptor = resolver.openFileDescriptor(uri, "r")
        if descriptor is None:
            raise OSError("Android could not open the selected file.")
        try:
            with os.fdopen(os.dup(descriptor.getFd()), "rb") as source:
                with target.open("wb") as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)
        finally:
            descriptor.close()
        return target

    @staticmethod
    def _copy_private_to_uri(source: Path, uri) -> None:
        resolver = mActivity.getContentResolver()
        descriptor = resolver.openFileDescriptor(uri, "w")
        if descriptor is None:
            raise OSError("Android could not create the selected file.")
        try:
            with source.open("rb") as input_file:
                with os.fdopen(os.dup(descriptor.getFd()), "wb") as output_file:
                    shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
        finally:
            descriptor.close()

    def _use_selected_file(self, path: Path, operation: str) -> None:
        self.busy = False
        self.status_text = ""
        if operation == "hide":
            self._prepare_write_screen(path)
        else:
            self._read_selected_file(path)

    def _prepare_write_screen(self, path: Path) -> None:
        try:
            maximum = capacity_in_bytes(path)
        except Exception as error:
            self.show_error(f"Could not open that image.\n\n{error}")
            return

        self.selected_input = path
        self.outputs_ready = False
        self.generated_png = None
        self.generated_zip = None
        screen = self.root.get_screen("write")
        screen.ids.selected_image.text = (
            f"Selected: {path.name}\nMaximum message size: {maximum:,} UTF-8 bytes"
        )
        screen.ids.message.text = ""
        self.root.current = "write"

    def encode_message(self) -> None:
        if self.selected_input is None:
            self.show_error("Choose an image first.")
            return

        message = self.root.get_screen("write").ids.message.text
        if not message:
            self.show_error("Enter the information you want to hide.")
            return

        self.busy = True
        self.outputs_ready = False
        source = self.selected_input

        def worker() -> tuple[Path, Path]:
            output_folder = Path(self.user_data_dir) / "generated"
            output_folder.mkdir(parents=True, exist_ok=True)
            safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_", source.stem) or "picture"
            png_path = output_folder / f"{safe_stem}_secret.png"
            zip_path = output_folder / f"{safe_stem}_secret_share.zip"
            hide_message(source, png_path, message)
            create_share_archive(png_path, zip_path)
            return png_path, zip_path

        self._run_background(worker, self._encoding_finished)

    def _encoding_finished(self, outputs: tuple[Path, Path]) -> None:
        self.generated_png, self.generated_zip = outputs
        self.outputs_ready = True
        self.busy = False
        self.show_info(
            "Information hidden successfully.\n\n"
            "Save the PNG for lossless use, or save the ZIP when sharing through "
            "social media as a File or Document."
        )

    def save_generated(self, kind: str) -> None:
        source = self.generated_png if kind == "png" else self.generated_zip
        if source is None:
            self.show_error("Hide a message before saving the result.")
            return

        if ANDROID:
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("image/png" if kind == "png" else "application/zip")
            intent.putExtra(Intent.EXTRA_TITLE, source.name)
            request = SAVE_PNG_REQUEST if kind == "png" else SAVE_ZIP_REQUEST
            self.pending_exports[request] = source
            mActivity.startActivityForResult(intent, request)
            return

        self._save_generated_on_desktop(source)

    def _save_generated_on_desktop(self, source: Path) -> None:
        import tkinter as tk
        from tkinter import filedialog

        picker = tk.Tk()
        picker.withdraw()
        destination = filedialog.asksaveasfilename(initialfile=source.name)
        picker.destroy()
        if destination:
            shutil.copy2(source, destination)
            self.show_info(f"Saved {Path(destination).name}")

    def _export_finished(self, filename: str) -> None:
        self.busy = False
        self.show_info(f"Saved {filename} successfully.")

    def _read_selected_file(self, path: Path) -> None:
        self.busy = True
        screen = self.root.get_screen("read")
        screen.ids.selected_file.text = f"Selected: {path.name}"
        screen.ids.result.text = "Reading hidden information..."
        self.root.current = "read"

        def finished(message: str) -> None:
            self.busy = False
            screen.ids.result.text = message

        self._run_background(lambda: read_message(path), finished)

    def _run_background(self, worker: Callable, success: Callable) -> None:
        def run() -> None:
            try:
                result = worker()
            except (SteganographyError, OSError, ValueError) as error:
                message = str(error)
                Clock.schedule_once(lambda _dt: self._background_failed(message))
            except Exception as error:  # Android APIs may raise Java-backed errors.
                message = f"Unexpected error: {error}"
                Clock.schedule_once(lambda _dt: self._background_failed(message))
            else:
                Clock.schedule_once(lambda _dt: success(result))

        threading.Thread(target=run, daemon=True).start()

    def _background_failed(self, message: str) -> None:
        self.busy = False
        self.status_text = ""
        self.show_error(message)

    def show_error(self, message: str) -> None:
        self._show_popup("Could not complete the operation", message)

    def show_info(self, message: str) -> None:
        self._show_popup("Picture Steganography", message)

    @staticmethod
    def _show_popup(title: str, message: str) -> None:
        layout = BoxLayout(orientation="vertical", padding=16, spacing=12)
        label = Label(text=message, halign="left", valign="middle")
        label.bind(size=lambda widget, size: setattr(widget, "text_size", size))
        close_button = Button(text="OK", size_hint_y=None, height=50)
        layout.add_widget(label)
        layout.add_widget(close_button)
        popup = Popup(title=title, content=layout, size_hint=(0.9, 0.48))
        close_button.bind(on_release=popup.dismiss)
        popup.open()


if __name__ == "__main__":
    PictureSteganographyAndroidApp().run()