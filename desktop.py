"""FA Hospital as a desktop program.

Run this file instead of main.py. It starts the same Flask server in the background and shows the
website inside its own window (no browser, no address bar).

Needs:  pip install pywebview
The database (MariaDB) must be running, exactly as for main.py.
"""
import threading
import time
import urllib.request

import webview                       # pip install pywebview

from main import app, PORT           # importing main.py does NOT start the server or open the browser

URL = "http://127.0.0.1:%d/" % PORT


def run_server():
    app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)


def wait_until_ready(seconds=15):
    """Wait until the server answers, so the window never opens on an error page."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(URL, timeout=1)
            return True
        except Exception:
            time.sleep(0.2)
    return False


if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()   # closes together with the window
    wait_until_ready()
    webview.create_window("FA Hospital", URL, width=1280, height=820, min_size=(900, 600))
    webview.start()
