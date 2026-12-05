"""QEMU tier: a full flash log (``R_FW_FLASH_LOG``) on the real esp32s3 image.

The slow case of ``test_qemu_flog.py`` (about 9 min in QEMU), in its own file so that CI's
``--dist loadfile`` runs it beside the other QEMU files. Skipped unless ``CALI_QEMU=1``.
"""

import json
import subprocess
import sys

from .conftest import QEMU_BUILD
from .test_qemu_flog import FLOG, FLOG_SIZE, boot, page, set_flog, write


def seed_line(seq):
    """A 256-byte record line as the firmware writes it (recover() and the page read key on ``{"seq":``)."""
    head = '{"seq":%d,"boot":1,"up":0,"ts":null,"tsrc":null,"ev":"seed","pad":"' % seq
    return head.ljust(253, "x") + '"}\n'


def merged_flash(qemu):
    """The flash file as run_qemu.sh merges it (fresh NVS), before the first boot."""
    fa = json.loads((QEMU_BUILD / "flasher_args.json").read_text())
    subprocess.run(
        [sys.executable, "-m", "esptool", "--chip", "esp32s3", "merge-bin", "--pad-to-size",
         fa["flash_settings"]["flash_size"], "-o", str(qemu.flash), "@flash_args"],
        cwd=QEMU_BUILD, check=True, capture_output=True,
    )  # fmt: skip


def test_a_full_partition_drops_the_oldest_segment_and_logs_on(qemu):
    """The partition seeded from the host (littlefs-python, the image's geometry: 4 KB blocks, 128 B
    read/prog, 64 B names, disk version 2.1) with nine full 1 MB segments and a short newest one,
    above 90 % used. The open must delete the oldest segment (its seqs are ``lost`` to a reader from
    0), keep every other record, and append the new records with the next seq. A page that scans a
    whole 1 MB segment takes longer than the probe waits in QEMU, so the pages here start at a
    segment's first record, and after the stop the host mounts the partition and reads every record
    of every segment. A page or a sync on the full partition takes minutes in QEMU (every
    flash read is slow there), so this test has its own file: CI runs it in parallel. Filling 9 MB through the probe would take about 25 min.

    .. test:: A full flash log deletes its oldest segment and goes on logging (QEMU tier)
       :id: T_FW_FLASH_LOG_FULL_QEMU
       :links: R_FW_FLASH_LOG
    """
    from littlefs import LittleFS

    def flog_fs(**kw):  # the image's geometry
        return LittleFS(block_size=4096, block_count=FLOG_SIZE // 4096, read_size=128, prog_size=128,
                        name_max=64, disk_version=0x00020001, **kw)  # fmt: skip

    per_seg = 4095  # 4095 x 256 B: just under CALI_SDLOG_SEGMENT_BYTES
    fs = flog_fs()
    fs.mkdir("log")
    firsts = [1 + k * per_seg for k in range(10)]
    for k, first in enumerate(firsts):
        count = per_seg if k < 9 else 20
        with fs.open("log/%d.jsonl" % first, "w") as f:
            f.write("".join(seed_line(first + i) for i in range(count)))
    last = firsts[-1] + 19
    assert fs.used_block_count * 100 > fs.block_count * 90  # above the prune line
    merged_flash(qemu)
    set_flog(qemu, bytes(fs.context.buffer))

    s, nxt = boot(qemu, ok_timeout=600)  # the prune: ~260 s in QEMU, every LittleFS block is read 3 times
    assert nxt == last + 1  # the store that holds the newest seq: no jump (fresh NVS, no mark)
    assert not any("formatting" in line for line in s.log)  # the geometry matches: the seed was mounted
    assert "LOG sdlog: /flog/log above 90%, deleted 1.jsonl" in s.log
    recs, trailer = page(s, want=3, max_=3)
    assert trailer["lost"] == per_seg  # the oldest segment is gone
    assert [r["seq"] for r in recs] == [firsts[1], firsts[1] + 1, firsts[1] + 2]
    write(s, 30, pad=200)
    recs, _ = page(s, since=firsts[-1] - 1, want=50)  # the newest seeded segment, then the new records
    assert [r["seq"] for r in recs] == list(range(firsts[-1], last + 31))
    assert [r.get("i") for r in recs[20:]] == list(range(1, 31))
    assert not any("flog: write failed" in line or "flog: fsync failed" in line for line in s.log)
    s.stop()

    fs = flog_fs(mount=False)  # every record of every segment, read on the host
    fs.context.buffer[:] = qemu.flash.read_bytes()[FLOG : FLOG + FLOG_SIZE]
    fs.mount()
    names = sorted(fs.listdir("log"), key=lambda n: int(n.split(".")[0]))
    assert names == ["%d.jsonl" % first for first in firsts[1:]]
    seqs = []
    for name in names:
        with fs.open("log/" + name, "r") as f:
            lines = f.read().splitlines()
        assert json.loads(lines[0])["seq"] == int(name.split(".")[0])
        seqs += [json.loads(line)["seq"] for line in lines]
    assert seqs == list(range(firsts[1], last + 31))
