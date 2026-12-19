"""Filesystem token storage and Docker connector activation."""

import os
import stat
import tempfile


class FileTokenStore:
    # The official cloudflared image runs as distroless nonroot (GID 65532).
    def __init__(self, path: str = "/etc/cloudflared/token", *, connector_gid: int = 65532):
        self.path = path
        self.connector_gid = connector_gid

    def read(self) -> str:
        parent = os.path.dirname(self.path)
        try:
            directory = os.stat(parent)
            token_file = os.stat(self.path)
        except FileNotFoundError:
            return ""
        # Treat legacy or incorrectly permissioned tokens as needing activation,
        # even when their contents have not changed.
        if (
            directory.st_gid != self.connector_gid
            or stat.S_IMODE(directory.st_mode) != 0o750
            or token_file.st_gid != self.connector_gid
            or stat.S_IMODE(token_file.st_mode) != 0o640
        ):
            return ""
        with open(self.path, encoding="utf-8") as handle:
            return handle.read().strip()

    def write(self, token: str) -> None:
        parent = os.path.dirname(self.path)
        os.makedirs(parent, mode=0o700, exist_ok=True)
        os.chown(parent, -1, self.connector_gid)
        os.chmod(parent, 0o750)
        # Publish only a complete token with its final ownership and permissions.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=parent, delete=False) as handle:
            temporary_path = handle.name
            try:
                handle.write(token)
                handle.flush()
                os.fchown(handle.fileno(), -1, self.connector_gid)
                os.fchmod(handle.fileno(), 0o640)
                os.replace(temporary_path, self.path)
            finally:
                if os.path.exists(temporary_path):
                    os.unlink(temporary_path)


class DockerConnectorRestarter:
    def __init__(self, request):
        self.request = request

    def restart(self, name: str) -> None:
        self.request(f"/containers/{name}/restart", method="POST")
