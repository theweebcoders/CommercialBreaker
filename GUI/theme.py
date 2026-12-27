"""CommercialBreaker-owned Tk themes using only tkinter/ttk."""

from __future__ import annotations

from tkinter import ttk


_PALETTES = {
    "dark": {
        "background": "#1b1f24",
        "surface": "#252b33",
        "field": "#14181d",
        "foreground": "#f1f5f9",
        "muted": "#aab4c0",
        "accent": "#2f9bd1",
        "accent_active": "#47afe4",
        "border": "#46515d",
        "disabled": "#707b87",
        "selection": "#1f6f99",
    },
    "light": {
        "background": "#f3f5f7",
        "surface": "#ffffff",
        "field": "#ffffff",
        "foreground": "#17202a",
        "muted": "#596674",
        "accent": "#1778ad",
        "accent_active": "#0e6798",
        "border": "#aeb8c2",
        "disabled": "#8b949e",
        "selection": "#8ec9e8",
    },
}


def apply_theme(root, mode: str) -> None:
    """Apply a global, legible dark or light theme to TOM."""
    if mode not in _PALETTES:
        raise ValueError(f"Unknown theme mode: {mode}")
    colors = _PALETTES[mode]
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure(
        ".",
        background=colors["background"],
        foreground=colors["foreground"],
        fieldbackground=colors["field"],
        bordercolor=colors["border"],
        darkcolor=colors["border"],
        lightcolor=colors["surface"],
        focuscolor=colors["accent"],
        troughcolor=colors["surface"],
        selectbackground=colors["selection"],
        selectforeground=colors["foreground"],
    )
    style.configure("TFrame", background=colors["background"])
    style.configure("TLabel", background=colors["background"], foreground=colors["foreground"])
    style.configure("TLabelframe", background=colors["background"], bordercolor=colors["border"])
    style.configure("TLabelframe.Label", background=colors["background"], foreground=colors["foreground"])
    style.configure("TButton", background=colors["surface"], foreground=colors["foreground"], padding=(8, 5))
    style.map(
        "TButton",
        background=[("pressed", colors["accent"]), ("active", colors["accent_active"]), ("disabled", colors["background"])],
        foreground=[("disabled", colors["disabled"]), ("pressed", "#ffffff"), ("active", "#ffffff")],
    )
    for widget_style in ("TCheckbutton", "TRadiobutton"):
        style.configure(widget_style, background=colors["background"], foreground=colors["foreground"])
        style.map(
            widget_style,
            background=[("active", colors["background"])],
            foreground=[("disabled", colors["disabled"])],
            indicatorcolor=[("selected", colors["accent"]), ("!selected", colors["field"])],
        )
    for widget_style in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(widget_style, fieldbackground=colors["field"], foreground=colors["foreground"], insertcolor=colors["foreground"])
        style.map(
            widget_style,
            fieldbackground=[("readonly", colors["surface"]), ("disabled", colors["background"])],
            foreground=[("disabled", colors["disabled"]), ("readonly", colors["foreground"])],
        )
    style.configure("Treeview", background=colors["field"], fieldbackground=colors["field"], foreground=colors["foreground"])
    style.configure("Treeview.Heading", background=colors["surface"], foreground=colors["foreground"])
    style.map("Treeview", background=[("selected", colors["selection"])], foreground=[("selected", colors["foreground"])])
    style.configure("TNotebook", background=colors["background"], bordercolor=colors["border"])
    style.configure("TNotebook.Tab", background=colors["surface"], foreground=colors["foreground"])
    style.map("TNotebook.Tab", background=[("selected", colors["accent"]), ("active", colors["accent_active"])])
    style.configure("TProgressbar", background=colors["accent"], troughcolor=colors["surface"])
    style.configure("Vertical.TScrollbar", background=colors["surface"], troughcolor=colors["background"], arrowcolor=colors["foreground"])
    style.configure("Horizontal.TScrollbar", background=colors["surface"], troughcolor=colors["background"], arrowcolor=colors["foreground"])

    root.tk_setPalette(
        background=colors["background"],
        foreground=colors["foreground"],
        activeBackground=colors["accent_active"],
        activeForeground="#ffffff",
        highlightColor=colors["accent"],
        selectBackground=colors["selection"],
        selectForeground=colors["foreground"],
    )
    root.option_add("*Listbox.background", colors["field"])
    root.option_add("*Listbox.foreground", colors["foreground"])
    root.option_add("*Text.background", colors["field"])
    root.option_add("*Text.foreground", colors["foreground"])
    root.option_add("*TCombobox*Listbox.background", colors["field"])
    root.option_add("*TCombobox*Listbox.foreground", colors["foreground"])
