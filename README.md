# Picture Steganography

A small Windows desktop application for hiding UTF-8 text inside an image and
reading it later. The interface starts with two clear choices: write information
into a picture, or read information from an encoded picture.

> [!IMPORTANT]
> Steganography hides the existence of a message; it does **not** encrypt it.
> Anyone with this program and the encoded picture can read the message.

## Features

- Simple two-step desktop interface built with Tkinter.
- Hides multilingual UTF-8 text using least-significant-bit steganography.
- Preserves transparent images by keeping their alpha channel.
- Adds a signature, message length, and CRC32 checksum to detect invalid or
  damaged data.
- Always saves encoded pictures as lossless PNG files.
- Creates a companion ZIP package for safe sharing as a file or document.
- Reads both encoded PNG images and the safe sharing ZIP package.
- Remains compatible with pictures created by earlier versions of this app.
- Includes an isolated Windows EXE build script.

## Requirements

- Python 3.10 or newer for running the source application.
- Pillow 10 or newer.
- Windows is required for `build_exe.bat`.

## Run from source

Clone the repository, open a terminal in its folder, and run:

```powershell
python -m pip install -r requirements.txt
python steganography.py
```

## Hide information

1. Select **1 - Write information into a picture**.
2. Choose an image from your files.
3. Type the information you want to hide.
4. Press **Enter** and choose where to save the result.

Use **Shift+Enter** to insert a new line. The app creates:

- `name_secret.png` - the encoded picture.
- `name_secret_share.zip` - a lossless sharing package.

## Read information

1. Select **2 - Read information from a picture**.
2. Choose an encoded PNG or a `_share.zip` package.
3. The validated hidden information is displayed in the application.

## Share without destroying the message

Social networks and messaging services often resize or recompress uploaded
pictures. LSB data normally cannot survive those changes.

For WhatsApp, Telegram, Messenger, email, or similar services, send the generated
ZIP using **File** or **Document** mode. Do not send the PNG through the normal
Photo or Gallery workflow. The ZIP preserves the original PNG bytes exactly.

No image steganography method can survive every possible edit. Cropping,
resizing, screenshots, filters, format conversion, or deliberate modification
can still destroy hidden information.

## Build the Windows EXE

Double-click `build_exe.bat`, or run it from Command Prompt:

```cmd
build_exe.bat
```

The builder requires Python 3.10.1 or newer because PyInstaller does not support
Python 3.10.0. It creates an isolated temporary environment, installs build tools
there without using the pip download cache, and removes intermediate files after
the build. It does not install or upgrade packages in the main Python environment.

The finished application is created at:

```text
dist\PictureSteganography.exe
```

## Run the tests

After installing `requirements.txt`, run:

```powershell
python -m unittest discover -s tests -v
```

The tests cover Unicode messages, PNG and ZIP round trips, capacity reporting,
and rejection of ordinary images that contain no app signature.

## How the data is stored

The payload contains a six-byte application signature, a four-byte message
length, a four-byte CRC32 checksum, and the UTF-8 message. Payload bits are stored
in the least-significant bits of the RGB channels. Alpha values are not changed.

This format is intended for education and casual hidden-message use, not for
high-security communications.