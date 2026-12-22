#!/usr/bin/env python3
"""Unit tests verifying repository integrity, config/workflow parity, and script syntax."""
import hashlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import audit_source  # noqa: E402
import select_features  # noqa: E402


EXPECTED_VENDOR_HASHES = {
    'vendor/Develop_files_for_TR3600/readme.txt': 'a4d745fa9d9ad5beaa2ee40bcbf057ef0f3b5ff91408fe7f9fadc8c6b40e6eb7',
    'vendor/Develop_files_for_TR3600/999-ubi-add-configurable-rootdev.patch': 'b5afa74d34ff2786aec41127363f539b036eef20192ee002555a9cdc53713665',
    'vendor/Develop_files_for_TR3600/TR3600v1_dts/R126.dts': 'fd6e5d9b8b5733abdb312f461d34c22b9e121e9f76a7c6c61b9bcd682c95246a',
}


class RepoIntegrityTests(unittest.TestCase):
    def test_audit_source_passes(self):
        audit_source.audit(ROOT)

    def test_sources_json_pinned_hashes(self):
        data = json.loads((ROOT / 'sources.json').read_text(encoding='utf-8'))
        sha_re = re.compile(r'^[0-9a-f]{40}$')
        self.assertEqual(data['immortalwrt']['branch'], 'openwrt-25.12')
        self.assertRegex(data['immortalwrt']['commit'], sha_re)
        for section in ('feeds', 'extra_feeds', 'external_packages'):
            for name, spec in data.get(section, {}).items():
                self.assertIn('url', spec, f'{section}.{name} missing url')
                self.assertIn('branch', spec, f'{section}.{name} missing branch')
                self.assertRegex(spec['commit'], sha_re, f'{section}.{name} commit not 40-hex')

    def test_features_match_config_seed_and_workflow(self):
        features = json.loads((ROOT / 'features.json').read_text(encoding='utf-8'))
        seed_text = (ROOT / 'config.seed').read_text(encoding='utf-8')
        wf_text = (ROOT / '.github/workflows/build.yml').read_text(encoding='utf-8')

        chosen = select_features.selected(seed_text)
        expected_defaults = {k for k, v in features.items() if v.get('default', False)}
        self.assertEqual(chosen, expected_defaults)

        # Ensure select_features.rewrite_seed is idempotent for default selection
        rewritten = select_features.rewrite_seed(seed_text, expected_defaults)
        self.assertEqual(rewritten, seed_text)

        # Ensure every feature appears as an input in build.yml
        for feat in features:
            self.assertRegex(
                wf_text,
                rf'(?m)^      {re.escape(feat)}:\s*$',
                f'Feature {feat!r} missing from .github/workflows/build.yml inputs',
            )

    def test_core_requirements_in_config_seed(self):
        seed_lines = set((ROOT / 'config.seed').read_text(encoding='utf-8').splitlines())
        required = [
            'CONFIG_TARGET_mediatek_filogic_DEVICE_cudy_tr3600-v1=y',
            'CONFIG_TARGET_PREINIT_IP="192.168.10.1"',
            'CONFIG_KERNEL_DEBUG_INFO_BTF=y',
            'CONFIG_KERNEL_CGROUP_BPF=y',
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
            '# CONFIG_FEED_honk is not set',
            '# CONFIG_FEED_tr3600 is not set',
        ]
        for line in required:
            self.assertIn(line, seed_lines)

    def test_custom_packages_self_contained(self):
        for mk in sorted((ROOT / 'package').glob('*/Makefile')):
            text = mk.read_text(encoding='utf-8')
            self.assertNotIn('luci-app-tr3600-home', text, f'Stale dependency in {mk}')
            self.assertNotIn('fuckme', text, f'Stale theme reference in {mk}')
            self.assertIn('BuildPackage', text, f'Missing BuildPackage in {mk}')

    def test_vendor_official_files_unmodified(self):
        for rel, expected in EXPECTED_VENDOR_HASHES.items():
            path = ROOT / rel
            self.assertTrue(path.is_file(), f'Missing vendor file: {rel}')
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(actual, expected, f'Hash mismatch for {rel}')

    def test_dts_hardware_fixes_present(self):
        dts_patch = (ROOT / 'patches/0001-mediatek-filogic-add-cudy-tr3600-v1-board-support.patch').read_text(
            encoding='utf-8'
        )
        required_snippets = [
            '+		led-boot = &led_status_red;',
            '+		led-running = &led_status_white;',
            '+			color = <LED_COLOR_ID_WHITE>;',
            '+			gpios = <&pio 48 GPIO_ACTIVE_LOW>;',
            '+			color = <LED_COLOR_ID_RED>;',
            '+			gpios = <&pio 46 GPIO_ACTIVE_LOW>;',
            '+	pwms = <&pwm 0 50000>;',
            '+	pinctrl-0 = <&pwm_pins>;',
            '+		eee-broken-100tx;',
            '+		eee-broken-1000t;',
            '+			band@0 {\n+\t\t\t\treg = <0>;\n+\t\t\t\tnvmem-cells = <&macaddr_bdinfo_de00 0>;',
            '+			band@1 {\n+\t\t\t\treg = <1>;\n+\t\t\t\tnvmem-cells = <&macaddr_bdinfo_de00 16>;',
        ]
        for snippet in required_snippets:
            self.assertIn(snippet, dts_patch, f'Missing expected DTS hardware fix: {snippet!r}')

    def test_shell_scripts_syntax(self):
        sh_files = [
            ROOT / 'files/etc/board.d/99-tr3600-defaults',
            ROOT / 'files/etc/uci-defaults/99-tr3600-hardening',
            ROOT / 'package/luci-app-tr3600-fan/files/etc/init.d/tr3600-fan',
            ROOT / 'package/luci-app-tr3600-fan/files/usr/lib/tr3600-fan.sh',
            ROOT / 'package/luci-app-tr3600-fan/files/usr/libexec/tr3600-fan',
            ROOT / 'package/luci-app-tr3600-fan/files/usr/libexec/tr3600-wifi-temp',
            ROOT / 'package/luci-app-tr3600-fan/files/usr/libexec/rpcd/tr3600.fan',
            ROOT / 'package/luci-app-tr3600-usb/files/etc/uci-defaults/90-tr3600-usb',
            ROOT / 'package/tr3600-packet-steering/files/packet-steering.sh',
        ]
        for path in sh_files:
            res = subprocess.run(['sh', '-n', str(path)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f'sh -n failed on {path}:\n{res.stderr}')

        bash_files = [
            ROOT / 'scripts/deploy-ui-live.sh',
            ROOT / 'scripts/install-build-deps.sh',
            ROOT / 'tests/run-all.sh',
            ROOT / 'tests/test-preinit.sh',
            ROOT / 'tests/test-upgrade.sh',
        ]
        for path in bash_files:
            res = subprocess.run(['bash', '-n', str(path)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f'bash -n failed on {path}:\n{res.stderr}')

    def test_hardening_keeps_uhttpd_symlinks_for_cgi_io(self):
        hardening = (ROOT / 'files/etc/uci-defaults/99-tr3600-hardening').read_text(encoding='utf-8')
        self.assertNotIn("uhttpd.main.no_symlinks='1'", hardening)
        self.assertIn("uhttpd.main.no_symlinks='0'", hardening)

    def test_ui_polish_assets_and_js_syntax(self):
        polish_css = ROOT / 'files/www/luci-static/7dollar/tr3600-polish.css'
        self.assertTrue(polish_css.is_file(), 'Missing 7Dollar polish CSS')
        css_text = polish_css.read_text(encoding='utf-8')
        for marker in ('.td-more-menu', '#content_syslog', '#file-manager-container', '.honk-page', '.honk-header-logo'):
            self.assertIn(marker, css_text)

        ext_patch = ROOT / 'patches-ext/luci-theme-7dollar/0001-tr3600-7dollar-polish-and-overflow-menu.patch'
        self.assertTrue(ext_patch.is_file(), 'Missing 7Dollar overflow/polish patch')
        patch_text = ext_patch.read_text(encoding='utf-8')
        self.assertIn('tr3600-polish.css', patch_text)
        self.assertIn('toggleMoreMenu', patch_text)

        if subprocess.run(['which', 'node'], capture_output=True).returncode == 0:
            for js_file in (
                ROOT / 'package/luci-app-tr3600-fan/files/www/luci-static/resources/view/system/tr3600-fan.js',
                ROOT / 'package/luci-app-tr3600-usb/files/www/luci-static/resources/view/system/tr3600-usb.js',
            ):
                res = subprocess.run(['node', '--check', str(js_file)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, f'node --check failed on {js_file}:\n{res.stderr}')


if __name__ == '__main__':
    unittest.main()
