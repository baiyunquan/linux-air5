#!/usr/bin/env python3
"""Validate an upstream CKB01 FIT carrying the Air 5 modem test plugins."""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib


MODEM_FILES = (
    "usr/sbin/ckb01-modem",
    "usr/bin/qmicli",
    "usr/libexec/qmi-proxy",
    "lib/netifd/proto/ckb01_qmi.sh",
    "lib/netifd/ckb01-update",
    "usr/sbin/ckb01-session",
    "usr/sbin/ckb01-modem-wait",
    "usr/sbin/ckb01-mhi-debug",
    "etc/init.d/ckb01-modem",
    "etc/rc.d/S96ckb01-modem",
    "etc/uci-defaults/99-ckb01-modem",
    "usr/sbin/uhttpd",
    "usr/share/ckb01-modem/mbn-sha256.json",
    "usr/share/ckb01-modem/endpoint-evidence.json",
    "usr/sbin/ckb01-modemd",
    "etc/init.d/ckb01-console",
    "etc/rc.d/S99ckb01-console",
    "etc/config/ckb01-console",
    "usr/sbin/ckb01-sms-backup",
    "lib/upgrade/keep.d/ckb01-console",
    "usr/share/rpcd/acl.d/luci-app-ckb01-modem.json",
    "www/luci-static/resources/ckb01/api.js",
    "www/luci-static/resources/ckb01/widgets.js",
    "www/luci-static/resources/ckb01/console.css",
    "www/luci-static/resources/view/ckb01/overview.js",
    "www/luci-static/resources/view/ckb01/signal.js",
    "www/luci-static/resources/view/ckb01/sms.js",
    "www/luci-static/resources/view/ckb01/cell.js",
    "www/luci-static/resources/view/ckb01/radio.js",
    "www/luci-static/resources/protocol/ckb01_qmi.js",
    "usr/share/luci/menu.d/luci-app-ckb01-modem.json",
    "etc/init.d/ckb01-radio",
    "etc/rc.d/S98ckb01-radio",
)

MODEM_LIBS = (
    "libqmi-glib.so",
    "libqrtr-glib.so",
    "libjson-c.so",
    "libglib-2.0.so",
    "libgio-2.0.so",
    "libgobject-2.0.so",
    "libsqlite3.so",
    "libubus.so",
    "libubox.so",
    "libblobmsg_json.so",
)


def load_ckb01_fit(builder_dir: Path):
    path = builder_dir / "scripts/ckb01-fit.py"
    spec = importlib.util.spec_from_file_location("ckb01_fit", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_initramfs(cf, initramfs: Path, kernel: bytes, builder_dir: Path):
    compressed = initramfs.read_bytes()
    cf.require(bool(compressed) and compressed in kernel,
               "the supplied initramfs bytes are not embedded in the FIT kernel")
    if compressed.startswith(b"\x28\xb5\x2f\xfd"):
        data = cf.command("zstd", "-q", "-d", "-c", initramfs)
    elif compressed.startswith(b"\x1f\x8b"):
        data = gzip.decompress(compressed)
    else:
        data = compressed
    entries = cf.archive_entries(data)
    paths = set(entries)

    # Upstream OpenWrt base + bidirectional ckb01-heartbeat + ath11k wireless BDF
    for name in cf.UPSTREAM_FILES:
        cf.require(name in paths, f"initramfs is missing {name}")
    caldata = entries["etc/hotplug.d/firmware/11-ath11k-caldata"]
    cf.require(b"oppo,ckb01)" in caldata, "CKB01 caldata hotplug case missing")
    cf.require(b'caldata_extract "0:art"' in caldata and
               b"ath11k_patch_mac" in caldata and b"ath11k_set_macflag" in caldata,
               "CKB01 caldata hotplug must extract 0:art and patch Wi-Fi MACs")
    hb_defaults = entries["etc/uci-defaults/98-ckb01-heartbeat"]
    cf.require(b"[ -f /etc/config/firewall ]" in hb_defaults and
               b"firewall.sdx55=zone" in hb_defaults and
               b"firewall.ckb01_heartbeat.src='sdx55'" in hb_defaults and
               b"firewall.ckb01_heartbeat.src='*'" not in hb_defaults,
               "CKB01 heartbeat firewall rule must be guarded and scoped to dedicated sdx55 zone")
    for name in cf.RADIO_FILES:
        cf.require(bool(entries.get(name)), f"wireless initramfs is missing or has empty {name}")
    cf.require(hashlib.sha256(entries.get(cf.BDF_PATH, b"")).hexdigest() == cf.BDF_SHA256,
               "wireless initramfs BDF does not match the CKB01 OEM board data")
    cf.require(not any("/cal-ahb-" in name or name.endswith("/caldata.bin") for name in paths),
               "wireless initramfs must obtain unit calibration from ART at runtime")

    # Air 5 modem plugins & OEM tools
    cf.verify_oem_runtime(entries)
    for name in MODEM_FILES:
        cf.require(bool(entries.get(name)), f"modem initramfs is missing {name}")
    modem_files = builder_dir / "packages/ckb01-modem/files"
    for installed, source in (
        ("usr/sbin/ckb01-modem-wait", "ckb01-modem-wait"),
        ("usr/sbin/ckb01-mhi-debug", "ckb01-mhi-debug"),
        ("lib/netifd/proto/ckb01_qmi.sh", "ckb01_qmi.sh"),
        ("usr/share/ckb01-modem/endpoint-evidence.json", "endpoint-evidence.json"),
        ("etc/init.d/ckb01-console", "ckb01-console-init"),
        ("etc/config/ckb01-console", "ckb01-console.config"),
        ("usr/sbin/ckb01-sms-backup", "ckb01-sms-backup"),
        ("lib/upgrade/keep.d/ckb01-console", "ckb01-console.keep"),
    ):
        cf.require(entries[installed] == (modem_files / source).read_bytes(),
                   f"modem initramfs has stale or changed {installed}")
    for lib in MODEM_LIBS:
        cf.require(any(Path(name).name.startswith(lib) for name in paths),
                   f"modem initramfs is missing {lib}")
    cf.require("usr/sbin/ModemManager" not in paths,
               "Air 5 image unexpectedly contains ModemManager")

    modules = cf.REQUIRED_MODULES + (
        "mhi_net", "qrtr_mhi", "qrtr", "rmnet",
        "ath11k", "ath11k_ahb", "mac80211", "cfg80211",
    )
    for module in modules:
        cf.require(any(Path(name).name.replace("-", "_") in (
            f"{module}.ko", f"{module}.ko.zst", f"{module}.ko.gz"
        ) for name in paths), f"initramfs is missing {module}")
    for name, raw in entries.items():
        if Path(name).suffix == ".ko":
            sections = cf.elf64_section_names(raw)
            if sections is not None and ".BTF" in sections and ".BTF.base" not in sections:
                cf.require(False, f"initramfs module {name} has un-relocatable split .BTF")
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fit", type=Path)
    parser.add_argument("--initramfs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--builder", type=Path, default=Path("builder"))
    args = parser.parse_args()

    cf = load_ckb01_fit(args.builder.resolve())
    try:
        with tempfile.TemporaryDirectory(prefix="ckb01-upstream-modem-") as tmp:
            work = Path(tmp)
            fit = work / cf.IMAGE_NAME
            shutil.copyfile(args.fit, fit)
            args.output.mkdir(parents=True, exist_ok=True)

            cf.command("dumpimage", "-T", "flat_dt", "-p", 0, "-o", work / "safety-kernel.gz", fit)
            safety_kernel = gzip.decompress((work / "safety-kernel.gz").read_bytes())
            safety = cf.boot_safety(fit, safety_kernel)
            (args.output / "boot-safety.json").write_text(json.dumps(safety, indent=2) + "\n")

            default = "config@hk09"
            cf.require(cf.prop(fit, "/configurations", "default") == default,
                       f"FIT default must be {default}")
            config = "/configurations/" + default
            kernel_node = cf.prop(fit, config, "kernel")
            fdt_node = cf.prop(fit, config, "fdt")
            cf.require(kernel_node == "kernel@1" and fdt_node == "fdt@1",
                       "unexpected stock FIT image names")
            images = cf.children(fit, "/images")
            cf.require(set(images) == {kernel_node, fdt_node},
                       "expected one kernel and one DTB in the FIT")
            payloads = {}
            for node in images:
                out = work / f"{node}.bin"
                cf.command("dumpimage", "-T", "flat_dt", "-p", images.index(node), "-o", out, fit)
                payload = out.read_bytes()
                hashes = {}
                for child in cf.children(fit, f"/images/{node}"):
                    if child.startswith("hash"):
                        cpath = f"/images/{node}/{child}"
                        algo = cf.prop(fit, cpath, "algo")
                        expected = cf.prop(fit, cpath, "value", "bx")
                        if algo == "crc32":
                            actual = struct.pack(">I", zlib.crc32(payload))
                        elif algo in ("sha1", "sha256"):
                            actual = hashlib.new(algo, payload).digest()
                        else:
                            raise ValueError(f"unsupported FIT hash {algo}")
                        cf.require(actual == expected, f"FIT hash mismatch in {node}/{child}")
                        hashes[algo] = actual.hex()
                cf.require("crc32" in hashes and "sha1" in hashes,
                           f"{node} needs stock-compatible CRC32/SHA1 hashes")
                payloads[node] = payload

            kpath = f"/images/{kernel_node}"
            cf.require(cf.prop(fit, kpath, "arch") == "arm64", "kernel is not AArch64")
            cf.require(cf.prop(fit, kpath, "os") == "linux", "kernel OS is not Linux")
            cf.require(cf.prop(fit, kpath, "type") == "kernel", "FIT payload is not a kernel")
            cf.require(cf.prop(fit, kpath, "compression") == "gzip", "kernel must be gzip compressed")
            for name in ("load", "entry"):
                cf.require(cf.prop(fit, kpath, name, "x") == [0x41000000],
                           f"unexpected kernel {name} address")

            kernel = gzip.decompress(payloads[kernel_node])
            cf.require(kernel[56:60] == b"ARM\x64", "decompressed kernel is not an ARM64 Image")
            footprint = max(len(kernel), struct.unpack_from("<Q", kernel, 16)[0])
            cf.require(0x41000000 + footprint < 0x44000000,
                       "kernel footprint reaches the U-Boot FIT buffer at 0x44000000")
            cf.require(0x44000000 + fit.stat().st_size < 0x4A400000,
                       "FIT buffer reaches the stock reserved-memory area at 0x4a400000")

            dtb = work / "ckb01.dtb"
            dtb.write_bytes(payloads[fdt_node])
            cf.verify_board(dtb, wireless=True, acceleration=False, upstream=True)
            paths = verify_initramfs(cf, args.initramfs, kernel, args.builder.resolve())

            report = {
                **cf.boot_safety(fit, kernel),
                "fit_default": default,
                "upstream": True,
                "sdx55_heartbeat": True,
                "board": "oppo,ckb01",
                "kernel_footprint_bytes": footprint,
                "fit_size_bytes": fit.stat().st_size,
                "initramfs_sha256": hashlib.sha256(args.initramfs.read_bytes()).hexdigest(),
                "wireless": {"enabled": True, "bdf_sha256": cf.BDF_SHA256},
                "modem": {"enabled": True, "packages": ["ckb01-modem", "luci-app-ckb01-modem", "ckb01-oem-tools"]},
            }
            cf.command("dumpimage", "-l", fit)
            (work / "fit-report.json").write_text(json.dumps(report, indent=2) + "\n")
            (work / "initramfs-files.txt").write_text("\n".join(sorted(paths)) + "\n")
            cf.command("dtc", "-q", "-I", "dtb", "-O", "dts", "-o", work / "ckb01.dts", dtb)

            names = (cf.IMAGE_NAME, "ckb01.dtb", "ckb01.dts", "fit-report.json", "initramfs-files.txt")
            for name in names:
                shutil.copyfile(work / name, args.output / name)
            shutil.copyfile(fit, args.output / "uimage-initramfs.itb")
            (args.output / "sha256sums").write_text("".join(
                f"{hashlib.sha256((args.output / name).read_bytes()).hexdigest()}  {name}\n"
                for name in (*names, "uimage-initramfs.itb")
            ))
            print(json.dumps(report, indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"CKB01 FIT validation failed: {error}\n")


if __name__ == "__main__":
    main()
