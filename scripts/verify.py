#!/usr/bin/env python3
"""Verify compiled Cudy TR3600 v1 firmware, DTB, BTF, dual-slot UBI budget, and assemble dist/."""
import hashlib
import json
import math
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from select_features import FEATURES, selected

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'immortalwrt'
OUT = SRC / 'bin/targets/mediatek/filogic'
HOST_BIN = SRC / 'staging_dir/host/bin'
DIST = ROOT / 'dist'

# Cudy TR3600 v1 stock UBI geometry (from Develop_files_for_TR3600/readme.txt):
#   LEB size = 126,976 bytes (124 KiB)
#   Slot 0: kernel (30 LEBs) + rootfs (244 LEBs) = 274 LEBs
#   Slot 1: kernel2 (30 LEBs) + rootfs2 (245 LEBs) = 275 LEBs
#   Shared free headroom across both slots: 101 LEBs (~50 LEBs per slot)
#   Safe permanent A/B ceiling per slot: 274 + 50 = 324 LEBs (~39.2 MiB)
UBI_LEB_BYTES = 126976
SLOT_SAFE_LEB_LIMIT = 324
SLOT_WARN_LEB_LIMIT = 300

CORE_FILES_IN_ROOTFS = [
    'lib/upgrade/cudy-tr3600.sh',
    'lib/upgrade/platform.sh',
    'lib/preinit/05_set_preinit_iface',
    'lib/preinit/79_cudy_tr3600_overlay',
    'lib/preinit/81_cudy_tr3600_owner',
    'etc/board.d/01_leds',
    'etc/board.d/02_network',
    'etc/board.d/99-tr3600-defaults',
    'etc/sysctl.d/99-tr3600-security.conf',
    'etc/uci-defaults/99-tr3600-hardening',
    'etc/init.d/tr3600-fan',
    'usr/libexec/tr3600-fan',
    'usr/libexec/tr3600-wifi-temp',
    'www/luci-static/7dollar/cascade.css',
    'www/luci-static/7dollar/tr3600-polish.css',
    'usr/bin/honk-core',
    'etc/init.d/honk',
    'usr/libexec/rpcd/honk',
    'usr/share/doona/SOURCE',
    'usr/share/v2ray/geoip.dat',
    'usr/share/v2ray/geosite.dat',
]

CORE_PACKAGES = [
    'mt7987-2p5g-phy-firmware',
    'kmod-mt7990-firmware',
    'kmod-mt7996e',
    'wpad-openssl',
    'iw-full',
    'kmod-hwmon-pwmfan',
    'luci-app-tr3600-fan',
    'uboot-envtools',
    'luci',
    'luci-ssl-openssl',
    'luci-i18n-base-zh-cn',
    'luci-theme-7dollar',
    'honk',
    'luci-app-honk',
    'v2ray-geoip',
    'v2ray-geosite',
    'kmod-sched-core',
    'kmod-sched-bpf',
    'kmod-veth',
    'kmod-nft-queue',
]


def run_out(*args):
    return subprocess.check_output([str(a) for a in args], text=True).strip()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def extract_and_verify_btf():
    kernels = list(SRC.glob('build_dir/target-*/linux-mediatek_filogic/vmlinux.elf'))
    objcopies = list(SRC.glob('staging_dir/toolchain-*/bin/aarch64-openwrt-linux-musl-objcopy'))
    if len(kernels) != 1 or len(objcopies) != 1:
        raise SystemExit(f'Expected 1 vmlinux.elf and 1 aarch64 objcopy, got {len(kernels)} / {len(objcopies)}')

    btf_path = OUT / 'vmlinux-btf'
    tmp_btf = OUT / '.vmlinux-btf.tmp'
    subprocess.run(
        [str(objcopies[0]), '--only-section=.BTF', '-O', 'binary', str(kernels[0]), str(tmp_btf)],
        check=True,
    )
    layout = struct.Struct('<HBBIIIII')
    data = tmp_btf.read_bytes()
    if len(data) < layout.size:
        raise SystemExit('Extracted vmlinux-btf is empty or truncated')
    magic, version, _, hdr_len, type_off, type_len, str_off, str_len = layout.unpack_from(data, 0)
    if (
        magic != 0xEB9F
        or version != 1
        or hdr_len < layout.size
        or not type_len
        or not str_len
        or type_off + type_len > str_off
        or hdr_len + str_off + str_len != len(data)
    ):
        raise SystemExit(f'Invalid BTF header in vmlinux-btf (magic=0x{magic:04x})')
    tmp_btf.chmod(0o644)
    tmp_btf.replace(btf_path)
    print(f'Verified kernel BTF: {len(data) / 1024:.1f} KiB')
    return btf_path


def verify_dtb(kernel_fit, tmp):
    conf = run_out('fdtget', kernel_fit, '/configurations', 'default')
    node = run_out('fdtget', kernel_fit, f'/configurations/{conf}', 'fdt')
    images = run_out('fdtget', '-l', kernel_fit, '/images').splitlines()
    if node not in images:
        raise SystemExit(f'FDT node {node} not found in FIT images {images}')
    index = images.index(node)
    dtb = tmp / 'board.dtb'
    subprocess.run(
        ['dumpimage', '-T', 'flat_dt', '-p', str(index), '-o', str(dtb), str(kernel_fit)],
        stdout=subprocess.DEVNULL,
        check=True,
    )

    def check_prop(ptype, path, prop, expected):
        actual = run_out('fdtget', '-t', ptype, dtb, path, prop)
        if actual != expected:
            raise SystemExit(f'DTB mismatch at {path} {prop}: expected {expected!r}, got {actual!r}')

    check_prop('s', '/', 'model', 'Cudy TR3600 v1')
    check_prop('s', '/', 'compatible', 'cudy,tr3600-v1 mediatek,mt7987b mediatek,mt7987')
    cpus = [n for n in run_out('fdtget', '-l', dtb, '/cpus').splitlines() if n.startswith('cpu@')]
    if cpus != ['cpu@0', 'cpu@1']:
        raise SystemExit(f'Expected 2 CPU nodes for MT7987B, got {cpus}')
    check_prop('x', '/memory', 'reg', '0 40000000 0 20000000')
    check_prop('s', '/soc/ethernet@15100000/mdio-bus/phy@1', 'compatible', 'ethernet-phy-ieee802.3-c45')
    # Verify RTL8221B EEE quirk properties exist
    phy_props = run_out('fdtget', '-p', dtb, '/soc/ethernet@15100000/mdio-bus/phy@1').splitlines()
    for quirk in ('eee-broken-100tx', 'eee-broken-1000t'):
        if quirk not in phy_props:
            raise SystemExit(f'Missing {quirk} on RTL8221B WAN PHY')
    pwm_phandle = run_out('fdtget', '-t', 'x', dtb, '/soc/pwm@10048000', 'phandle')
    check_prop('x', '/pwm-fan', 'pwms', f'{pwm_phandle} 0 c350')
    check_prop('i', '/pwm-fan', 'cooling-levels', '0 64 112 160 208 255')
    check_prop('i', '/thermal-zones/cpu-thermal/trips/active-hot', 'temperature', '117000')
    print('Verified DTB: MT7987B 2-core, 512 MiB RAM, RTL8221B EEE fix, PWM0 5-step fan')


def main():
    seed = (ROOT / 'config.seed').read_text(encoding='utf-8')
    chosen = selected(seed)

    images = list(OUT.glob('*-cudy_tr3600-v1-squashfs-sysupgrade.bin'))
    recoveries = list(OUT.glob('*-cudy_tr3600-v1-ram-recovery.itb'))
    manifests = list(OUT.glob('*.manifest'))
    if len(images) != 1 or not images[0].stat().st_size:
        raise SystemExit(f'Expected 1 sysupgrade image in {OUT}, found {images}')
    if len(recoveries) != 1 or not recoveries[0].stat().st_size:
        raise SystemExit(f'Expected 1 ram-recovery.itb in {OUT}, found {recoveries}')
    if len(manifests) != 1 or not manifests[0].stat().st_size:
        raise SystemExit(f'Expected 1 manifest in {OUT}, found {manifests}')

    image, recovery, manifest = images[0], recoveries[0], manifests[0]
    btf_path = extract_and_verify_btf()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        meta_json = tmp / 'meta.json'
        subprocess.run([str(HOST_BIN / 'fwtool'), '-i', str(meta_json), str(image)], check=True)
        meta = json.loads(meta_json.read_text(encoding='utf-8'))
        ver = meta['version']
        if (ver['target'], ver['board']) != ('mediatek/filogic', 'cudy_tr3600-v1'):
            raise SystemExit(f'Unexpected firmware metadata: {ver}')
        if not {'cudy,tr3600-v1', 'R126'} <= set(meta['supported_devices']):
            raise SystemExit(f'Missing supported_devices in metadata: {meta["supported_devices"]}')

        tdir = 'sysupgrade-cudy_tr3600-v1'
        control = run_out('tar', 'xOf', image, f'{tdir}/CONTROL')
        if control != 'BOARD=cudy_tr3600-v1':
            raise SystemExit(f'Unexpected CONTROL: {control!r}')

        kernel_fit = tmp / 'kernel'
        rootfs_sqsh = tmp / 'root'
        kernel_fit.write_bytes(subprocess.check_output(['tar', 'xOf', str(image), f'{tdir}/kernel']))
        rootfs_sqsh.write_bytes(subprocess.check_output(['tar', 'xOf', str(image), f'{tdir}/root']))

        k_bytes = kernel_fit.stat().st_size
        r_bytes = rootfs_sqsh.stat().st_size
        k_lebs = math.ceil(k_bytes / UBI_LEB_BYTES)
        r_lebs = math.ceil(r_bytes / UBI_LEB_BYTES)
        total_lebs = k_lebs + r_lebs
        print(
            f'Dual-slot UBI footprint: kernel={k_bytes/1048576:.2f} MiB ({k_lebs} LEBs), '
            f'rootfs={r_bytes/1048576:.2f} MiB ({r_lebs} LEBs), '
            f'slot total={total_lebs}/{SLOT_SAFE_LEB_LIMIT} LEBs'
        )

        # Print top 15 largest files in rootfs for quick size breakdown (best-effort)
        unsquash = str(HOST_BIN / 'unsquashfs4')
        try:
            sized_files = []
            for line in run_out(unsquash, '-lln', rootfs_sqsh).splitlines():
                parts = line.split(None, 5)
                if len(parts) == 6 and parts[0].startswith('-'):
                    try:
                        sized_files.append((int(parts[2]), parts[5].removeprefix('squashfs-root/')))
                    except ValueError:
                        pass
            sized_files.sort(reverse=True)
            if sized_files:
                print('Top 15 largest uncompressed files in rootfs:')
                for sz, rel in sized_files[:15]:
                    print(f'  {sz / 1048576:6.2f} MiB  {rel}')
        except Exception as exc:
            print(f'Note: could not list rootfs file sizes ({exc})')

        if total_lebs > SLOT_SAFE_LEB_LIMIT:
            raise SystemExit(
                f'Image exceeds safe TR3600 dual-slot A/B UBI limit '
                f'({total_lebs} > {SLOT_SAFE_LEB_LIMIT} LEBs). '
                f'Disable large optional features (e.g. tailscale or samba4) to preserve A/B upgrades.'
            )
        if total_lebs > SLOT_WARN_LEB_LIMIT:
            print(f'::warning::Image is near TR3600 dual-slot LEB ceiling ({total_lebs}/{SLOT_SAFE_LEB_LIMIT} LEBs)')

        verify_dtb(kernel_fit, tmp)

        listing = set(
            line.removeprefix('squashfs-root/')
            for line in run_out(unsquash, '-lc', rootfs_sqsh).splitlines()
        )
        expected_files = list(CORE_FILES_IN_ROOTFS)
        for feat in chosen:
            expected_files.extend(FEATURES[feat].get('files', []))
        missing_files = [f for f in expected_files if f not in listing]
        if missing_files:
            raise SystemExit('Missing expected files in squashfs rootfs:\n  ' + '\n  '.join(missing_files))

    installed_pkgs = {
        line.split()[0] for line in manifest.read_text(encoding='utf-8').splitlines() if line.strip()
    }
    expected_pkgs = list(CORE_PACKAGES)
    for feat in chosen:
        expected_pkgs.extend(FEATURES[feat]['packages'])
    missing_pkgs = [p for p in expected_pkgs if p not in installed_pkgs]
    if missing_pkgs:
        raise SystemExit('Missing expected packages in manifest:\n  ' + '\n  '.join(missing_pkgs))

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    artifacts = [image, recovery, manifest, btf_path]
    buildinfo = OUT / 'config.buildinfo'
    if buildinfo.exists():
        artifacts.append(buildinfo)

    sums = []
    for src_file in artifacts:
        dst_file = DIST / src_file.name
        shutil.copy2(src_file, dst_file)
        sums.append(f'{sha256_file(dst_file)}  {dst_file.name}')
    (DIST / 'SHA256SUMS').write_text('\n'.join(sums) + '\n', encoding='utf-8')
    print(f'Verified and staged {len(artifacts)} artifacts in {DIST}')


if __name__ == '__main__':
    main()
