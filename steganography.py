"""Windows interface for Picture Steganography."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from PIL import UnidentifiedImageError

from steg_core import (
    ENCRYPTION_NONE,
    ENCRYPTION_OPTIONS,
    PasswordRequiredError,
    SteganographyError,
    capacity_in_bytes,
    create_share_archive,
    encryption_type_for_file,
    hide_message,
    read_message,
)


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


class SteganographyApp:
    """Desktop interface for encrypted, keyed image steganography."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Picture Steganography")
        root.geometry("720x610")
        root.minsize(620, 520)
        root.report_callback_exception = self.report_callback_exception

        self.page = tk.Frame(root, padx=24, pady=24)
        self.page.pack(fill="both", expand=True)
        self.message_box: ScrolledText | None = None
        self.capacity_label: tk.Label | None = None
        self.password_entry: ttk.Entry | None = None
        self.confirm_entry: ttk.Entry | None = None
        self.operation_in_progress = False

        self.encryption_values = dict(ENCRYPTION_OPTIONS)
        self.encryption_choice = tk.StringVar(value=ENCRYPTION_OPTIONS[0][0])
        self.password_value = tk.StringVar()
        self.confirm_value = tk.StringVar()
        self.show_password_value = tk.BooleanVar(value=False)
        self.show_menu()

    def report_callback_exception(self, exc_type, value, traceback) -> None:
        """Turn unexpected Tk callback failures into a readable error dialog."""
        self.operation_in_progress = False
        self.root.configure(cursor="")
        messagebox.showerror(
            "Unexpected error",
            f"The operation could not be completed.\n\n{value}",
            parent=self.root,
        )

    def clear_page(self) -> None:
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
            wraplength=650,
            justify="left",
            pady=10,
        ).pack(anchor="w")

    def show_menu(self) -> None:
        """Opening page with the two main actions and memorial line."""
        self.clear_page()
        self.message_box = None
        self.capacity_label = None
        self.operation_in_progress = False
        self.root.configure(cursor="")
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

        tk.Label(
            self.page,
            text="In the Remember of Ali Karraby",
            font=("Segoe UI", 10, "italic"),
            fg="#666666",
        ).pack(side="bottom", pady=(24, 0))

    def choose_picture_to_hide(self) -> None:
        try:
            input_path = filedialog.askopenfilename(
                title="Choose the original picture", filetypes=SUPPORTED_INPUTS
            )
        except tk.TclError as error:
            messagebox.showerror("Could not open file chooser", str(error))
            return
        if not input_path:
            return

        try:
            capacity_in_bytes(input_path)
        except (OSError, UnidentifiedImageError, SteganographyError) as error:
            messagebox.showerror("Could not open picture", str(error))
            return

        self.show_message_entry(input_path)

    def show_message_entry(self, input_path: str) -> None:
        self.clear_page()
        self.add_heading(
            "Write information",
            "Choose an encryption profile, type the information, then press Enter. "
            "Use Shift+Enter for a new line.",
        )

        tk.Label(
            self.page,
            text=f"Selected picture: {Path(input_path).name}",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        self.capacity_label = tk.Label(
            self.page,
            font=("Segoe UI", 9),
            fg="#555555",
            anchor="w",
        )
        self.capacity_label.pack(fill="x", pady=(2, 8))

        security = ttk.LabelFrame(self.page, text="Encryption", padding=10)
        security.pack(fill="x", pady=(0, 10))
        ttk.Label(security, text="Type:").grid(row=0, column=0, sticky="w")
        selector = ttk.Combobox(
            security,
            textvariable=self.encryption_choice,
            values=[label for label, _value in ENCRYPTION_OPTIONS],
            state="readonly",
            width=34,
        )
        selector.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(8, 0))
        selector.bind(
            "<<ComboboxSelected>>",
            lambda _event: self.update_encryption_controls(input_path),
        )

        ttk.Label(security, text="Password:").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        self.password_entry = ttk.Entry(
            security, textvariable=self.password_value, show="•"
        )
        self.password_entry.grid(
            row=1, column=1, sticky="ew", padx=(8, 6), pady=(8, 0)
        )
        ttk.Label(security, text="Confirm:").grid(
            row=2, column=0, sticky="w", pady=(6, 0)
        )
        self.confirm_entry = ttk.Entry(
            security, textvariable=self.confirm_value, show="•"
        )
        self.confirm_entry.grid(
            row=2, column=1, sticky="ew", padx=(8, 6), pady=(6, 0)
        )
        ttk.Checkbutton(
            security,
            text="Show",
            variable=self.show_password_value,
            command=self.toggle_password_visibility,
        ).grid(row=1, column=2, rowspan=2, sticky="w")
        security.columnconfigure(1, weight=1)

        self.message_box = ScrolledText(
            self.page, wrap="word", height=7, font=("Segoe UI", 11)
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

        self.update_encryption_controls(input_path)

    def selected_encryption_type(self) -> str:
        return self.encryption_values.get(
            self.encryption_choice.get(), ENCRYPTION_NONE
        )

    def update_encryption_controls(self, input_path: str) -> None:
        encryption_type = self.selected_encryption_type()
        encrypted = encryption_type != ENCRYPTION_NONE
        state = "normal" if encrypted else "disabled"
        if self.password_entry is not None:
            self.password_entry.configure(state=state)
        if self.confirm_entry is not None:
            self.confirm_entry.configure(state=state)
        if not encrypted:
            self.password_value.set("")
            self.confirm_value.set("")

        if self.capacity_label is not None:
            try:
                maximum = capacity_in_bytes(input_path, encryption_type)
                self.capacity_label.configure(
                    text=f"Maximum message size: {maximum:,} UTF-8 bytes"
                )
            except (OSError, SteganographyError) as error:
                self.capacity_label.configure(text=f"Capacity unavailable: {error}")

    def toggle_password_visibility(self) -> None:
        marker = "" if self.show_password_value.get() else "•"
        if self.password_entry is not None:
            self.password_entry.configure(show=marker)
        if self.confirm_entry is not None:
            self.confirm_entry.configure(show=marker)

    def insert_new_line(self, _event: tk.Event) -> str:
        if self.message_box is not None:
            self.message_box.insert("insert", "\n")
        return "break"

    def save_hidden_picture(self, input_path: str) -> str:
        if self.operation_in_progress or self.message_box is None:
            return "break"

        message = self.message_box.get("1.0", "end-1c")
        if not message.strip():
            messagebox.showwarning("No information", "Type some information first.")
            return "break"

        encryption_type = self.selected_encryption_type()
        password = self.password_value.get()
        if encryption_type != ENCRYPTION_NONE:
            if len(password) < 8:
                messagebox.showwarning(
                    "Password too short",
                    "Use a password with at least 8 characters.",
                )
                return "break"
            if password != self.confirm_value.get():
                messagebox.showwarning(
                    "Passwords do not match",
                    "Enter the same password in both password boxes.",
                )
                return "break"

        default_name = f"{Path(input_path).stem}_secret.png"
        try:
            output_path = filedialog.asksaveasfilename(
                title="Save the picture containing the hidden information",
                defaultextension=".png",
                initialfile=default_name,
                filetypes=[("PNG image", "*.png")],
            )
        except tk.TclError as error:
            messagebox.showerror("Could not open save dialog", str(error))
            return "break"
        if not output_path:
            return "break"

        output_path = str(Path(output_path).with_suffix(".png"))
        self.operation_in_progress = True
        self.root.configure(cursor="wait")
        self.root.update_idletasks()
        try:
            hide_message(
                input_path,
                output_path,
                message,
                encryption_type=encryption_type,
                password=password,
            )
            output = Path(output_path)
            archive_path = output.with_name(f"{output.stem}_share.zip")
            create_share_archive(output, archive_path)
        except (OSError, UnidentifiedImageError, SteganographyError) as error:
            messagebox.showerror("Could not hide information", str(error))
            return "break"
        except Exception as error:
            messagebox.showerror(
                "Unexpected error", f"The files could not be created.\n\n{error}"
            )
            return "break"
        finally:
            self.operation_in_progress = False
            self.root.configure(cursor="")

        messagebox.showinfo(
            "Finished",
            "The information was hidden successfully.\n\n"
            f"Encoded picture:\n{output}\n\n"
            f"Safe sharing file:\n{archive_path}\n\n"
            "For social media, send the ZIP as a File or Document. "
            "If encryption was used, share the password separately.",
        )
        self.show_menu()
        return "break"

    def choose_picture_to_read(self) -> None:
        try:
            image_path = filedialog.askopenfilename(
                title="Choose an encoded picture or safe sharing ZIP",
                filetypes=READABLE_INPUTS,
            )
        except tk.TclError as error:
            messagebox.showerror("Could not open file chooser", str(error))
            return
        if not image_path:
            return

        try:
            encryption_type = encryption_type_for_file(image_path)
            password = ""
            if encryption_type != ENCRYPTION_NONE:
                entered = simpledialog.askstring(
                    "Encrypted message",
                    "Enter the password for this picture:",
                    show="•",
                    parent=self.root,
                )
                if entered is None:
                    return
                password = entered
            message = read_message(image_path, password=password)
        except PasswordRequiredError as error:
            messagebox.showerror("Password required", str(error))
            return
        except (OSError, UnidentifiedImageError, SteganographyError) as error:
            messagebox.showerror("Could not read information", str(error))
            return
        except Exception as error:
            messagebox.showerror(
                "Unexpected error", f"The information could not be read.\n\n{error}"
            )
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