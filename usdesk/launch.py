import time
import webbrowser
import threading
import httpx

URL = 'http://127.0.0.1:8778/'


def running():
    try:
        with httpx.Client(trust_env=False, timeout=2) as client:
            return client.get(URL+'api/state').json().get("version")=="US 1.2"
    except (ValueError, AttributeError, httpx.HTTPError):
        return False


def open_ready():
    for _ in range(45):
        if running():
            webbrowser.open(URL)
            return
        time.sleep(.5)


if __name__=="__main__":
    if running():
        webbrowser.open(URL)
    else:
        import uvicorn
        from .server import app
        print("Self-Evolving Trader | US Paper Desk")
        print(URL, "  Press Ctrl+C to stop.")
        threading.Thread(target=open_ready,daemon=True).start()
        uvicorn.run(app,host="127.0.0.1",port=8778,access_log=False,log_level="warning",proxy_headers=False)
