"""Keep tkinter discoverable when the bundled build Python cannot initialize Tk in the sandbox."""


def pre_find_module_path(_hook_api):
    # Tcl/Tk data and binaries are supplied explicitly by build_exe.bat.
    return None