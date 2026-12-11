"""Minimal Source RCON client."""
import socket
import struct

from . import config

RconError = (OSError, RuntimeError)

_MAX_OUTPUT = 1_000_000


def _packet(pid, ptype, body):
    data = struct.pack("<ii", pid, ptype) + body.encode("utf-8") + b"\x00\x00"
    return struct.pack("<i", len(data)) + data


def _read_exact(sock, n):
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise RuntimeError("RCON connection closed unexpectedly.")
        data += chunk
    return data


def _receive(sock):
    size = struct.unpack("<i", _read_exact(sock, 4))[0]
    if size < 10 or size > 65536:
        raise RuntimeError(f"Invalid RCON packet size: {size}")
    data = _read_exact(sock, size)
    pid, ptype = struct.unpack("<ii", data[:8])
    return pid, ptype, data[8:-2].decode("utf-8", errors="replace")


def rcon_command(host, port, password, command, timeout=10):
    with socket.create_connection((host, int(port)), timeout=timeout) as sock:
        sock.settimeout(timeout)

        sock.sendall(_packet(1, 3, password))
        while True:
            auth_id, auth_type, _ = _receive(sock)
            if auth_id == -1:
                raise RuntimeError("RCON authentication failed.")
            if auth_id == 1 and auth_type == 2:
                break

        # Send the command, then an empty command as an end-of-response marker.
        sock.sendall(_packet(2, 2, command))
        sock.sendall(_packet(3, 2, ""))

        output = []
        total_size = 0
        while True:
            response_id, _, body = _receive(sock)
            if response_id == 3:
                break
            if response_id == 2:
                output.append(body)
                total_size += len(body)
                if total_size > _MAX_OUTPUT:
                    raise RuntimeError("RCON output exceeded 1 MB.")

        return "".join(output) or "(Command sent; server returned no output.)"


def run_rcon(server, command, timeout=config.ACTION_RCON_TIMEOUT):
    """Send a command to a stored server entry."""
    if not server.get("rcon_password"):
        raise RuntimeError("Add an RCON password in server settings first.")
    return rcon_command(server["host"], server["rcon_port"], server["rcon_password"], command, timeout=timeout)
