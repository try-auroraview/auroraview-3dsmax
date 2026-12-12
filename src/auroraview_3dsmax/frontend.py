"""Construct and embed Core QtWebView children in 3ds Max."""

from pathlib import Path
from urllib.parse import quote

from .bootstrap import register
from .native import disable_max_accelerators_on_focus, require_widget


def _content(frontend, url, html):
    if sum(value is not None for value in (frontend, url, html)) != 1:
        raise ValueError("Provide exactly one of frontend, url or html.")
    if frontend is None:
        return {"url": url} if url is not None else {"html": html}

    from auroraview.utils.file_protocol import get_auroraview_entry_url

    path = Path(frontend).expanduser().resolve()
    if path.is_dir():
        path = (path / "index.html").resolve()
    if path.suffix.lower() not in (".html", ".htm") or not path.is_file():
        raise ValueError("Expected an HTML file or directory containing index.html.")
    return {"url": get_auroraview_entry_url(quote(path.name)), "asset_root": str(path.parent)}


def create_frontend(
    *,
    parent,
    frontend=None,
    url=None,
    html=None,
    api=None,
    bindings=None,
    debug=False,
    embed_mode="child",
    data_directory=None,
    **options,
):
    """Return an unshown Core QtWebView owned by an existing Max widget."""
    require_widget(parent)
    if embed_mode != "child":
        raise ValueError("3ds Max embedding requires embed_mode='child'.")
    reserved = {"mode", "window_api", "asset_root", "dev_tools"}.intersection(options)
    if reserved:
        raise TypeError("Unsupported frontend options: " + ", ".join(sorted(reserved)))
    options.update(_content(frontend, url, html))
    if data_directory is not None:
        options["data_directory"] = str(data_directory)
    calls = dict(bindings or {})
    for name, callback in calls.items():
        if not isinstance(name, str) or not name.strip() or not callable(callback):
            raise ValueError("Bindings must map non-empty method names to callables.")

    register()
    from auroraview import QtWebView

    view = QtWebView(parent=parent, embed_mode=embed_mode, dev_tools=debug, **options)
    try:
        if api is not None:
            view.bind_api(api)
        for name, callback in calls.items():
            view.bind_call(name, callback)
    except Exception:
        view.close()
        raise
    return view


def embed_frontend(target, **options):
    """Attach and show a new child in a borrowed Max widget. Return the Core view."""
    view = create_frontend(parent=target, **options)
    try:
        from auroraview.integration import qt

        disable_max_accelerators_on_focus(view)
        if hasattr(qt, "embed_in_widget"):
            return qt.embed_in_widget(target, webview=view)
        # Older 0.5.x wheels expose QtWebView but no layout helper.
        layout = target.layout()
        if layout is None:
            from qtpy.QtWidgets import QVBoxLayout

            layout = QVBoxLayout(target)
            layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        view.show()
        return view
    except Exception:
        view.close()
        raise
