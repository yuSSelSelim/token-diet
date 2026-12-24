"""Start caveman's proxy for run_kit.py and run_fresh.py."""
import os
import socket
import subprocess
import time

# "skill+proxy" copies startProxy() in caveman's trim2-bench; "shipped defaults" leaves every setting at its default.
PROXY_CONFIG = {
    "caveman (skill+proxy)": 'savings_profile: standard\ntrim_level: smart_max\nepoch_compact: "off"\ntoolschema_strip: "off"\n',
    "caveman (shipped defaults)": "",
}


def start_proxy(binary, home, config):
    home.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        addr = f"127.0.0.1:{s.getsockname()[1]}"
    (home / "caveman.yaml").write_text(
        f'mode: compress\nlisten: "{addr}"\n{config}providers:\n  anthropic:\n    base_url: "https://api.anthropic.com"\n')
    p = subprocess.Popen([binary, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**os.environ, "CAVEMAN_HOME": str(home), "CAVEMAN_RECOVERY": "mcp", "CAVEMAN_CACHE_WARM": "off"})
    for _ in range(100):
        try:
            socket.create_connection((addr.split(":")[0], int(addr.split(":")[1])), 0.2).close()
            return p, addr
        except OSError:
            time.sleep(0.1)
    p.kill()
    raise RuntimeError("caveman-proxy did not start")
