"""Run the app on both loopback addresses: IPv4 127.0.0.1 and IPv6 ::1.

    python -m app.serve [--port 8000] [--behind-tunnel]

On Windows "localhost" resolves to ::1 first. If nothing listens there, every new
connection waits about 2 seconds before falling back to IPv4, and tunnels that connect
to "localhost" (VS Code port forwarding, Dev Tunnels) stall or time out. Listening on
both loopback addresses removes that delay while staying reachable only from this computer.
"""

import argparse
import socket

import uvicorn


def loopback_sockets(port: int) -> list[socket.socket]:
    sockets = []
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            sock = socket.socket(family, socket.SOCK_STREAM)
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: stop other programs binding the same port
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, port))
            sockets.append(sock)
        except OSError as err:
            if family == socket.AF_INET:
                raise SystemExit(f"Cannot listen on {host}:{port}: {err}") from None
            print(f"IPv6 loopback unavailable ({err}); continuing on IPv4 only")
    return sockets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--behind-tunnel", action="store_true", help="trust X-Forwarded-For from the local tunnel")
    args = parser.parse_args()

    config = uvicorn.Config(
        "app.main:app",
        proxy_headers=args.behind_tunnel,
        forwarded_allow_ips="127.0.0.1,::1" if args.behind_tunnel else None,
        server_header=False,
        access_log=False,
    )
    sockets = loopback_sockets(args.port)
    print(f"Serving on http://localhost:{args.port} (127.0.0.1 and ::1, this computer only)")
    uvicorn.Server(config).run(sockets=sockets)


if __name__ == "__main__":
    main()
