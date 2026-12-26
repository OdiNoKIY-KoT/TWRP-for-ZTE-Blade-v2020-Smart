from pathlib import Path
import struct
import sys


PAGE_SIZE = 2048
ANDROID_MAGIC = b"ANDROID!"
FDT_MAGIC = b"\xd0\x0d\xfe\xed"
SPRD_DT_MAGIC = b"\xd7\xb7\xab\x1e"


def align(value: int, alignment: int = PAGE_SIZE) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def body_without_avb(path: Path) -> bytes:
    data = path.read_bytes()
    if len(data) >= 64 and data[-64:-60] == b"AVBf":
        original_size = struct.unpack_from(">Q", data, len(data) - 52)[0]
        return data[:original_size]
    return data


def fail(message: str) -> None:
    raise SystemExit(f"recovery layout validation failed: {message}")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: validate_recovery_layout.py recovery-body.img")

    path = Path(sys.argv[1])
    image = body_without_avb(path)
    if image[:8] != ANDROID_MAGIC:
        fail("missing ANDROID! magic")

    kernel_size = struct.unpack_from("<I", image, 8)[0]
    ramdisk_size = struct.unpack_from("<I", image, 16)[0]
    second_size = struct.unpack_from("<I", image, 24)[0]
    page_size = struct.unpack_from("<I", image, 36)[0]
    header_version = struct.unpack_from("<I", image, 40)[0]
    if page_size != PAGE_SIZE or header_version != 2:
        fail(f"expected header v2/page 2048, got v{header_version}/page {page_size}")

    recovery_dtbo_size = struct.unpack_from("<I", image, 0x660)[0]
    recovery_dtbo_offset = struct.unpack_from("<Q", image, 0x664)[0]
    header_size = struct.unpack_from("<I", image, 0x66C)[0]
    dtb_size = struct.unpack_from("<I", image, 0x670)[0]
    dtb_addr = struct.unpack_from("<Q", image, 0x674)[0]

    expected_recovery_dtbo_offset = (
        align(header_size)
        + align(kernel_size)
        + align(ramdisk_size)
        + align(second_size)
    )
    if recovery_dtbo_size != 2081:
        fail(f"recovery_dtbo_size={recovery_dtbo_size}, expected 2081")
    if recovery_dtbo_offset != expected_recovery_dtbo_offset:
        fail(
            f"recovery_dtbo_offset=0x{recovery_dtbo_offset:x}, "
            f"expected 0x{expected_recovery_dtbo_offset:x}"
        )
    if image[recovery_dtbo_offset:recovery_dtbo_offset + 4] != SPRD_DT_MAGIC:
        fail("recovery_dtbo does not start with Spreadtrum DT table magic")

    expected_dtb_offset = recovery_dtbo_offset + align(recovery_dtbo_size)
    # U-Boot calculates the file offset from the section layout and only
    # warns when the physical dtb_addr field differs.  Validate the bytes at
    # the calculated file offset, matching common/loader/loader_nvm.c.
    if dtb_addr != expected_dtb_offset:
        print(
            f"warning: header dtb_addr=0x{dtb_addr:x}, "
            f"file dtb offset=0x{expected_dtb_offset:x}"
        )
    if image[expected_dtb_offset:expected_dtb_offset + 4] != FDT_MAGIC:
        fail("main DTB is not a raw FDT at the calculated file offset")
    actual_dtb_size = struct.unpack_from(">I", image, expected_dtb_offset + 4)[0]
    if dtb_size != actual_dtb_size:
        fail(f"dtb_size={dtb_size}, raw FDT totalsize={actual_dtb_size}")

    print(
        f"valid recovery layout: body={len(image)} bytes, "
        f"recovery_dtbo=0x{recovery_dtbo_offset:x}/{recovery_dtbo_size}, "
        f"raw_dtb=0x{dtb_addr:x}/{dtb_size}"
    )


if __name__ == "__main__":
    main()
