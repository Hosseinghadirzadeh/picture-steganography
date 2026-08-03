"""Android interface for Picture Steganography, built with Kivy."""

from __future__ import annotations

__version__ = "2.0.0"

import os
import re
import shutil
import threading
from pathlib import Path
from typing import Callable

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import BooleanProperty, ListProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.utils import platform

from steg_core import (
    ENCRYPTION_NONE,
    ENCRYPTION_OPTIONS,
    PasswordRequiredError,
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
    """Message entry and encryption screen."""


class ReadScreen(Screen):
    """Decoded-message and password screen."""


KV = r"""
#:import dp kivy.metrics.dp

<PrimaryButton@Button>:
    size_hint_y: None
    height: dp(54)
    background_normal: ""
    background_down: ""
    background_color: (0.08, 0.45, 0.34, 1) if not self.disabled else (0.45, 0.5, 0.48, 1)
    color: 1, 1, 1, 1
    font_size: "16sp"

<SecondaryButton@Button>:
    size_hint_y: None
    height: dp(48)
    background_normal: ""
    background_down: ""
    background_color: 0.18, 0.22, 0.25, 1
    color: 1, 1, 1, 1
    font_size: "14sp"

<HeadingLabel@Label>:
    size_hint_y: None
    height: dp(56)
    color: 0.08, 0.12, 0.15, 1
    font_size: "24sp"
    bold: True
    halign: "left"
    valign: "middle"
    text_size: self.width, self.height

<BodyLabel@Label>:
    size_hint_y: None
    height: max(dp(46), self.texture_size[1] + dp(12))
    color: 0.18, 0.22, 0.25, 1
    font_size: "14sp"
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
            size_hint_y: 0.15
        HeadingLabel:
            text: "Picture Steganography"
        BodyLabel:
            text: "Choose an action. Use the safe ZIP when sharing an encoded picture."
        Widget:
            size_hint_y: 0.06
        PrimaryButton:
            text: "1 - Write information into a picture"
            disabled: app.busy
            on_release: app.choose_source("hide")
        PrimaryButton:
            text: "2 - Read information from a picture"
            disabled: app.busy
            on_release: app.choose_source("read")
        Widget:
            size_hint_y: 0.18
        BodyLabel:
            text: app.status_text
            color: 0.08, 0.45, 0.34, 1
        Label:
            size_hint_y: None
            height: dp(38)
            text: "In the Remember of Ali Karraby"
            color: 0.38, 0.38, 0.38, 1
            font_size: "13sp"
            italic: True

<WriteScreen>:
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(7)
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
        Spinner:
            id: encryption
            size_hint_y: None
            height: dp(46)
            text: app.encryption_choice
            values: app.encryption_labels
            on_text: app.set_encryption_label(self.text)
        TextInput:
            id: password
            size_hint_y: None
            height: dp(44)
            hint_text: "Password (minimum 8 characters)"
            password: True
            multiline: False
            disabled: not app.encryption_requires_password or app.busy
            font_size: "15sp"
            padding: dp(10), dp(10)
        TextInput:
            id: confirm_password
            size_hint_y: None
            height: dp(44)
            hint_text: "Confirm password"
            password: True
            multiline: False
            disabled: not app.encryption_requires_password or app.busy
            font_size: "15sp"
            padding: dp(10), dp(10)
        TextInput:
            id: message
            hint_text: "Type the information to hide"
            multiline: True
            font_size: "16sp"
            padding: dp(10), dp(10)
            background_color: 1, 1, 1, 1
            disabled: app.busy
        PrimaryButton:
            text: "Hide information"
            disabled: app.busy
            on_release: app.encode_message()
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(7)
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
        padding: dp(16)
        spacing: dp(8)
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
            id: read_password
            size_hint_y: None
            height: dp(46)
            hint_text: "Password (leave empty for unencrypted pictures)"
            password: True
            multiline: False
            font_size: "15sp"
            padding: dp(10), dp(10)
            disabled: app.busy
        PrimaryButton:
            text: "Read information"
            disabled: app.busy
            on_release: app.decode_selected()
        TextInput:
            id: result
            readonly: True
            multiline: True
            font_size: "16sp"
            padding: dp(10), dp(10)
            background_color: 1, 1, 1, 1
        SecondaryButton:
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
    encryption_labels = ListProperty([label for label, _value in ENCRYPTION_OPTIONS])
    encryption_choice = StringProperty(ENCRYPTION_OPTIONS[0][0])
    encryption_requires_password = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.title = "Picture Steganography"
        self.pending_operation = ""
        self.selected_input: Path | None = None
        self.selected_read_input: Path | None = None
        self.generated_png: Path | None = None
        self.generated_zip: Path | None = None
        self.pending_exports: dict[int, Path] = {}
        self.encryption_values = dict(ENCRYPTION_OPTIONS)

    def build(self) -> RootManager:
        return Builder.load_string(KV)

    def on_start(self) -> None:
        if ANDROID:
            try:
                activity.bind(on_activity_result=self._on_activity_result)
            except Exception as error:
                self.show_error(f"Android file access could not start.\n\n{error}")

    def on_stop(self) -> None:
        if ANDROID:
            try:
                activity.unbind(on_activity_result=self._on_activity_result)
            except Exception:
                pass

    def show_menu(self) -> None:
        self.root.current = "menu"
        self.status_text = ""
        self.busy = False

    def selected_encryption_type(self) -> str:
        return self.encryption_values.get(self.encryption_choice, ENCRYPTION_NONE)

    def set_encryption_label(self, label: str) -> None:
        if label not in self.encryption_values:
            return
        self.encryption_choice = label
        self.encryption_requires_password = (
            self.selected_encryption_type() != ENCRYPTION_NONE
        )
        if self.root is None:
            return
        screen = self.root.get_screen("write")
        if not self.encryption_requires_password:
            screen.ids.password.text = ""
            screen.ids.confirm_password.text = ""
        if self.selected_input is not None:
            self._update_capacity_text(self.selected_input)

    def choose_source(self, operation: str) -> None:
        """Open Android's document picker for an image or safe ZIP."""
        if self.busy:
            return
        self.pending_operation = operation
        if ANDROID:
            try:
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("image/*" if operation == "hide" else "*/*")
                request = (
                    OPEN_HIDE_REQUEST if operation == "hide" else OPEN_READ_REQUEST
                )
                mActivity.startActivityForResult(intent, request)
            except Exception as error:
                self.show_error(f"The Android file picker could not open.\n\n{error}")
            return

        self._choose_source_on_desktop(operation)

    def _choose_source_on_desktop(self, operation: str) -> None:
        """Development fallback for running the Kivy interface on a computer."""
        import tkinter as tk
        from tkinter import filedialog

        picker = tk.Tk()
        picker.withdraw()
        try:
            if operation == "hide":
                types = [("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp")]
            else:
                types = [("Encoded image or ZIP", "*.png *.jpg *.jpeg *.bmp *.zip")]
            filename = filedialog.askopenfilename(filetypes=types)
        finally:
            picker.destroy()
        if filename:
            self._use_selected_file(Path(filename), operation)

    def _on_activity_result(self, request_code, result_code, intent) -> None:
        try:
            self._handle_activity_result(request_code, result_code, intent)
        except Exception as error:
            self.busy = False
            self.show_error(f"Android could not process the selected file.\n\n{error}")

    def _handle_activity_result(self, request_code, result_code, intent) -> None:
        Activity = autoclass("android.app.Activity")
        if result_code != Activity.RESULT_OK or intent is None:
            self.busy = False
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
        descriptor = resolver.openFileDescriptor(uri, "wt")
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
            self._prepare_read_screen(path)

    def _capacity_description(self, path: Path) -> str:
        maximum = capacity_in_bytes(path, self.selected_encryption_type())
        return f"Selected: {path.name}\nMaximum message size: {maximum:,} UTF-8 bytes"

    def _update_capacity_text(self, path: Path) -> None:
        try:
            text = self._capacity_description(path)
        except Exception as error:
            text = f"Selected: {path.name}\nCapacity unavailable: {error}"
        self.root.get_screen("write").ids.selected_image.text = text

    def _prepare_write_screen(self, path: Path) -> None:
        try:
            capacity_in_bytes(path, self.selected_encryption_type())
        except Exception as error:
            self.show_error(f"Could not open that image.\n\n{error}")
            return

        self.selected_input = path
        self.outputs_ready = False
        self.generated_png = None
        self.generated_zip = None
        screen = self.root.get_screen("write")
        screen.ids.message.text = ""
        screen.ids.password.text = ""
        screen.ids.confirm_password.text = ""
        self._update_capacity_text(path)
        self.root.current = "write"

    def encode_message(self) -> None:
        if self.busy:
            return
        if self.selected_input is None:
            self.show_error("Choose an image first.")
            return

        screen = self.root.get_screen("write")
        message = screen.ids.message.text
        if not message.strip():
            self.show_error("Enter the information you want to hide.")
            return

        encryption_type = self.selected_encryption_type()
        password = screen.ids.password.text
        if encryption_type != ENCRYPTION_NONE:
            if len(password) < 8:
                self.show_error("Use a password with at least 8 characters.")
                return
            if password != screen.ids.confirm_password.text:
                self.show_error("The two password entries do not match.")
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
            hide_message(
                source,
                png_path,
                message,
                encryption_type=encryption_type,
                password=password,
            )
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
            "social media as a File or Document. Share an encryption password separately."
        )

    def save_generated(self, kind: str) -> None:
        if self.busy:
            return
        source = self.generated_png if kind == "png" else self.generated_zip
        if source is None:
            self.show_error("Hide a message before saving the result.")
            return

        if ANDROID:
            try:
                Intent = autoclass("android.content.Intent")
                intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                intent.setType("image/png" if kind == "png" else "application/zip")
                intent.putExtra(Intent.EXTRA_TITLE, source.name)
                request = SAVE_PNG_REQUEST if kind == "png" else SAVE_ZIP_REQUEST
                self.pending_exports[request] = source
                mActivity.startActivityForResult(intent, request)
            except Exception as error:
                self.show_error(f"The Android save dialog could not open.\n\n{error}")
            return

        self._save_generated_on_desktop(source)

    def _save_generated_on_desktop(self, source: Path) -> None:
        import tkinter as tk
        from tkinter import filedialog

        picker = tk.Tk()
        picker.withdraw()
        try:
            destination = filedialog.asksaveasfilename(initialfile=source.name)
        finally:
            picker.destroy()
        if destination:
            shutil.copy2(source, destination)
            self.show_info(f"Saved {Path(destination).name}")

    def _export_finished(self, filename: str) -> None:
        self.busy = False
        self.show_info(f"Saved {filename} successfully.")

    def _prepare_read_screen(self, path: Path) -> None:
        self.selected_read_input = path
        screen = self.root.get_screen("read")
        screen.ids.selected_file.text = f"Selected: {path.name}"
        screen.ids.read_password.text = ""
        screen.ids.result.text = "Checking the hidden information..."
        self.root.current = "read"
        self.decode_selected()

    def decode_selected(self) -> None:
        if self.busy:
            return
        if self.selected_read_input is None:
            self.show_error("Choose an encoded picture or ZIP first.")
            return

        screen = self.root.get_screen("read")
        password = screen.ids.read_password.text
        path = self.selected_read_input
        self.busy = True
        screen.ids.result.text = "Reading hidden information..."

        def finished(message: str) -> None:
            self.busy = False
            screen.ids.result.text = message

        self._run_background(
            lambda: read_message(path, password=password),
            finished,
            password_required=self._read_password_needed,
        )

    def _read_password_needed(self, message: str) -> None:
        self.busy = False
        screen = self.root.get_screen("read")
        screen.ids.result.text = message
        screen.ids.read_password.focus = True

    def _run_background(
        self,
        worker: Callable,
        success: Callable,
        password_required: Callable | None = None,
    ) -> None:
        def run() -> None:
            try:
                result = worker()
            except PasswordRequiredError as error:
                message = str(error)
                callback = password_required or self._background_failed
                Clock.schedule_once(lambda _dt: callback(message))
            except (SteganographyError, OSError, ValueError) as error:
                message = str(error)
                Clock.schedule_once(lambda _dt: self._background_failed(message))
            except Exception as error:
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
        popup = Popup(title=title, content=layout, size_hint=(0.9, 0.52))
        close_button.bind(on_release=popup.dismiss)
        popup.open()


if __name__ == "__main__":
    PictureSteganographyAndroidApp().run()