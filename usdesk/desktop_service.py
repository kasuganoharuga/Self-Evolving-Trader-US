"""Console-free, desktop-owned Uvicorn host. Only the launcher holds our stdin pipe."""
import socket
import sys
import threading

import uvicorn


def run(app,port):
    # Bind before starting the application's lifespan (which starts the simulation
    # worker). A second launcher losing the port race must never start that worker.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        listener.bind(("127.0.0.1",port))
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,
            access_log=False,log_level="warning",proxy_headers=False,timeout_graceful_shutdown=10))
        def watch_owner():
            # Normal exit, launcher crash and Windows shutdown all close the pipe.
            try:
                sys.stdin.buffer.read(1)
            finally:
                server.should_exit=True
        threading.Thread(target=watch_owner,daemon=True).start()
        server.run(sockets=[listener])


if __name__=="__main__":
    if sys.stdin is None or sys.stdin.isatty() or len(sys.argv)!=1:
        raise SystemExit("Start USDesk.exe instead.")
    from .server import app
    run(app,8778)
