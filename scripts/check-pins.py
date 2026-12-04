#!/usr/bin/env python3
"""Check a coordinated checkout without building or running components."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
ROOT = Path(__file__).resolve().parents[1]
def git(path, *args):
    return subprocess.check_output(['git', '-C', str(ROOT / path), *args], text=True).strip()
def check_component_pins(index=False, parent=Path('.')):
    source = 'staged hub pin' if index else 'committed hub pin'
    entries = git(parent, 'ls-files', '--stage', '-z') if index else git(parent, 'ls-tree', '-rz', 'HEAD')
    pins = {}
    has_modules = False
    for entry in entries.split('\0'):
        if not entry:
            continue
        metadata, path = entry.split('\t', 1)
        fields = metadata.split()
        if path == '.gitmodules':
            has_modules = True
        if fields[0] == '160000':
            if index and fields[2] != '0':
                raise SystemExit('Resolve the conflicted component pin: ' + path)
            pins[path] = fields[1] if index else fields[2]
    declared = []
    if has_modules:
        blob = ':.gitmodules' if index else 'HEAD:.gitmodules'
        values = git(parent, 'config', '--null', '--blob=' + blob, '--list')
        for record in values.split('\0'):
            key, _, value = record.partition('\n')
            if key.startswith('submodule.') and key.endswith('.path'):
                declared.append(value)
    if sorted(declared) != sorted(pins):
        raise SystemExit(f'{parent}: .gitmodules paths must match the recorded gitlinks exactly')
    for path, expected in pins.items():
        component = parent / path
        if not (ROOT / component / '.git').exists():
            raise SystemExit(f'Initialize the pinned component: {component}')
        actual = git(component, 'rev-parse', 'HEAD')
        if actual != expected:
            raise SystemExit(f'Component checkout differs from {source}: {component} (expected {expected}, got {actual})')
        check_component_pins(parent=component)
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', action='store_true', help='Check staged candidate pins instead of committed hub pins')
    args = parser.parse_args()
    check_component_pins(args.index)
    installer = ROOT / 'install.py'
    if not installer.is_file() or not os.access(installer, os.X_OK):
        raise SystemExit('Top-level installer is missing or is not executable')
    if not (ROOT / 'server/scripts/install.py').is_file():
        raise SystemExit('Pinned server does not contain the terminal installer')
    if not (ROOT / 'sync/go.mod').is_file():
        raise SystemExit('Initialize/update the pinned sync submodule')
    client = git('client', 'rev-parse', 'HEAD')
    embedded = git('server', 'ls-tree', 'HEAD', 'client').split()[2]
    if client != embedded:
        raise SystemExit('Top-level client differs from the server client pin')
    bundled = ROOT / 'server/internal/audioplugin/default/haunt-plugin.zip'
    plugin = ROOT / 'audio-plugins/rnnoise/dist/haunt-plugin.zip'
    checksum = hashlib.sha256(plugin.read_bytes()).hexdigest()
    if hashlib.sha256(bundled.read_bytes()).hexdigest() != checksum:
        raise SystemExit('Server default package differs from pinned RNNoise package')
    if (plugin.parent / 'SHA256SUMS').read_text().split()[0] != checksum:
        raise SystemExit('RNNoise package checksum mismatch')
    print(json.dumps({'server': git('server', 'rev-parse', 'HEAD'), 'client': client,
                      'sync': git('sync', 'rev-parse', 'HEAD'),
                      'rnnoise': git('audio-plugins/rnnoise', 'rev-parse', 'HEAD'),
                      'client_version': json.loads((ROOT / 'client/package.json').read_text())['version'],
                      'rnnoise_sha256': checksum}, indent=2))
if __name__ == '__main__': main()
