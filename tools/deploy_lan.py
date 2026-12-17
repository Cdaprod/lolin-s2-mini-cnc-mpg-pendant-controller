"""Host-side CircuitPython Web Workflow deployment; never run on the pendant."""
import argparse
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError

try:
    from . import deploy
except ImportError:
    import deploy

MAINTENANCE = b"# LAN maintenance: no application or motion commands\n"
PRIVATE = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Client:
    def __init__(self, host, password, port=80):
        addresses = {item[4][0] for item in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)}
        if len(addresses) != 1 or not all(any(ipaddress.ip_address(a) in n for n in PRIVATE) for a in addresses):
            raise deploy.DeployError("target must resolve to one private IPv4 address")
        if not password:
            raise deploy.DeployError("set MPG_API_PASSWORD")
        self.base = "http://{}:{}".format(addresses.pop(), port)
        self.auth = "Basic " + base64.b64encode((":" + password).encode()).decode()
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, method, path, data=None, missing=False):
        req = Request(self.base + path, data=data, method=method,
                      headers={"Authorization": self.auth, "Content-Type": "application/octet-stream"})
        try:
            with self.opener.open(req, timeout=15) as response:
                return response.read()
        except HTTPError as exc:
            if missing and exc.code == 404:
                return None
            raise deploy.DeployError("HTTP {} for {} {}".format(exc.code, method, path)) from None

    def get(self, path):
        return self.request("GET", "/fs/" + quote(path), missing=True)

    def put(self, path, data):
        for parent in reversed(Path(path).parents):
            if str(parent) != ".":
                directory = "/fs/" + quote(parent.as_posix()) + "/"
                if self.request("GET", directory, missing=True) is None:
                    self.request("PUT", directory, b"")
        self.request("PUT", "/fs/" + quote(path), data)
        if self.get(path) != data:
            raise deploy.DeployError("readback mismatch: " + path)

def plan(client, root):
    boot = client.get("boot_out.txt") or b""
    if not all(s in boot.lower() for s in (b"circuitpython", b"xiao", b"esp32")):
        raise deploy.DeployError("expected XIAO ESP32-S3 CircuitPython identity")
    files = deploy.runtime_files(root)
    desired = {p: (root / p).read_bytes() for p in files}
    if any(not deploy.managed_path(p) for p in files):
        raise deploy.DeployError("unsafe runtime path")
    old = {p: client.get(p) for p in files}
    if old.get("code.py") is None:
        raise deploy.DeployError("existing code.py required")
    return desired, old

def execute(client, desired, old, snapshot, commit):
    snapshot.mkdir(mode=0o700, parents=False, exist_ok=False)
    manifest = {"format": 1, "firmware_commit": commit,
                "managed_files": sorted(desired),
                "sha256": {p: hashlib.sha256(v).hexdigest() for p,v in desired.items()}}
    previous_manifest = client.get(deploy.MANIFEST_NAME)
    backup = dict(old, **{deploy.MANIFEST_NAME: previous_manifest})
    for path, data in backup.items():
        if data is not None:
            target = snapshot / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    (snapshot / "snapshot.json").write_text(json.dumps({"missing": [p for p,v in backup.items() if v is None]}))
    # Web Workflow can reload after each write. Keep a non-motion entrypoint
    # installed until all other files have been verified. Physical isolation
    # remains mandatory, including during the first and final writes.
    client.put("code.py", MAINTENANCE)
    for path, data in desired.items():
        if path != "code.py" and old[path] != data:
            client.put(path, data)
    for path, data in desired.items():
        if path != "code.py" and client.get(path) != data:
            raise deploy.DeployError("verification failed: " + path)
    client.put(deploy.MANIFEST_NAME, json.dumps(manifest).encode())
    client.put("code.py", desired["code.py"])
    for path, data in desired.items():
        if client.get(path) != data:
            raise deploy.DeployError("final verification failed: " + path)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=80)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--machine-isolated", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.apply and (not args.machine_isolated or args.snapshot is None):
            raise deploy.DeployError("apply requires physical isolation confirmation and a new snapshot directory")
        client = Client(args.host, os.environ.get("MPG_API_PASSWORD"), args.port)
        desired, old = plan(client, deploy.ROOT)
        changed = [p for p in desired if desired[p] != old[p]]
        print("Changed files:", ", ".join(changed) or "none")
        if args.verify and changed:
            raise deploy.DeployError("runtime differs from checkout")
        if args.apply and changed:
            commit = deploy.git_value("rev-parse", "HEAD")
            if commit == "unknown" or deploy.git_value("status", "--porcelain", "--untracked-files=no") != "":
                raise deploy.DeployError("clean tracked Git checkout required")
            execute(client, desired, old, args.snapshot, commit)
            print("File verification passed; physical acceptance still required")
        return 0
    except (OSError, deploy.DeployError) as exc:
        print("LAN deployment error: {}. Keep machine isolated; inspect snapshot and use USB recovery if needed.".format(exc), file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
