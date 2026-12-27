"""Helpers shared by the windows."""


def center_window(window):
    """Center the window horizontally, a bit above the middle of the screen."""
    window.update_idletasks()

    x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
    y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 3)
    window.geometry(f"+{x}+{y}")
