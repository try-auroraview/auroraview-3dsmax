# AuroraView for 3ds Max

`auroraview-3dsmax` 0.1.0 is a pure Python host adapter for Autodesk 3ds Max.
It uses AuroraView Core's Max host contract, dispatcher, QtWebView and local
asset protocol. Max owns the main window, PySide binding and event loop.

## Install

Use Python 3.7 or newer. For Max 2022, use wheels compatible with its 64-bit
Windows CPython 3.7 interpreter. Stage the adapter, `auroraview[qt]>=0.5.22,<0.6.0`
and their dependencies in a directory visible on Max's Python path. The Qt
extra supplies QtPy. Use the existing Max PySide binding. Core also needs
`typing-extensions` on Python 3.7 and the WebView2 runtime on Windows.

For an offline installation, put the compatible wheels in `wheelhouse` and
run the following with an interpreter matching the target outside Max.

```powershell
python -m pip install --no-index --find-links .\wheelhouse --only-binary=:all: `
    --target .\stage\python auroraview-3dsmax==0.1.0
```

The adapter wheel contains Python code and license files. Supply the Core
native wheel separately. No user startup script or application setting is
changed by importing the package.

## Activate

```python
import auroraview_3dsmax as max_ui

max_ui.register()
owner = max_ui.get_max_main_window()
hwnd = max_ui.get_max_window_handle()
```

Importing the package loads neither Core nor a host SDK. Explicit registration
uses Core's existing `max` slot at `AdapterPriority.MAX`. Repeating it leaves
one entry. A vacant slot and Core's default Max entry are safe to use.
If a different plugin owns the slot, its priority was customized or the same
adapter is registered under another name, registration raises `RuntimeError`
and leaves those registrations intact.
`MaxHostAdapter` is built on AuroraView Core's public
`DispatcherBackedHostAdapter` and `QtHostAdapterMixin` base classes and adds
the editor's HWND and UI-thread guards. `MaxDispatcherBackend` remains lazily
re-exported from Core for compatibility. No dispatcher selection, discovery
of unrelated hosts or process-wide environment override is required.

For compatibility with Core 0.5.x, `register()` still checks whether an
existing default `max` slot belongs to Core's built-in `MaxHostAdapter`. That
lookup can be removed once Core stops registering a default `max` slot or
exposes a dedicated slot-ownership API.

Call the UI operations on Max's main thread. The adapter checks Python and
Qt thread ownership before touching native widgets. It rejects worker
calls without blocking the Max event loop. There is no fallback to a
foreground window or a separately created Qt application.

## Embed an existing frontend

```python
# Run on the Max UI thread. Keep the dock handle for the lifetime of the tool.
dock = max_ui.MaxDock("Studio Tools", "StudioToolsDock", floating=True)
try:
    view = max_ui.create_frontend(
        parent=dock.widget,
        frontend="path/to/dist/index.html",
        embed_mode="child",
        debug=False,
        context_menu=False,
        allow_file_protocol=False,
        allow_new_window=False,
        capture_file_drop=False,
    )
    dock.set_content(view)
    dock.widget.show()
    dock.widget.raise_()
except Exception:
    dock.abort()
    raise
```

`create_frontend` calls `register()` and returns the unshown Core QtWebView.
It accepts exactly one of `frontend` (an HTML file or a directory with
`index.html`), `url`, or `html`. Local files use the Core entry URL with the containing directory as
the asset root. `debug` maps to `dev_tools`. Pass `data_directory` for a
caller-owned WebView2 profile. The child constructor receives no generic
window API. Supply `api` or `bindings` only for trusted content.

For an existing Max widget, call
`view = max_ui.embed_frontend(widget, frontend="path/to/dist")`.
It attaches and shows the child, preserving the parent. It uses Core's
Qt embedding helper when available. Older 0.5.x builds can mount the same
Core view in a Qt layout directly.

`MaxDock` attaches a hidden dock to Max before creating the child. It hands
keyboard shortcuts to focused content via the native helper or the
`NoMaxAccelerators` property on Max 2022. If a composite panel needs its own
teardown, supply `on_close(handle)` to dispose `handle.content` once, including
during a failed mount or parent destruction. Without a callback, the dock
closes its content. Use `abort()` for a failed setup and `close()` for a
normal unload.

## Unload

Close each owned dock with `dock.close()`. For a borrowed parent, close the
returned child with `view.close()` and keep the parent alive. When the last
consumer unloads, call `max_ui.unregister()` to restore the previous Max
slot. It leaves a later owner's registration alone. Exit Max before removing
the adapter from the staged directory. Retain shared dependencies in use by
other tools.

The adapter uses `HostRegistry.get_entry(name)` to inspect ownership without
loading host SDKs. Upgrade Core to 0.5.22 or later in the 0.5 series before
updating this package. A lookup failure stops registration. The adapter
keeps Core's Max dispatcher and restores only its own host entry on unload.

## Build and verify

Build outside Max using a modern interpreter with the `build` frontend
(for example Python 3.12) and run `python -m build`. Install the wheel in
a clean test environment with Core. From the repository root, run
`python -B -m unittest discover -s tests -v`. The tests disable automatic
Core warmup and substitute Max objects. Install QtPy and PySide6-Essentials
for the queued callback test, which uses QCoreApplication without a GUI.

The no-SDK suite checks Core registration, thread guards, entry URLs, child
options, focus handoff and close/rollback behavior. Real Max acceptance
still requires a live main window and HWND, typing and shortcut restoration,
native WebView2 rendering, floating/docked resizing, reopen and unload.

[MIT license](LICENSE) · [Notices](NOTICE)
