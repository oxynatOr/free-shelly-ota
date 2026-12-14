#!/usr/bin/env python3
"""Build update packages for the Shelly Gen1 stock updater (/ota?url=...), needed for the FIRST installation only.

  make_stock_pkg.py <stock-dir> --out esphome.zip --image <rboot image from gen1_ota.py convert>
      stock package with the stock app replaced by the ESPHome image (build id derived from the image)
  make_stock_pkg.py <stock-dir> --out esphome.zip --image <rboot image> --write-boot
      as the first one, and the stock updater also writes Shelly's rBoot to 0x0. Only for a device whose bootloader is not
      Shelly's (it ran another firmware before). It rewrites sector 0: a power loss at that moment needs UART
  make_stock_pkg.py <stock-dir> --out flip.zip --flip
      the unchanged stock package with a different build id: the stock updater refuses a package with the build id it is
      running, but it accepts a changed one, so this moves the stock firmware into the other slot

<stock-dir> is the extracted official Shelly firmware zip (manifest.json, switch1.bin, fs.bin, rboot.bin, ...). Those files
belong to Shelly and are not part of this project. The stock updater needs a stored (uncompressed) zip with the full
manifest; nothing is signed.
"""
import argparse
import hashlib
import json
import os
import zipfile


def read_file(path):
    with open(path, "rb") as f:
        return f.read()


def package(manifest, read, image=None, write_boot=False, build_id=None):
    """(manifest, {file name: content}) of an update package. `read(name)` returns a file of the official package,
    `image` is the rBoot image that replaces the stock app (None: the stock app stays, with a changed build id).
    ValueError if the bootloader is asked for and the package's rboot.bin is not the one of its manifest."""
    m = json.loads(json.dumps(manifest))
    files = {}
    if image is not None:
        fw = m["parts"]["fw"]
        fw.update(size=len(image), cs_sha1=hashlib.sha1(image).hexdigest(), cs_sha256=hashlib.sha256(image).hexdigest(), src="fw.bin")
        files["fw.bin"] = image
        m["build_id"] = build_id or "gen1-ota/" + hashlib.sha1(image).hexdigest()[:12]
    else:
        m["build_id"] = build_id or m["build_id"] + "-flip"
    for part in m["parts"].values():
        src = part.get("src")
        if src and src not in files:
            files[src] = read(src)
    if write_boot:
        boot = m["parts"].get("boot", {})
        if not boot.get("src"):
            raise ValueError("the package has no boot part with a file")
        if hashlib.sha1(files[boot["src"]]).hexdigest() != boot.get("cs_sha1"):
            raise ValueError("%s does not match the SHA-1 in the manifest" % boot["src"])
        boot["update"] = True
    return m, files


def write_zip(out, m, files):
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:  # the stock updater rejects compressed zips
        z.writestr("manifest.json", json.dumps(m, indent=2))
        for name, data in files.items():
            z.writestr(name, data)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stock_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--image", help="rBoot image of the ESPHome build (gen1_ota.py convert)")
    ap.add_argument("--flip", action="store_true", help="repack the stock firmware with a changed build id")
    ap.add_argument("--write-boot", action="store_true",
                    help="let the stock updater write the package's rBoot to 0x0 (rewrites sector 0, a power loss then needs UART)")
    ap.add_argument("--build-id", help="override the build id of the package")
    args = ap.parse_args()
    if bool(args.image) == bool(args.flip):
        ap.error("give either --image or --flip")
    if args.write_boot and not args.image:
        ap.error("--write-boot goes with --image")

    stock = args.stock_dir
    with open(os.path.join(stock, "manifest.json")) as f:
        manifest = json.load(f)

    def read(name):
        with open(os.path.join(stock, name), "rb") as f:
            return f.read()

    image = read_file(args.image) if args.image else None
    try:
        m, files = package(manifest, read, image, args.write_boot, args.build_id)
    except ValueError as e:
        ap.error(str(e))
    write_zip(args.out, m, files)
    print("%s: build id %s, %d files" % (args.out, m["build_id"], len(files) + 1))
    if args.write_boot:
        print("This package rewrites the bootloader at 0x0. Keep the power on during the update; a loss then needs UART.")


if __name__ == "__main__":
    main()
