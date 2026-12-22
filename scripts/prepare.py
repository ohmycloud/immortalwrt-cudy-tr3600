#!/usr/bin/env python3
"""Prepare the pinned ImmortalWrt openwrt-25.12 build tree for Cudy TR3600 v1.

Checks out official ImmortalWrt, applies TR3600 patches, configures official
feeds + openwrt-honk + luci-theme-7dollar + local hardware packages, overlays
hardened files/, and validates .config via `make defconfig`.

Environment variables:
  FEEDS_MIRROR   Optional GitHub mirror prefix, e.g. https://ghfast.top/
  ALLOW_EXISTING Set to 1 to skip re-cloning if immortalwrt/ already exists
"""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

from audit_source import audit
from select_features import FEATURES, leaked, selected

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'immortalwrt'
LOCK = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))

REQUIRED_CONFIGS = [
    'CONFIG_TARGET_mediatek_filogic_DEVICE_cudy_tr3600-v1=y',
    'CONFIG_TARGET_ROOTFS_SQUASHFS=y',
    'CONFIG_TARGET_ROOTFS_INITRAMFS=y',
    'CONFIG_TARGET_ROOTFS_INITRAMFS_SEPARATE=y',
    'CONFIG_KERNEL_DEBUG_INFO=y',
    '# CONFIG_KERNEL_DEBUG_INFO_REDUCED is not set',
    'CONFIG_KERNEL_DEBUG_INFO_BTF=y',
    'CONFIG_KERNEL_CGROUPS=y',
    'CONFIG_KERNEL_CGROUP_BPF=y',
    'CONFIG_KERNEL_FTRACE=y',
    'CONFIG_KERNEL_FUNCTION_TRACER=y',
    'CONFIG_KERNEL_DYNAMIC_FTRACE=y',
    'CONFIG_PACKAGE_luci-theme-7dollar=y',
    'CONFIG_PACKAGE_luci-ssl-openssl=y',
    'CONFIG_PACKAGE_honk=y',
    'CONFIG_PACKAGE_luci-app-honk=y',
    'CONFIG_PACKAGE_v2ray-geoip=y',
    'CONFIG_PACKAGE_v2ray-geosite=y',
    'CONFIG_PACKAGE_luci-app-tr3600-fan=y',
    'CONFIG_PACKAGE_uboot-envtools=y',
    'CONFIG_PACKAGE_kmod-mt7990-firmware=y',
    'CONFIG_PACKAGE_kmod-mt7996e=y',
    'CONFIG_PACKAGE_wpad-openssl=y',
]


def mirror_url(url):
    mirror = os.environ.get('FEEDS_MIRROR', '').strip()
    if mirror and url.startswith('https://github.com/'):
        return f"{mirror.rstrip('/')}/{url}"
    return url


def run(*args, cwd=SRC):
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def checkout_base(use_latest=False):
    if SRC.exists():
        raise SystemExit(f'{SRC} already exists; remove it before running prepare.py')
    base = LOCK['immortalwrt']
    SRC.mkdir(parents=True)
    run('git', 'init', '-q')
    ref = base['branch'] if use_latest else base['commit']
    run('git', 'fetch', '-q', '--depth', '1', mirror_url(base['url']), ref)
    run('git', '-c', 'advice.detachedHead=false', 'checkout', '-q', 'FETCH_HEAD')
    head_short = subprocess.check_output(
        ['git', 'rev-parse', '--short=10', 'HEAD'], cwd=SRC, text=True
    ).strip()
    revision = f"25.12-{head_short}" if use_latest else base.get('revision', f'25.12-{head_short}')
    (SRC / 'version').write_text(revision + '\n', encoding='utf-8')
    for patch in sorted((ROOT / 'patches').glob('*.patch')):
        print(f'Applying {patch.name} ...', flush=True)
        run('git', 'apply', patch)


def clone_pinned(url, ref, dest):
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    run('git', 'init', '-q', cwd=dest)
    run('git', 'fetch', '-q', '--depth', '1', mirror_url(url), ref, cwd=dest)
    run('git', '-c', 'advice.detachedHead=false', 'checkout', '-q', 'FETCH_HEAD', cwd=dest)


def install_feeds(use_latest=False):
    all_feeds = {**LOCK['feeds'], **LOCK['extra_feeds']}
    lines = []
    for name, spec in all_feeds.items():
        url = mirror_url(spec['url'])
        if use_latest:
            lines.append(f"src-git {name} {url};{spec['branch']}")
        else:
            lines.append(f"src-git {name} {url}^{spec['commit']}")
    lines.append(f"src-link tr3600 {ROOT / 'package'}")
    (SRC / 'feeds.conf').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    run('./scripts/feeds', 'update', '-a')

    # External root-Makefile packages (e.g. luci-theme-7dollar) must sit inside
    # a feed subdirectory so OpenWrt's include/scan.mk discovers them cleanly.
    for pkg_name, spec in LOCK.get('external_packages', {}).items():
        ref = spec['branch'] if use_latest else spec['commit']
        target_dir = SRC / spec['target']
        print(f'Fetching {pkg_name} ({ref[:10]}) -> {spec["target"]} ...', flush=True)
        clone_pinned(spec['url'], ref, target_dir)
        ext_patch_dir = ROOT / 'patches-ext' / pkg_name
        if ext_patch_dir.is_dir():
            for patch in sorted(ext_patch_dir.glob('*.patch')):
                print(f'Applying {pkg_name}/{patch.name} ...', flush=True)
                run('git', 'apply', patch, cwd=target_dir)

    if LOCK.get('external_packages'):
        run('./scripts/feeds', 'update', '-i')

    for name in LOCK['feeds']:
        run('./scripts/feeds', 'install', '-a', '-p', name)
    for name, spec in LOCK['extra_feeds'].items():
        run('./scripts/feeds', 'install', '-p', name, *spec['install'])
    run('./scripts/feeds', 'install', '-a', '-p', 'tr3600')


def copy_files():
    dst = SRC / 'files'
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(ROOT / 'files', dst)


def configure(seed, chosen):
    (SRC / '.config').write_text(seed, encoding='utf-8')
    run('make', 'defconfig')
    configuration = (SRC / '.config').read_text(encoding='utf-8')
    lines = set(configuration.splitlines())

    dropped = [line for line in seed.splitlines() if line.startswith('CONFIG_') and line not in lines]
    if dropped:
        raise SystemExit(f'Config options dropped by defconfig:\n  ' + '\n  '.join(dropped))

    missing = [opt for opt in REQUIRED_CONFIGS if opt not in lines]
    if missing:
        raise SystemExit(f'Missing required options after defconfig:\n  ' + '\n  '.join(missing))

    unserved = [
        name for name in [*LOCK['extra_feeds'], 'tr3600']
        if f'CONFIG_FEED_{name}=y' in lines
    ]
    if unserved:
        raise SystemExit(f'Unserved custom feeds enabled (would break apk upgrade): {unserved}')

    unwanted = leaked(chosen, configuration)
    if unwanted:
        raise SystemExit(f'Deselected features pulled back in by dependencies: {unwanted}')


def main():
    parser = argparse.ArgumentParser(description='Prepare ImmortalWrt 25.12 build tree for TR3600.')
    parser.add_argument(
        '--latest',
        action='store_true',
        help='Fetch upstream branch tips instead of pinned commits in sources.json',
    )
    args = parser.parse_args()

    audit(ROOT)
    seed = (ROOT / 'config.seed').read_text(encoding='utf-8')
    chosen = selected(seed)
    print('Target: Cudy TR3600 v1 (R126, ImmortalWrt openwrt-25.12)')
    print('Mode:', 'upstream latest branch tips' if args.latest else 'pinned commits (sources.json)')
    print('Optional features:', ', '.join(n for n in FEATURES if n in chosen) or 'none', flush=True)

    checkout_base(use_latest=args.latest)
    install_feeds(use_latest=args.latest)
    copy_files()
    configure(seed, chosen)
    print(f'Sources and .config are ready in {SRC}')


if __name__ == '__main__':
    main()
