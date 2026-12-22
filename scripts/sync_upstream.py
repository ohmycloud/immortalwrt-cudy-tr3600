#!/usr/bin/env python3
"""Sync sources.json with ImmortalWrt official openwrt-25.12 and tracked dependencies.

Highlights router security commits (CVE, kernel, openssl, hostapd, firewall,
dropbear, dnsmasq, uhttpd, netifd, mt76) and optionally verifies that every
patch in patches/*.patch still applies cleanly to the updated ImmortalWrt commit.
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES_PATH = ROOT / 'sources.json'

SECURITY_RE = re.compile(
    r'\b(CVE-\d{4}-\d+|security|vuln|overflow|uaf|dos|xss|csrf|rce|priv|auth|'
    r'openssl|mbedtls|wolfssl|dropbear|hostapd|wpa|dnsmasq|firewall|nftables|'
    r'uhttpd|rpcd|kernel|linux|netifd|mt76|wireguard|tailscale|samba)\b',
    re.IGNORECASE,
)


def ls_remote(url, branch):
    out = subprocess.check_output(
        ['git', 'ls-remote', url, f'refs/heads/{branch}'],
        text=True,
    ).strip()
    if not out:
        raise SystemExit(f'Could not resolve refs/heads/{branch} on {url}')
    return out.split()[0]


def fetch_commit_summary(url, branch, old_sha, new_sha, max_commits=40):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['git', 'init', '-q'], cwd=td, check=True)
        subprocess.run(
            ['git', 'fetch', '-q', '--depth', str(max_commits + 5), url, branch],
            cwd=td,
            check=True,
        )
        # Try exact range first; fall back to recent commits if history exceeds depth
        try:
            log = subprocess.check_output(
                ['git', 'log', '--oneline', f'{old_sha}..{new_sha}'],
                cwd=td,
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
        except subprocess.CalledProcessError:
            log = subprocess.check_output(
                ['git', 'log', '--oneline', '-n', str(max_commits), 'FETCH_HEAD'],
                cwd=td,
                text=True,
            ).strip()
    lines = [line for line in log.splitlines() if line.strip()]
    security = [line for line in lines if SECURITY_RE.search(line)]
    return lines, security


def verify_patches_against(url, commit, patch_dir=None):
    patches = sorted((patch_dir or (ROOT / 'patches')).glob('*.patch'))
    if not patches:
        return
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['git', 'init', '-q'], cwd=td, check=True)
        subprocess.run(['git', 'fetch', '-q', '--depth', '1', url, commit], cwd=td, check=True)
        subprocess.run(
            ['git', '-c', 'advice.detachedHead=false', 'checkout', '-q', 'FETCH_HEAD'],
            cwd=td,
            check=True,
        )
        for patch in patches:
            res = subprocess.run(
                ['git', 'apply', '--check', str(patch)],
                cwd=td,
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                raise SystemExit(
                    f'Patch {patch.name} failed against {commit[:10]}:\n{res.stderr}'
                )
            subprocess.run(['git', 'apply', str(patch)], cwd=td, check=True)


def main():
    parser = argparse.ArgumentParser(description='Sync sources.json with official upstream repos.')
    parser.add_argument('--write', action='store_true', help='Write updated commits into sources.json')
    parser.add_argument('--check-patches', action='store_true', help='Verify patches apply to new ImmortalWrt commit')
    parser.add_argument('--report', help='Optional path to write a Markdown sync summary')
    args = parser.parse_args()

    data = json.loads(SOURCES_PATH.read_text(encoding='utf-8'))
    targets = [('immortalwrt', data['immortalwrt'])]
    for section in ('feeds', 'extra_feeds', 'external_packages'):
        for name, spec in data.get(section, {}).items():
            targets.append((f'{section}.{name}', spec))

    updates = []
    security_highlights = []

    for label, spec in targets:
        latest = ls_remote(spec['url'], spec['branch'])
        old = spec['commit']
        if latest == old:
            continue
        commits, sec = fetch_commit_summary(spec['url'], spec['branch'], old, latest)
        updates.append((label, old, latest, len(commits)))
        for line in sec[:10]:
            security_highlights.append(f'- `{label}`: {line}')
        spec['commit'] = latest
        if label == 'immortalwrt':
            spec['revision'] = f"25.12-{latest[:10]}"

    if not updates:
        print('All upstream sources are already up to date.')
        if args.report:
            Path(args.report).write_text('No upstream updates found.\n', encoding='utf-8')
        return

    if args.check_patches and any(u[0] == 'immortalwrt' for u in updates):
        print('Verifying TR3600 patches against new ImmortalWrt commit ...', flush=True)
        verify_patches_against(data['immortalwrt']['url'], data['immortalwrt']['commit'])
        print('All patches apply cleanly.')

    if args.check_patches:
        for pkg_name, spec in data.get('external_packages', {}).items():
            ext_dir = ROOT / 'patches-ext' / pkg_name
            if ext_dir.is_dir() and any(u[0] == f'external_packages.{pkg_name}' for u in updates):
                print(f'Verifying {pkg_name} patches against {spec["commit"][:10]} ...', flush=True)
                verify_patches_against(spec['url'], spec['commit'], patch_dir=ext_dir)
                print(f'All {pkg_name} patches apply cleanly.')

    if args.write:
        SOURCES_PATH.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    md = ['## 上游同步摘要（ImmortalWrt openwrt-25.12 & 核心组件）', '']
    md.append('| 仓库 | 原提交 | 新提交 | 变更数 |')
    md.append('| --- | --- | --- | ---: |')
    for label, old, new, count in updates:
        md.append(f'| `{label}` | `{old[:10]}` | `{new[:10]}` | {count} |')
    if security_highlights:
        md.extend(['', '### 重点安全与核心修复（关键词命中）', ''])
        md.extend(security_highlights)
    md.append('')
    report_text = '\n'.join(md)
    print(report_text)
    if args.report:
        Path(args.report).write_text(report_text, encoding='utf-8')


if __name__ == '__main__':
    main()
