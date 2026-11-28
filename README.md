# fromsoft-modkit

Command-line tools and reference notes for working with FromSoftware game files — built while porting a
Dark Souls: Prepare to Die Edition weapon mod to Elden Ring. Linux-friendly (no Windows-only tools required);
Python 3.13+, Node 22.15+ for Elden Ring's ZSTD-compressed regulation, g++ for Oodle (KRAK) decompression, cmake for the BC7 encoder.

Start with **[docs/reference.md](docs/reference.md)** — file layouts, PARAM/TAE format details, the Elden Ring
crossbow slot map, how Ashes of War are wired, and the animation conversion pipeline.

## Setup

```bash
bash vendor/setup.sh          # clones pinned Soulstruct, Soulstruct-Havok, constrata, Paramdex, DSAnimStudio templates, ooz, bc7enc_rdo; applies patches, builds oozdec + bc7enc (g++, cmake)
pip install numpy scipy cryptography
```

Nothing is copied from those projects into this repo; `vendor/` is populated locally (and git-ignored) at pinned
commits, with our fixes applied from `vendor/patches/`.

## Tools (`tools/`)

| Tool | Purpose |
|---|---|
| `bnd_tools.py FILE` | List any BND3/BND4 binder, DCX-compressed or not |
| `dcx.py IN [OUT]` / `--pack IN OUT` | Unwrap any DCX (DFLT, KRAK via vendored ooz, ZSTD via Node) or wrap as DFLT; `compress_zstd` for ER 1.12+ regulation |
| `bnd3_list.py BND` / `dump_rows.py BND Param [regex]` | DS1 GameParam: list PARAMs, dump row IDs/names |
| `paramdecode.py BND Param ids…` / `--diff base others…` | DS1 rows decoded with the real paramdefs; diff rows field by field |
| `tae_ptde.py` / `tae64.py [-v] TAE…` | Dump TAE animations and events (DS1 32-bit / DSR-DS3-ER 64-bit) |
| `tae3.py roundtrip|dump TAE…` | Elden Ring TAE reader **and writer** (byte-identical round trip); import as a library to build TAEs |
| `tae_events.py` / `tae_dump.py TAE [ids] [--types …]` | Encode/decode ER event payloads by field name; readable event dump with group types |
| `bnd4.py BINDER` | BND4 reader/writer (+ DCX; DFLT standalone, KRAK/ZSTD through dcx.py) — build or patch anibnd/regulation binders |
| `tae_catalog.py TAE…` | One line per animation: bullets, FFX, sounds, SpEffects, flags |
| `tae_template.py GAME [event ids]` | DSAnimStudio event definitions (field layouts, enums) for DS1/DS3/ER/… |
| `er_regulation.py regulation.bin OUT.parambnd` | Decrypt + decompress Elden Ring's regulation into a raw BND4; `write_regulation(bnd_bytes)` packs it back (ZSTD + AES) |
| `er_regulation_merge.py BASE OURS THEIRS OUT.bin` | Three-way merge of regulation.bin files (vanilla / this mod / another mod): rows changed by only one side taken as they are, rows changed by both merged field by field (Paramdex defs), same-field clashes reported and settled by `--prefer` |
| `er_param.py BND Param ids…` | Decode Elden Ring PARAM rows (Paramdex defs + row names); `encode_row` / `rebuild_param` add or replace rows (64-bit PARAM writer) |
| `ds1_anim_load.py HKX…` | Load DS1 animations, including Havok Content Tools exports |
| `convert_anim_ds1_to_er.py [--verify] OUT_DIR HKX…` | Convert DS1 (hk2010) animations to Elden Ring (hk2018) tagfiles |
| `er_hkx.py FILE…` / `--transplant OURS DONOR OUT` | Havok tagfile section walker; transplant a vanilla ER clip's TYPE section (TNA1/TBDY) into a converted clip, remapping ITEM/PTCH type indices |
| `er_behavior.py GRAPH.hkx a046_037110…` (library) | Elden Ring behavior graph (`c0000.behbnd.dcx` → Behaviors) surgery: `register_categories` clones a base category's clip generators for new TAE categories under every selector; `add_variable` + `wrap_categories` / `wrap_alternates` put an HKS-settable variable switch (selector or parametric blend) between a category's clips and alternates; `validate`, `children_report` |
| `fmg.py` (library) | FMG text tables, version 2 / 64-bit (DS3, Sekiro, Elden Ring): read, edit `entries`, write byte-identically; new ids get their own groups |
| `bxf4.py FILE.tpfbhd` (library) | BXF4 split binders (BHF4 header + BDF4 data: `menu/hi/00_solo.tpfbhd` + `.tpfbdt`): list, byte-faithful header rewrite with the path-hash table, `append_files` (streamed copy of the multi-GB data file + 16-aligned appends, same-named entries re-pointed) |
| `er_icons.py 01_common.sblytbnd.dcx [01_common.tpf.dcx]` (library) | Elden Ring menu icons: describe the icon layouts/sheets; `splice_icons` puts new `iconId`s into free cells of an existing sheet (only those cells' BC7 blocks and the layout's SubTexture list change); `pack_icons` + `add_sheet` add a sheet of their own instead; `overwrite_icon` repaints one icon in place |
| `jma.py FILE…` (library) | Halo JMA-family animations (JMA/JMM/JMT…, the MCC mod tools' text format): node tree, per-frame local transforms (quaternions un-inverted), `world(f)`, Halo→FromSoft axis map (a reflection: `vec_to_fromsoft`, `rot_to_fromsoft`) |
| `flver_info.py FILE [--verts] [--json OUT]` | Dump a FLVER (or every FLVER/TPF in a partsbnd/chrbnd): header, bones, dummies, materials, GX items, meshes, layouts, textures |
| `er_model.py` (library) | Build Elden Ring parts models: FLVER 0x2001A + TPF + partsbnd from mesh arrays, conventions learned from a vanilla reference (`ERProfile`) |
| `dds_tools.py info\|png FILE.dds` | DDS helpers: decode to RGBA, encode BC1/BC3/BC4/BC5/BC7 with mip chains (vendored bc7enc_rdo; Pillow fallback), legacy ↔ DX10 (sRGB) headers — no texconv needed |

Run tools with `python3 -I tools/<tool>.py …` (isolated mode) when the inputs are untrusted files.

## Layout

```
tools/      the scripts (import modkit_env first; it finds vendor/)
vendor/     setup.sh, patches/, shims/  (+ the cloned libraries, ignored by git)
docs/       reference notes
```

## License

Scripts and docs in this repository are the author's; choose and add a LICENSE file. Vendored projects keep
their own licenses (Soulstruct and Soulstruct-Havok are GPL-3.0; bc7enc_rdo MIT; ooz is "open source Kraken decompressor" by powzix, no license file upstream; Paramdex and DSAnimStudio see upstream).
