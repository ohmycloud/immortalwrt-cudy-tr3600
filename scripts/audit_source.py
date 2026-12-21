#!/usr/bin/env python3
"""Scan repository tracked/source files to prevent accidental secret or personal data leaks."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {'.git', 'immortalwrt', 'dist', 'official-firmware', 'vendor', '__pycache__'}
SKIP_SUFFIXES = {'.bin', '.itb', '.zip', '.gz', '.xz', '.png', '.jpg', '.webp', '.svg', '.lmo'}

PATTERNS = [
    ('GitHub personal access token', re.compile(r'\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b')),
    ('GitHub fine-grained token', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{30,}\b')),
    ('Private key header', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')),
    ('Proxy share URI', re.compile(r'\b(vmess|vless|trojan|ss|ssr|hysteria2|tuic)://[A-Za-z0-9+/_=%@.-]{12,}')),
    ('Personal macOS/Linux/Windows path', re.compile(r'(/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\)')),
]

SELF_PATH = Path(__file__).resolve()


def audit(root=ROOT):
    root = Path(root).resolve()
    findings = []
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        if path.resolve() == SELF_PATH:
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, regex in PATTERNS:
                if regex.search(line):
                    findings.append(f'{rel.as_posix()}:{lineno}: possible {label}')
    if findings:
        msg = 'Source audit failed:\n' + '\n'.join(f'  - {item}' for item in findings)
        raise SystemExit(msg)


if __name__ == '__main__':
    audit(ROOT)
    print('Source audit passed.')
