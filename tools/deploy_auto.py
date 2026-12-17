"""Discover deployment targets without writing to controllers."""
import argparse
import datetime
import ipaddress
import os
from pathlib import Path
import shutil
import subprocess
import sys

try:
    from . import deploy, deploy_lan
except ImportError:
    import deploy
    import deploy_lan


def mdns_hosts():
    # avahi provides resolved host and port in its parsable output.
    if shutil.which("avahi-browse"):
        result = subprocess.run(["avahi-browse", "-rtp", "_circuitpython._tcp"],
                                capture_output=True, text=True, timeout=10)
        return sorted({(p[7], int(p[8])) for line in result.stdout.splitlines()
                       if line.startswith("=;") and len(p := line.split(";")) >= 9
                       and p[2] == "IPv4"})
    if shutil.which("dns-sd"):
        def query(args):
            try:
                return subprocess.run(["dns-sd", *args], capture_output=True,
                                      text=True, timeout=4).stdout
            except subprocess.TimeoutExpired as exc:
                return (exc.stdout or b"").decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        names = set()
        for line in query(["-B", "_circuitpython._tcp", "local."]).splitlines():
            if " Add " in line and "_circuitpython._tcp." in line:
                names.add(line.split("_circuitpython._tcp.", 1)[1].strip())
        hosts = set()
        for name in sorted(names):
            for line in query(["-L", name, "_circuitpython._tcp", "local."]).splitlines():
                if "can be reached at " in line:
                    endpoint = line.split("can be reached at ", 1)[1].split()[0]
                    host, port = endpoint.rsplit(":", 1)
                    # Bonjour SRV can resolve even when getaddrinfo(.local)
                    # times out. Use the explicit IPv4 address from dns-sd.
                    addresses = set()
                    for address_line in query(["-G", "v4", host]).splitlines():
                        if " Add " not in address_line:
                            continue
                        for word in address_line.split():
                            try:
                                address = ipaddress.IPv4Address(word)
                            except ValueError:
                                continue
                            addresses.add(str(address))
                    hosts.update((address, int(port)) for address in addresses)
                    if not addresses:
                        hosts.add((host, int(port)))
        return sorted(hosts)
    return []


def discover(args):
    targets = []
    if not args.lan:
        mounts = deploy.mounted_filesystems()
        explicit = os.environ.get("CIRCUITPY")
        candidates = [explicit] if explicit else sorted(p for p in mounts if Path(p).name.startswith("CIRCUITPY"))
        for path in candidates:
            try:
                target = deploy.validate_target(Path(path), mounts=mounts)
                targets.append(("usb", str(target), None))
            except (OSError, deploy.DeployError):
                continue
    if not args.usb:
        password = os.environ.get("MPG_API_PASSWORD")
        endpoints = [(args.host, args.port)] if args.host else mdns_hosts()
        seen = set()
        for host, port in endpoints:
            if not password:
                print("LAN candidate requires MPG_API_PASSWORD:", host, file=sys.stderr)
                continue
            try:
                client = deploy_lan.Client(host, password, port)
                uid = client.identity()
                boot = client.get("boot_out.txt") or b""
                if not all(s in boot.lower() for s in (b"circuitpython", b"xiao", b"esp32")):
                    continue
                if uid not in seen:
                    targets.append(("lan", host, port))
                    seen.add(uid)
            except (OSError, ValueError, deploy.DeployError) as exc:
                print("LAN candidate rejected: {}: {}".format(host, exc), file=sys.stderr)
                continue
    return targets


def select(targets):
    # Board model and identical firmware are not unique device identifiers.
    # Never silently equate a USB volume with a LAN endpoint.
    if len(targets) != 1:
        raise deploy.DeployError("expected one verified target; use --usb or --lan --host to disambiguate")
    return targets[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    transport = parser.add_mutually_exclusive_group()
    transport.add_argument("--usb", action="store_true")
    transport.add_argument("--lan", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    for name in ("discover", "dry-run", "apply", "verify", "rollback"):
        mode.add_argument("--" + name, action="store_true")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--machine-isolated", action="store_true")
    parser.add_argument("--runtime-only", action="store_true")
    parser.add_argument("--apply-local-settings", action="store_true")
    parser.add_argument("--apply-local-secrets", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.host:
            if args.usb:
                raise deploy.DeployError("--host requires LAN")
            args.lan = True
        if os.environ.get("CIRCUITPY") and not args.lan and not args.discover:
            args.usb = True
        targets = discover(args)
        if args.discover:
            for kind, address, port in targets:
                print(kind, address, port or "")
            return 0 if targets else 1
        kind, address, port = select(targets)
        print("Selected:", kind, address)
        if kind == "usb":
            if args.rollback:
                raise deploy.DeployError("USB rollback not implemented; use documented USB recovery")
            os.environ["CIRCUITPY"] = address
            flags = [flag for flag, enabled in (("--runtime-only", args.runtime_only),
                     ("--apply-local-settings", args.apply_local_settings),
                     ("--apply-local-secrets", args.apply_local_secrets)) if enabled]
            if args.verify:
                return deploy.main(["--verify"])
            result = deploy.main(["--dry-run", *flags])
            if result or not args.apply:
                return result
            # Explicit apply assumes the operator has isolated the machine.
            return deploy.main(flags)
        if args.apply_local_settings or args.apply_local_secrets:
            raise deploy.DeployError("LAN settings synchronization is not supported")
        flags = ["--host", address, "--port", str(port)]
        if args.verify:
            return deploy_lan.main(flags + ["--verify"])
        if not args.rollback:
            result = deploy_lan.main(flags)
            if result or not args.apply:
                return result
        if args.rollback and args.snapshot is None:
            raise deploy.DeployError("rollback requires --snapshot")
        # Explicit apply/rollback is the operator attestation; no TTY prompt.
        snapshot = args.snapshot
        if snapshot is None:
            base = Path.home() / ".mpg-deployment-snapshots"
            base.mkdir(mode=0o700, exist_ok=True)
            snapshot = base / datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        return deploy_lan.main(flags + ["--rollback" if args.rollback else "--apply",
                                       "--machine-isolated", "--snapshot", str(snapshot)])
    except (OSError, ValueError, subprocess.SubprocessError, deploy.DeployError) as exc:
        print("Discovery/deployment error:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
