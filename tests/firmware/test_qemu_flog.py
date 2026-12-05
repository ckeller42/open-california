"""QEMU tier: the flash log (``R_FW_FLASH_LOG``) on the real esp32s3 image.

The probe image (``CONFIG_CALI_QEMU_PROBE``) starts the real SD task of ``sdcard_esp.c`` without the
board package: no card, so the ``log`` LittleFS partition is the store. ``flogprobe write`` queues
text records through ``cali_sdlog_text`` (the stamp, the queue, the SD task) and ``flogprobe page``
reads them back as a ``GET /api/log`` page; the page read syncs first, so a page before each stop
puts the records and the NVS seq mark (``CALI_SDLOG_SEQ_KEY``) on the flash. Between boots the tests
edit the flash file: an erased or garbage ``log`` partition is a new store, or a broken one.

Skipped unless ``CALI_QEMU=1`` (CI job ``firmware-qemu``; locally see firmware/README.md).
"""

import json
import random
import time

import pytest

FLOG = 0x620000  # partitions.csv `log` (tests/firmware/test_partitions.py pins the layout)
FLOG_SIZE = 0x9E0000
RESERVE = 2 * 1024 * 1024 // 32  # CALI_SDLOG_SEQ_RESERVE
BOOT_BANNER = "ESP-ROM:"


def boot(qemu, ok_timeout=30):
    """Boot and wait until the flash log is the open store; return (session, the open's next seq)."""
    s = qemu.boot()
    opened = s.expect("LOG sdlog: /flog/log/", timeout=120)  # "<first>.jsonl, next seq <n>"
    s.expect("LOG flog: ok", timeout=ok_timeout)
    return s, int(opened.rsplit(" ", 1)[1])


def write(s, n, pad=0, timeout=60):
    s.send("flogprobe write %d %d" % (n, pad))
    assert (
        s.expect("LOG flogprobe", lambda v: not v.startswith(("rec ", "page ")), timeout=timeout)
        == "wrote %d" % n
    )


def page(s, since=0, want=0, max_=100):
    """One log page: (records, trailer); the page read syncs the store first. "wrote" means queued:
    the SD task may serve a page between two batches of 32, so read again until want records are there."""
    for _ in range(20):
        s.send("flogprobe page %d %d" % (since, max_))
        recs = []
        while True:
            v = s.expect("LOG flogprobe", timeout=650)  # the probe waits up to 600 s for the SD task
            kind, _, rest = v.partition(" ")
            if kind == "rec":
                recs.append(json.loads(rest))
            elif kind == "page":
                trailer = json.loads(rest)
                break
            else:
                raise AssertionError(v)
        if len(recs) >= want:
            return recs, trailer
        time.sleep(0.5)
    raise AssertionError("%d of %d records after since=%d" % (len(recs), want, since))


def mark(s):
    """The NVS seq mark as kvprobe shows it: 8 hex digits, little-endian."""
    s.send("kvprobe get sdlog_seq")
    return s.expect("LOG kvprobe get")


def le(seq):
    return seq.to_bytes(4, "little").hex()


def set_flog(qemu, fill):
    assert len(fill) == FLOG_SIZE  # a wrong seed geometry must not change the image size
    img = bytearray(qemu.flash.read_bytes())
    img[FLOG : FLOG + FLOG_SIZE] = fill
    qemu.flash.write_bytes(bytes(img))


def test_records_survive_a_reboot_in_order(qemu):
    """
    .. test:: Flash-log records are there after a reboot, in order, with rising seq (QEMU tier)
       :id: T_FW_FLASH_LOG_REBOOT_QEMU
       :links: R_FW_FLASH_LOG
    """
    s, nxt = boot(qemu)
    assert nxt == 1
    assert any("LOG flog: mount: ESP_FAIL, formatting" in line for line in s.log)  # the fresh flash is erased
    write(s, 40)
    recs, trailer = page(s, want=40)
    assert [r["i"] for r in recs] == list(range(1, 41))
    assert [r["seq"] for r in recs] == list(range(1, 41))
    assert trailer["next"] == 40 and trailer["lost"] == 0 and not trailer["more"]
    s.stop()

    s, nxt = boot(qemu)
    assert nxt == 41  # the store that wrote the mark: exact, no gap
    assert not any("formatting" in line for line in s.log)
    recs2, _ = page(s, want=40)
    assert recs2 == recs
    write(s, 5)
    recs3, trailer = page(s, since=40, want=5)
    assert [r["seq"] for r in recs3] == [41, 42, 43, 44, 45]
    assert [r["i"] for r in recs3] == [1, 2, 3, 4, 5]
    assert recs3[0]["boot"] == recs[0]["boot"] + 1
    assert trailer["next"] == 45


def test_seq_never_goes_back_across_a_store_change(qemu):
    """The cases of the seq mark: a reboot onto an empty store (here: the partition erased between
    boots) starts at the mark plus the reserve, and a boot without a record leaves the mark and the
    next boot's seq as they were.

    .. test:: The seq never goes back across reboots with a store change, and a boot without a record does not grow the mark (QEMU tier)
       :id: T_FW_FLASH_LOG_SEQ_MARK_QEMU
       :links: R_FW_FLASH_LOG
    """
    s, nxt = boot(qemu)
    write(s, 10)
    page(s, want=10)
    assert mark(s) == le(1)
    s.stop()

    set_flog(qemu, b"\xff" * FLOG_SIZE)  # a new store: empty, below the mark
    s, nxt = boot(qemu)
    assert nxt == 1 + RESERVE
    assert mark(s) == le(1)  # no record yet: not saved
    s.stop()

    s, nxt = boot(qemu)  # a boot after a boot without a record
    assert nxt == 1 + RESERVE
    assert mark(s) == le(1)
    write(s, 3)
    recs, _ = page(s, since=10, want=3)
    assert [r["seq"] for r in recs] == [1 + RESERVE, 2 + RESERVE, 3 + RESERVE]
    assert mark(s) == le(1 + RESERVE)  # saved with the segment's first record
    s.stop()

    set_flog(qemu, b"\xff" * FLOG_SIZE)
    s, nxt = boot(qemu)
    assert nxt == 1 + 2 * RESERVE


@pytest.mark.parametrize("fill", ["erased", "garbage"])
def test_a_broken_partition_does_not_stop_the_boot(qemu, fill):
    """
    .. test:: An erased or corrupt flash-log partition is formatted once and the boot goes on (QEMU tier)
       :id: T_FW_FLASH_LOG_BROKEN_QEMU
       :links: R_FW_FLASH_LOG
    """
    s, _ = boot(qemu)
    write(s, 5)
    page(s, want=5)
    s.stop()

    rnd = random.Random(fill)
    set_flog(qemu, b"\xff" * FLOG_SIZE if fill == "erased" else rnd.randbytes(FLOG_SIZE))
    s, nxt = boot(qemu)
    assert any("LOG flog: mount: ESP_FAIL, formatting" in line for line in s.log)
    assert nxt == 1 + RESERVE  # the formatted store is a new one: above the mark
    write(s, 3)
    recs, _ = page(s, want=3)
    assert [r["seq"] for r in recs] == [nxt, nxt + 1, nxt + 2]
    s.send("status")
    assert s.expect("STATE")["state"] == "idle"
    assert sum(line.startswith(BOOT_BANNER) for line in s.log) == 1, "rebooted:\n" + "\n".join(s.log)
