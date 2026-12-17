# LAN application deployment (experimental)

Commission Web Workflow over USB first using local settings.toml: CIRCUITPY_WIFI_SSID, CIRCUITPY_WIFI_PASSWORD, CIRCUITPY_WEB_API_PASSWORD and optionally CIRCUITPY_WEB_API_PORT. Never commit credentials. HTTP Basic authentication is not encrypted: use an isolated trusted LAN, no port forwarding. Reserve the pendant IP via DHCP. Verify ESP-NOW channel coexistence before motion acceptance.

From a clean checkout, run the existing regression suite and then:

    python3 -m unittest discover -s tests
    read -rs MPG_API_PASSWORD; export MPG_API_PASSWORD
    python3 tools/deploy_lan.py --host 192.168.1.100
    python3 tools/deploy_lan.py --host 192.168.1.100 --apply --machine-isolated --snapshot ../mpg-backup-001
    python3 tools/deploy_lan.py --host 192.168.1.100 --verify
    unset MPG_API_PASSWORD

Replace the example address. Before apply, physically isolate spindle and axis drive energy, keep pendant power available, and confirm no other deployment client or USB filesystem writer is active. The flag is an operator attestation, not an electrical interlock. Do not restore machine energy until hardware acceptance.

The transport reuses the USB runtime inventory and preserves settings.toml, boot.py, unmanaged files and credentials. It snapshots touched files, writes a maintenance entrypoint, uploads changed modules, verifies bytes and writes the application entrypoint last. This is not an atomic filesystem transaction. A disconnect can leave an incomplete application; keep the machine isolated and use USB recovery. Restore snapshot files and remove only paths listed as originally missing in snapshot.json, or redeploy a known-good checkout using the existing USB tool. No automatic rollback or stale-file deletion is implemented. Verify dependencies and CircuitPython .mpy compatibility before applying; remote file verification does not prove application health.

Physical acceptance: verify display, selector, encoder, E-stop/deadman behavior, receiver watchdog, Wi-Fi/ESP-NOW coexistence and safe restart with drives isolated. Runtime OTA is out of scope.
