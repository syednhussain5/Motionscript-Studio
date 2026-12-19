"""Start MotionScript Studio and open it in the browser."""
import socket
import sys
import threading
import webbrowser

try:
    import uvicorn
    from backend.app import EDITOR, app
except ImportError as error:
    sys.exit(f"Missing package: {error.name}\nInstall the requirements first:  python -m pip install -r requirements.txt")

HOST = "127.0.0.1"
# A port that common development servers do not use. On a shared port the
# browser can show a page it saved from another project instead of this one.
FIRST_PORT = 8765


def free_port(first: int = FIRST_PORT) -> int:
    """Return the first port that nothing else is using."""
    for port in range(first, first + 50):
        with socket.socket() as probe:
            try:
                probe.bind((HOST, port))
                return port
            except OSError:
                continue
    sys.exit(f"No free port found between {first} and {first + 49}.")


if __name__ == "__main__":
    if not EDITOR.is_dir():
        sys.exit("The editor is not built yet. Run:  cd frontend && npm install && npm run build")
    url = f"http://{HOST}:{free_port()}"
    print(f"MotionScript Studio is running at {url}\n"
          "Keep this window open while you use it. Close it to stop the app.\n"
          "Do not click inside this window: selecting text here pauses the app.")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=HOST, port=int(url.rsplit(":", 1)[1]), log_level="warning")
