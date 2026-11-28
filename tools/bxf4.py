"""BXF4 split binders: a BHF4 header file next to a BDF4 data file (Elden Ring's menu/hi/00_solo.tpfbhd + .tpfbdt,
the map tile tpfbhd/tpfbdt pairs, ...). The header holds the entry table, names and path-hash table; every entry's
data offset points into the data file, whose own header is 0x30 bytes ("BDF4").

    bhd = BHF4.read(Path("00_solo.tpfbhd").read_bytes())      # entries only; nothing of the data file is read
    bhd.entries: list[BxfEntry(id, name, size, data_offset, flags)]
    new_bhd = append_files(bhd_bytes, bdt_src, bdt_dst, [(name, data), ...])
        copies the data file to bdt_dst (streamed, never held in memory), appends the new files 16-aligned and
        returns the header bytes to write next to it; a same-named entry is re-pointed at the new data.

Self-contained apart from bnd4.py (path hash, prime search), so the pair runs outside the toolkit - the player-side
inject_knowledge.py of the Halo Weapons package uses it on the game's 2 GB 00_solo pair.
"""
import shutil
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bnd4 import FMT_COMPRESSION, FMT_IDS, FMT_LONG_OFFSETS, FMT_NAMES1, FMT_NAMES2, _is_prime, _reverse_bits, path_hash  # noqa: E402

BDF4_HEADER_SIZE = 0x30


@dataclass
class BxfEntry:
    id: int
    name: str
    size: int
    data_offset: int
    flags: int = 0x40
    raw_pad: int = -1


@dataclass
class BHF4:
    version: str = "07D7R6"
    unk04: int = 0
    unk05: int = 0
    big_endian: bool = False
    bit_big_endian: bool = True
    unicode: bool = False
    raw_format: int = 0x74
    extended: int = 4
    entries: list = field(default_factory=list)

    @property
    def format(self) -> int:
        return _reverse_bits(self.raw_format) if self.bit_big_endian else self.raw_format

    def _layout(self):
        f = self.format
        has_ids = bool(f & FMT_IDS)
        has_names = bool(f & (FMT_NAMES1 | FMT_NAMES2))
        has_comp = bool(f & FMT_COMPRESSION)
        long_off = bool(f & FMT_LONG_OFFSETS)
        size = 8 + 8 + (8 if has_comp else 0) + (8 if long_off else 4) + (4 if has_ids else 0) + (4 if has_names else 0)
        return has_ids, has_names, has_comp, long_off, size

    @classmethod
    def read(cls, data: bytes) -> "BHF4":
        assert data[:4] == b"BHF4", data[:4]
        self = cls()
        self.unk04, self.unk05 = data[4], data[5]
        self.big_endian = bool(data[9])
        self.bit_big_endian = bool(data[10])
        assert not self.big_endian, "big-endian BHF4 not supported"
        count = struct.unpack_from("<i", data, 0x0C)[0]
        header_size = struct.unpack_from("<q", data, 0x10)[0]
        self.version = data[0x18:0x20].rstrip(b"\x00").decode()
        entry_size = struct.unpack_from("<q", data, 0x20)[0]
        self.unicode = bool(data[0x30])
        self.raw_format = data[0x31]
        self.extended = data[0x32]
        has_ids, has_names, has_comp, long_off, size = self._layout()
        assert size == entry_size, (size, entry_size, hex(self.raw_format))
        p = header_size
        for _ in range(count):
            flags = data[p]
            raw_pad = struct.unpack_from("<i", data, p + 4)[0]
            q = p + 8
            comp = struct.unpack_from("<q", data, q)[0]
            q += 8
            if has_comp:
                usize = struct.unpack_from("<q", data, q)[0]
                q += 8
                assert usize == comp, "compressed BXF4 entries not supported"
            if long_off:
                doff = struct.unpack_from("<q", data, q)[0]
                q += 8
            else:
                doff = struct.unpack_from("<I", data, q)[0]
                q += 4
            fid = -1
            if has_ids:
                fid = struct.unpack_from("<i", data, q)[0]
                q += 4
            name = ""
            if has_names:
                noff = struct.unpack_from("<I", data, q)[0]
                if self.unicode:
                    end = noff
                    while data[end:end + 2] != b"\x00\x00":
                        end += 2
                    name = data[noff:end].decode("utf-16-le")
                else:
                    name = data[noff:data.index(b"\x00", noff)].decode("shift_jis")
            self.entries.append(BxfEntry(fid, name, comp, doff, flags, raw_pad))
            p += entry_size
        return self

    def write(self) -> bytes:
        has_ids, has_names, has_comp, long_off, entry_size = self._layout()
        count = len(self.entries)
        out = bytearray(64)
        out += b"\x00" * (entry_size * count)
        name_offs = []
        for e in self.entries:
            name_offs.append(len(out))
            out += e.name.encode("utf-16-le" if self.unicode else "shift_jis") + (b"\x00\x00" if self.unicode else b"\x00")
        hash_off = 0
        if self.extended == 4:
            while len(out) % 8:
                out.append(0)
            hash_off = len(out)
            out += self._hash_table(hash_off)
        p = 64
        for e, noff in zip(self.entries, name_offs):
            struct.pack_into("<Bxxxi", out, p, e.flags, e.raw_pad)
            p += 8
            struct.pack_into("<q", out, p, e.size)
            p += 8
            if has_comp:
                struct.pack_into("<q", out, p, e.size)
                p += 8
            if long_off:
                struct.pack_into("<q", out, p, e.data_offset)
                p += 8
            else:
                if e.data_offset > 0xFFFFFFFF:
                    raise ValueError(f"{e.name}: data offset {e.data_offset} does not fit the 32-bit offset field")
                struct.pack_into("<I", out, p, e.data_offset)
                p += 4
            if has_ids:
                struct.pack_into("<i", out, p, e.id)
                p += 4
            if has_names:
                struct.pack_into("<I", out, p, noff)
                p += 4
        hdr = struct.pack("<4sBBBBBBBBi", b"BHF4", self.unk04, self.unk05, 0, 0, 0, int(self.big_endian),
                          int(self.bit_big_endian), 0, count)
        hdr += struct.pack("<q8sqq", 64, self.version.encode().ljust(8, b"\x00"), entry_size, 0)
        hdr += struct.pack("<BBBBiq", int(self.unicode), self.raw_format, self.extended, 0, 0, hash_off)
        assert len(hdr) == 64
        out[:64] = hdr
        return bytes(out)

    def _hash_table(self, table_off: int) -> bytes:
        n = len(self.entries)
        groups = max(n // 7, 1)
        while not _is_prime(groups):
            groups += 1
        lists = [[] for _ in range(groups)]
        for i, e in enumerate(self.entries):
            h = path_hash(e.name)
            lists[h % groups].append((h, i))
        for lst in lists:
            lst.sort(key=lambda t: t[0])
        buckets = bytearray()
        hashes = bytearray()
        idx = 0
        for lst in lists:
            buckets += struct.pack("<ii", len(lst), idx)
            for h, i in lst:
                hashes += struct.pack("<Ii", h, i)
                idx += 1
        hashes_off = table_off + 16 + len(buckets)
        return struct.pack("<qII", hashes_off, groups, 0x00080810) + bytes(buckets) + bytes(hashes)

    def get(self, name: str):
        want = name.split("\\")[-1].lower()
        for e in self.entries:
            if e.name.split("\\")[-1].lower() == want:
                return e
        return None


def append_files(bhd: bytes, bdt_src: Path, bdt_dst: Path, new_files: list, ids=None,
                 progress=None) -> bytes:
    """Copy bdt_src to bdt_dst and append new_files [(name, data), ...] 16-aligned; return the new header bytes.
    `name` is the full binder path (e.g. '00_Solo\\MENU_Knowledge_30000.tpf.dcx'); an existing entry of that
    name is re-pointed at the new data. New ids continue after the largest id unless `ids` is given. With
    bdt_dst == bdt_src the data is appended in place (nothing existing is rewritten)."""
    bdt_src, bdt_dst = Path(bdt_src), Path(bdt_dst)
    in_place = bdt_src.resolve() == bdt_dst.resolve()
    header = BHF4.read(bhd)
    with bdt_src.open("rb") as f:
        magic = f.read(4)
    if magic != b"BDF4":
        raise ValueError(f"{bdt_src}: not a BDF4 data file ({magic!r})")
    if in_place:
        # appending only: the existing bytes are never touched, and the header is written by the caller afterwards
        if progress:
            progress(f"appending to {bdt_src} in place ({bdt_src.stat().st_size / 1e9:.2f} GB)")
    else:
        bdt_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(bdt_src, bdt_dst)
        if progress:
            progress(f"copied {bdt_src.name} ({bdt_dst.stat().st_size / 1e9:.2f} GB)")
    next_id = max((e.id for e in header.entries), default=-1) + 1
    with bdt_dst.open("r+b") as f:
        f.seek(0, 2)
        for k, (name, data) in enumerate(new_files):
            while f.tell() % 16:
                f.write(b"\x00")
            off = f.tell()
            f.write(data)
            existing = header.get(name)
            if existing is not None:
                existing.size, existing.data_offset = len(data), off
            else:
                fid = ids[k] if ids else next_id
                next_id = max(next_id, fid + 1)
                header.entries.append(BxfEntry(fid, name, len(data), off))
            if progress:
                progress(f"appended {name} ({len(data)} B at {off})")
    return header.write()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("bxf4.py FILE.tpfbhd   - list the entries")
    h = BHF4.read(Path(sys.argv[1]).read_bytes())
    print(f"{len(h.entries)} entries, version {h.version}, unicode {h.unicode}, format 0x{h.raw_format:02x}, extended {h.extended}")
    for e in h.entries[:20]:
        print(f"  id {e.id:6d}  {e.size:10d} B @ {e.data_offset:12d}  {e.name}")
    if len(h.entries) > 20:
        print("  ...")
