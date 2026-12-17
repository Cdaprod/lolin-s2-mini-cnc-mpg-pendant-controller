# LAN application deployment (experimental)

Commission Web Workflow over USB first using local settings.toml: CIRCUITPY_WIFI_SSID, CIRCUITPY_WIFI_PASSWORD, CIRCUITPY_WEB_API_PASSWORD and optionally CIRCUITPY_WEB_API_PORT. Never commit credentials. HTTP Basic authentication is not encrypted: use an isolated trusted LAN, no port forwarding. Reserve the pendant IP via DHCP. Verify ESP-NOW channel coexistence before motion acceptance.

From a clean checkout, run the existing regression suite and then:

    python3 -m unittest discover -s tests
    read -rs MPG_API_PASSWORD; export MPG_API_PASSWORD
    ./deploy.sh --lan --host 192.168.1.100
    ./deploy.sh --lan --host 192.168.1.100 --apply --machine-isolated --snapshot ../mpg-backup-001
    ./deploy.sh --lan --host 192.168.1.100 --verify
    unset MPG_API_PASSWORD

Replace the example address. Before apply, physically isolate spindle and axis drive energy, keep pendant power available, and confirm no other deployment client or USB filesystem writer is active. Explicit --apply or --rollback assumes prior isolation; no redundant interactive prompt is required. The flag is an optional operator attestation, not an electrical interlock. Default invocation previews only. LAN aliases are deduplicated by authenticated device UID; USB/LAN identities without a common verified identifier require an explicit transport choice. Set CIRCUITPY to the mounted volume to select USB. Do not restore machine energy until hardware acceptance.

The transport reuses the USB runtime inventory and preserves settings.toml, boot.py, unmanaged files and credentials. It snapshots touched files, writes a maintenance entrypoint, uploads changed modules, verifies bytes and writes the application entrypoint last. This is not an atomic filesystem transaction. A disconnect can leave an incomplete application; keep the machine isolated and use USB recovery. Restore snapshot files and remove only paths listed as originally missing in snapshot.json, or redeploy a known-good checkout using the existing USB tool. Explicit guarded rollback is available with ./deploy.sh --lan --host ADDRESS --rollback --machine-isolated --snapshot ../mpg-backup-001. Only previously manifested runtime files are eligible for stale deletion; retired boot.py requires USB reconciliation. Automatic rollback is intentionally not attempted after connectivity loss. Snapshots bind rollback to the authenticated device UID. Verify CircuitPython .mpy compatibility before applying; remote file verification does not prove application health.

Physical acceptance: verify display, selector, encoder, E-stop/deadman behavior, receiver watchdog, Wi-Fi/ESP-NOW coexistence and safe restart with drives isolated. Runtime OTA is out of scope.
