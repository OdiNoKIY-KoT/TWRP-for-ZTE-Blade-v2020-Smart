from pathlib import Path
import argparse
import struct

MAGIC = 0xD7B7AB1E
FDT_MAGIC = b"\xd0\x0d\xfe\xed"


def align(value, alignment):
    return (value + alignment - 1) & ~(alignment - 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    image = bytearray(args.image.read_bytes())
    if image[-64:-60] == b"AVBf":
        original_size = struct.unpack_from(">Q", image, len(image) - 52)[0]
        image = image[:original_size]

    kernel_size, ramdisk_size, second_size = struct.unpack_from(
        "<3I", image, 8)[0], struct.unpack_from("<I", image, 16)[0], struct.unpack_from("<I", image, 24)[0]
    page_size = struct.unpack_from("<I", image, 36)[0]
    if image[:8] != b"ANDROID!" or page_size != 2048:
        raise SystemExit("Unexpected Android boot image header/page size")

    dt_offset = page_size + align(kernel_size, page_size) + align(ramdisk_size, page_size) + align(second_size, page_size)
    if image[dt_offset:dt_offset + 4] != FDT_MAGIC:
        raise SystemExit(f"Expected raw FDT at 0x{dt_offset:x}")
    fdt_size = struct.unpack_from(">I", image, dt_offset + 4)[0]
    raw_dtb = bytes(image[dt_offset:dt_offset + fdt_size])

    table_size = align(32 + 32 + len(raw_dtb), page_size)
    table = bytearray(table_size)
    struct.pack_into(">8I", table, 0, MAGIC, 0x821, 32, 32, 1, 32, page_size, 0)
    struct.pack_into(">8I", table, 32, len(raw_dtb), 0x40, 0, 0, 0, 0, 0, 0)
    table[64:64 + len(raw_dtb)] = raw_dtb
    image[dt_offset:dt_offset + len(table)] = table

    out = args.output or args.image.with_name(args.image.stem + "_sprd.img")
    out.write_bytes(image)
    print(f"Wrote {out}; table=0x{dt_offset:x}, fdt={len(raw_dtb)} bytes")


if __name__ == "__main__":
    main()
