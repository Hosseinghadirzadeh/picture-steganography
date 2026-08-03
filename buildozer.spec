[app]

title = Picture Steganography
package.name = picturesteganography
package.domain = io.github.hosseinghadirzadeh

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,txt,md
source.exclude_dirs = tests,bin,build,dist,build_hooks,__pycache__,.git,.github,.exe-build-env
source.exclude_patterns = *.pyc,*.pyo,PictureSteganography.spec

version = 2.0.0
requirements = python3,kivy==2.3.1,pillow,pyjnius

orientation = portrait
fullscreen = 0

android.api = 35
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
android.accept_sdk_license = True
android.enable_androidx = True
android.debug_artifact = apk

# Pin the Android packager so cloud builds are reproducible.
p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 1