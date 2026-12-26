"""Real-time progress feedback for the slow MikuMikuToon passes.

Blender only animates ``window_manager.progress_*`` while the UI is being
redrawn, so this helper also writes the status bar text and forces a redraw
(skipped in background mode, where there is no window to redraw).
"""

import time

import bpy

_LAST_DRAW = 0.0
_DRAW_GAP = 0.12
_STACK = []


def _window():
    try:
        return bpy.context.window_manager
    except Exception:
        return None


def begin(label, total=1, context=None):
    """Push a progress scope; nesting is allowed and the innermost one is live."""
    scope = {"label": label, "total": max(1, int(total)), "done": 0}
    _STACK.append(scope)
    window = getattr(context, "window_manager", None) or _window()
    if window is not None:
        try:
            window.progress_begin(0, 100)
        except Exception:
            pass
    _paint(scope, 0.0, force=True)
    return scope


def step(message="", advance=1):
    if not _STACK:
        return
    scope = _STACK[-1]
    scope["done"] += advance
    fraction = 100.0 * scope["done"] / scope["total"]
    _paint(scope, fraction, message=message)


def label(message):
    if not _STACK:
        return
    _paint(_STACK[-1], 100.0 * _STACK[-1]["done"] / _STACK[-1]["total"], message=message, force=True)


def reset():
    """Drop every open scope - a pass that raised must not leave the bar stuck."""
    while _STACK:
        end()


def end():
    if _STACK:
        _STACK.pop()
    if _STACK:
        return
    window = _window()
    if window is not None:
        try:
            window.progress_end()
        except Exception:
            pass
    try:
        bpy.context.workspace.status_text_set(None)
    except Exception:
        pass


def _paint(scope, fraction, message="", force=False):
    global _LAST_DRAW
    now = time.time()
    if not force and now - _LAST_DRAW < _DRAW_GAP:
        return
    _LAST_DRAW = now
    text = "%s  %d%%%s" % (scope["label"], int(max(0.0, min(100.0, fraction))),
                           ("  " + message) if message else "")
    window = _window()
    if window is not None:
        try:
            window.progress_update(fraction)
        except Exception:
            pass
    try:
        bpy.context.workspace.status_text_set(text)
    except Exception:
        pass
    if not bpy.app.background:
        try:
            bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)
        except Exception:
            pass


def wrap(function, name, total=None):
    """Decorate a long pass so it owns a progress scope for its whole run."""
    import functools

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        guess = 1
        if total is not None:
            try:
                guess = max(1, int(total(*args, **kwargs)))
            except Exception:
                guess = 1
        begin(name, guess)
        try:
            return function(*args, **kwargs)
        finally:
            end()

    return wrapper
