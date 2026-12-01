"""The flash partition table: the ``log`` partition (flash log) fills the rest of the 16 MB flash.

.. test:: The log partition ends at 16 MB, nothing overlaps and the field partitions do not move
   :id: T_FW_FLASH_LOG_PARTITION
   :links: R_FW_FLASH_LOG
"""

import csv
from pathlib import Path

CSV = Path(__file__).resolve().parents[2] / "firmware" / "partitions.csv"


def _rows():
    rows = [
        [c.strip() for c in r[:5]]
        for r in csv.reader(CSV.read_text().splitlines())
        if r and not r[0].startswith("#")
    ]
    return {r[0]: (r[1], r[2], int(r[3], 0), int(r[4], 0)) for r in rows}


def test_log_partition_fills_the_rest_of_the_16_mb_flash():
    parts = _rows()
    assert parts["log"] == ("data", "littlefs", 0x620000, 0x9E0000)
    assert 0x620000 + 0x9E0000 == 16 * 1024 * 1024
    spans = sorted((off, off + size) for _, _, off, size in parts.values())
    assert all(a_end <= b_off for (_, a_end), (b_off, _) in zip(spans, spans[1:])), "partitions overlap"
    assert spans[-1][1] == 16 * 1024 * 1024
    for name, (off, size) in {
        "nvs": (0x9000, 0x6000),
        "phy_init": (0xF000, 0x1000),
        "otadata": (0x10000, 0x2000),
        "ota_0": (0x20000, 0x300000),
        "ota_1": (0x320000, 0x300000),
    }.items():
        assert parts[name][2:] == (off, size), name
