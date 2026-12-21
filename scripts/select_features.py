#!/usr/bin/env python3
"""Select optional firmware features and rewrite the managed section of config.seed.

Examples:
  python3 scripts/select_features.py                       # reset to default features
  python3 scripts/select_features.py --only sqm wireguard  # only enable these features
  python3 scripts/select_features.py --disable samba4      # default minus samba4
  python3 scripts/select_features.py --inputs '{"tailscale": false}'
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = ROOT / 'config.seed'
FEATURES = json.loads((ROOT / 'features.json').read_text(encoding='utf-8'))

BEGIN_MARKER = '# >>> optional features, written by scripts/select_features.py'
END_MARKER = '# <<< optional features'


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ('1', 'true', 'yes', 'on'):
            return True
        if low in ('0', 'false', 'no', 'off', ''):
            return False
    raise SystemExit(f'Invalid boolean value: {value!r}')


def default_selection():
    return {name for name, spec in FEATURES.items() if spec.get('default', False)}


def resolve_dependencies(chosen):
    resolved = set(chosen)
    changed = True
    while changed:
        changed = False
        for name in list(resolved):
            for dep in FEATURES[name].get('requires', []):
                if dep not in resolved:
                    resolved.add(dep)
                    changed = True
    return resolved


def selected(seed_text):
    lines = set(seed_text.splitlines())
    enabled = set()
    for name, spec in FEATURES.items():
        if all(f'CONFIG_PACKAGE_{pkg}=y' in lines for pkg in spec['packages']):
            enabled.add(name)
    return enabled


def leaked(chosen, config_text):
    lines = set(config_text.splitlines())
    enabled_pkgs = {pkg for name in chosen for pkg in FEATURES[name]['packages']}
    found = []
    for name, spec in FEATURES.items():
        if name in chosen:
            continue
        primary = spec['packages'][0]
        if primary not in enabled_pkgs and f'CONFIG_PACKAGE_{primary}=y' in lines:
            found.append(f'{name} ({primary})')
    return found


def render_block(chosen):
    out = [BEGIN_MARKER]
    for name, spec in FEATURES.items():
        out.append(f"# {name}: {spec['title']}")
        is_on = name in chosen
        for pkg in spec['packages']:
            if is_on:
                out.append(f'CONFIG_PACKAGE_{pkg}=y')
            else:
                out.append(f'# CONFIG_PACKAGE_{pkg} is not set')
    out.append(END_MARKER)
    return '\n'.join(out)


def rewrite_seed(seed_text, chosen):
    pattern = re.compile(
        re.escape(BEGIN_MARKER) + r'.*?' + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(seed_text):
        raise SystemExit(f'Missing {BEGIN_MARKER} ... {END_MARKER} block in {SEED_PATH}')
    return pattern.sub(render_block(chosen), seed_text, count=1)


def format_summary(chosen):
    lines = [
        '机型：Cudy TR3600 v1 (R126 / MT7987B / Wi-Fi 7)',
        '固定内置：ImmortalWrt openwrt-25.12 + 双槽 A/B 升级 + 安全加固 + 7Dollar 默认主题 + Honk (含 Doona) + 风扇曲线控制',
        '可选插件：',
    ]
    for name, spec in FEATURES.items():
        mark = '[x]' if name in chosen else '[ ]'
        lines.append(f'  {mark} {name}: {spec["title"]}')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='Configure optional TR3600 firmware features.')
    parser.add_argument('--inputs', help='JSON object of workflow_dispatch boolean inputs')
    parser.add_argument('--only', nargs='*', help='Enable only the specified features')
    parser.add_argument('--enable', nargs='*', default=[], help='Enable additional features')
    parser.add_argument('--disable', nargs='*', default=[], help='Disable specific features')
    parser.add_argument('--list', action='store_true', help='Print current feature selection and exit')
    args = parser.parse_args()

    seed_text = SEED_PATH.read_text(encoding='utf-8')
    if args.list:
        print(format_summary(selected(seed_text)))
        return

    if args.inputs is not None:
        raw = json.loads(args.inputs)
        chosen = default_selection()
        for name in FEATURES:
            if name in raw:
                if parse_bool(raw[name]):
                    chosen.add(name)
                else:
                    chosen.discard(name)
    elif args.only is not None:
        unknown = [n for n in args.only if n not in FEATURES]
        if unknown:
            raise SystemExit(f'Unknown feature(s): {", ".join(unknown)}')
        chosen = set(args.only)
    else:
        chosen = default_selection()

    for name in args.enable:
        if name not in FEATURES:
            raise SystemExit(f'Unknown feature: {name}')
        chosen.add(name)
    for name in args.disable:
        if name not in FEATURES:
            raise SystemExit(f'Unknown feature: {name}')
        chosen.discard(name)

    chosen = resolve_dependencies(chosen)
    SEED_PATH.write_text(rewrite_seed(seed_text, chosen), encoding='utf-8')
    print(format_summary(chosen))


if __name__ == '__main__':
    main()
