#!/usr/bin/env python3
"""Check that ansible/files/packages.txt lists every package an Ansible role installs.

The offline repository (stage.yml) is built from that file, so a package missing
from it would make an isolated cluster fail to install. Run from anywhere:
    python3 TinySetup/tools/check-packages.py
"""
import glob
import os
import re
import sys

import yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ansible")
GROUPS = {"compute", "login", "vis", "head"}


def role_packages():
    found = set()

    def walk(node):
        if isinstance(node, dict):
            apt = node.get("ansible.builtin.apt")
            if isinstance(apt, dict) and apt.get("state") != "absent":
                name = apt.get("name")
                if isinstance(name, list):
                    found.update(x for x in name if isinstance(x, str) and "{{" not in x)
                elif isinstance(name, str) and "{{" not in name:
                    found.add(name)
                elif isinstance(name, str):
                    found.update(re.findall(r"'([a-z0-9][a-z0-9.+-]+)'", name))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in glob.glob(os.path.join(ROOT, "roles/*/tasks/*.yml")):
        walk(yaml.safe_load(open(path)))
    for path in glob.glob(os.path.join(ROOT, "roles/*/defaults/*.yml")):
        for key, value in (yaml.safe_load(open(path)) or {}).items():
            if key.endswith("packages") and isinstance(value, list):
                found.update(value)
    return found - GROUPS


def listed():
    with open(os.path.join(ROOT, "files/packages.txt")) as fh:
        return {re.sub(r"#.*", "", line).strip() for line in fh} - {""}


missing = sorted(role_packages() - listed())
if missing:
    print("Missing from ansible/files/packages.txt:", " ".join(missing))
    sys.exit(1)
print(f"ok: {len(role_packages())} role packages are all listed")
