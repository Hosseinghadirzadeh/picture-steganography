# Picture Steganography

A Windows and Android application for hiding UTF-8 text inside an image and
reading it later. Both versions start with two clear choices: write information
into a picture, or read information from an encoded picture.

The opening screen includes the memorial line:

> In the Remember of Ali Karraby

> [!IMPORTANT]
> The **No encryption** option only hides and scatters the message. Use one of
> the password-encryption profiles when confidentiality matters. The encryption
> implementation is intended for this educational application and has not been
> independently security-audited.

## Features

- Windows interface built with Tkinter and Android interface built with Kivy.
- Three selectable protection profiles:
  - **No encryption (hide only)**
  - **Password encryption - Standard**
  - **Password encryption - Strong**
- Password modes use PBKDF2-SHA256, ChaCha20 encryption, and HMAC-SHA256
  authentication. The Strong profile performs more password-derivation work and
  is slower, especially on older phones.
- Version 2 scatters payload bits through key-derived RGB channel positions
  instead of writing the full message sequentially.
- Password-protected messages derive their placement key from the password.
- Detects incorrect passwords, changed payloads, incomplete data, and ordinary
  pictures that contain no supported app signature.
- Preserves transparent images by keeping their alpha channel.
- Always saves encoded pictures as lossless PNG files.
- Creates a companion ZIP package for safe sharing as a file or document.
- Reads both encoded PNG images and safe sharing ZIP packages.
- Reads legacy `STEGv1` pictures made by the earlier app version.
- Guards file pickers, encoding, decoding, exporting, and background Android
  operations so errors are reported instead of terminating the app.
- Includes isolated Windows EXE and GitHub Actions Android APK builders.

## Requirements

- Python 3.10 or newer for running the source application.
- Pillow 10 or newer.
- Windows is required for `build_exe.bat`.
- The Android APK is built on Linux through GitHub Actions, Buildozer, or WSL.

## Run the Windows version from source

```powershell
python -m pip install -r requirements.txt
python steganography.py
```

## Hide information

1. Select **1 - Write information into a picture**.
2. Choose an image.
3. Select an encryption profile.
4. For a password profile, enter and confirm a password of at least eight
   characters.
5. Type the information to hide.
6. Press **Enter** and select the save location.

Use **Shift+Enter** to insert a new line. The app creates:

- `name_secret.png` - the encoded picture.
- `name_secret_share.zip` - a lossless sharing package.

Share encryption passwords through a separate communication channel. A forgotten
password cannot be recovered by the app.

## Read information

1. Select **2 - Read information from a picture**.
2. Choose an encoded PNG or `_share.zip` package.
3. If the message is encrypted, enter its password.
4. The authenticated hidden information is displayed.

The new decoder also recognizes unencrypted pictures created by the original
`STEGv1` release. Older app releases cannot decode the new scattered `STEGv2`
format.

## Share without destroying the message

Social networks and messaging services often resize or recompress uploaded
pictures. LSB data normally cannot survive those changes.

For WhatsApp, Telegram, Messenger, email, or similar services, send the generated
ZIP using **File** or **Document** mode. Do not send the PNG through the normal
Photo or Gallery workflow. The ZIP preserves the original PNG bytes exactly.

No image steganography method can survive every possible edit. Cropping,
resizing, screenshots, filters, format conversion, or deliberate modification
can still destroy hidden information.

## Android APK

The Android version is implemented in `main.py` and uses the same `steg_core.py`
engine as Windows. PNG and ZIP files are compatible between the two interfaces.
It uses Android's system document picker and does not request broad storage
access.

### Build with GitHub Actions

1. Upload and merge all project files, including `buildozer.spec`.
2. Open the repository's **Actions** tab.
3. Select **Build Android APK** and **Run workflow**.
4. Wait for the build to finish.
5. Open the successful workflow run.
6. Download the **PictureSteganography-Android-APK** artifact.
7. Extract the ZIP and install the `.apk` on the Android phone.

The workflow creates a debug-signed APK for direct testing. Google Play requires
a separately signed release AAB.

### Optional local Android build

Buildozer's Android toolchain requires Linux or macOS. On Windows, use WSL or the
included GitHub Actions workflow. From a supported environment:

```bash
buildozer android debug
```

The APK is placed in the `bin` directory.

## Build the Windows EXE

Double-click `build_exe.bat`, or run:

```cmd
build_exe.bat
```

The builder requires Python 3.10.1 or newer. It creates an isolated temporary
environment and removes its intermediate environment and build files afterward.
It does not upgrade packages in the main Python installation.

The finished program is created at:

```text
dist\PictureSteganography.exe
```

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

The tests cover both password profiles, Unicode messages, legacy compatibility,
keyed scattered placement, wrong passwords, tamper detection, PNG and ZIP round
trips, capacity reporting, and the RFC 8439 ChaCha20 block vector.

## How version 2 stores data

A small fixed locator header contains the `STEGv2` signature, encryption profile,
payload length, checksum, random locator seed, salt, and nonce. The payload is
then distributed across unique RGB least-significant-bit positions selected by a
key-derived start and stride. Alpha values are unchanged.

For encrypted messages, the password derives separate encryption and
authentication keys. The authentication key also derives the placement key, so
the decoder uses the password and header values to locate, authenticate, and
decrypt the payload. With no encryption, the random locator seed controls
placement but is not a security secret.