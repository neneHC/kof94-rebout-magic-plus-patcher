#!/usr/bin/env python3
"""Patcher CLI para The King of Fighters '94 Re-Bout (PS2) - Arcade Mod / Edit Play / Magic Plus."""

from __future__ import annotations

import argparse
import shutil
import struct
import sys
from pathlib import Path
from typing import Iterable

VADDR_TO_FILE_OFFSET = 0xFFF00
SECTOR_SIZE = 2048
PVD_SECTOR = 16
SK_PV_SIZE = 229376  # 512*256 pixels + 256*4 palette + zero padding

# Rotina Magic Plus em 0x003f15f8 (substitui código morto após 0x003f15f0: jr $ra; nop)
MAGIC_PLUS_CAVE_VADDR = 0x003F15F8
MAGIC_PLUS_HOOK_VADDR = 0x00276C8C
MAGIC_PLUS_HOOK_ORIG = 0x0C0DB1EC  # jal 0x0036c7b0
MAGIC_PLUS_HOOK_NEW = (0x03 << 26) | (MAGIC_PLUS_CAVE_VADDR >> 2)
MAGIC_PLUS_INSNS = [
    0x3C020054,  # lui   $2, 0x54
    0x9043CD78,  # lbu   $3, -0x3288($2)   # 0x0053cd78 (2 = em partida)
    0x24080002,  # addiu $8, $zero, 2
    0x14680010,  # bne   $3, $8, +0x10     # -> 0x003f1648
    0x00000000,  # nop
    0x3C080055,  # lui   $8, 0x55
    0x25097A30,  # addiu $9, $8, 0x7a30    # P1 struct
    0x25087C50,  # addiu $8, $8, 0x7c50    # P2 struct
    0x2403007F,  # addiu $3, $zero, 0x7f   # Power MAX (127)
    0xA5230118,  # sh    $3, 0x118($9)
    0xA5030118,  # sh    $3, 0x118($8)
    0x24030258,  # addiu $3, $zero, 0x258  # MAX timer (600 frames)
    0xA5230150,  # sh    $3, 0x150($9)
    0xA5030150,  # sh    $3, 0x150($8)
    0x952200E4,  # lhu   $2, 0xe4($9)
    0x34420001,  # ori   $2, $2, 0x1
    0xA52200E4,  # sh    $2, 0xe4($9)
    0x950300E4,  # lhu   $3, 0xe4($8)
    0x34630001,  # ori   $3, $3, 0x1
    0xA50300E4,  # sh    $3, 0xe4($8)
    0x080DB1EC,  # j     0x36c7b0          # tail-call função original
    0x00000000,  # nop
]

# Bloco de piscar PRESS START / INSERT COIN (usa 0x00537010 & 0x20)
BLINK_BLOCK = [
    0x3C020053,  # lui   $2, 0x53
    0x8C437010,  # lw    $3, 0x7010($2)
    0x30630020,  # andi  $3, $3, 0x20
    0x10600002,  # beqz  $3, +2
    0x24090080,  # addiu $9, $zero, 0x80
    0x00004825,  # move  $9, $zero
    0x90437000,  # lbu   $3, 0x7000($2)
    0x14600004,  # bnez  $3, +4
    0x00000000,  # nop
    0x3C04004D,  # lui   $4, 0x4d
    0x10000003,  # b     +3
    0x24842D30,  # addiu $4, $4, 0x2d30    # "INSERT COIN"
    0x3C04004B,  # lui   $4, 0x4b
    0x24844868,  # addiu $4, $4, 0x4868    # "PRESS START"
]

# Correções para o modo Edit Play 3v3 (seleção livre de trio + Rugal/Saisyu)
EDIT_PLAY_PATCHES_U32 = [
    (0x00276E20, (0xA06433C8, 0xA06033C8), 0xA06033C8),  # sb $zero, 0x33c8($3) -> 1P side
    (0x00218FE4, (0x30A50101, 0x30A50100), 0x30A50100),  # andi $5, $5, 0x100 (grade individual)
    (0x0038932C, (0x30420001, 0x30420000), 0x30420000),  # andi $2, $2, 0x0 (seleção individual)
    (0x003898C4, (0x30630001, 0x30630000), 0x30630000),  # andi $3, $3, 0x0 (cursor livre)
    (0x00389CC8, (0x30630001, 0x30630000), 0x30630000),  # andi $3, $3, 0x0 (cursor livre)
    (0x00387E7C, (0x104000C2, 0x00000000), 0x00000000),  # nop (libera Rugal/Saisyu)
    (0x003880AC, (0x30630004, 0x30630000), 0x30630000),  # andi $3, $3, 0x0 (desenha 3 slots)
    (0x003880C0, (0x30630004, 0x30630000), 0x30630000),  # andi $3, $3, 0x0 (loop de 3 chars)
    (0x0025A9D4, (0x10800036, 0x00000000), 0x00000000),  # nop (carrega trio 0x135..0x137)
]


def vaddr_to_off(vaddr: int) -> int:
    return vaddr - VADDR_TO_FILE_OFFSET


def find_iso_file(iso_path: Path, parts: Iterable[str]) -> tuple[int, int]:
    """Localiza offset em bytes e tamanho de um arquivo dentro da ISO9660."""
    target = [p.upper() for p in parts]
    with iso_path.open("rb") as f:
        f.seek(PVD_SECTOR * SECTOR_SIZE)
        pvd = f.read(SECTOR_SIZE)
        if pvd[1:6] != b"CD001":
            raise ValueError(f"Arquivo ISO9660 inválido: {iso_path}")
        root_lba = struct.unpack_from("<I", pvd, 158)[0]
        root_size = struct.unpack_from("<I", pvd, 166)[0]

        def walk(lba: int, size: int, idx: int) -> tuple[int, int]:
            f.seek(lba * SECTOR_SIZE)
            buf = f.read(size)
            pos = 0
            while pos < len(buf):
                rec_len = buf[pos]
                if rec_len == 0:
                    pos = ((pos // SECTOR_SIZE) + 1) * SECTOR_SIZE
                    continue
                name_len = buf[pos + 32]
                raw_name = buf[pos + 33 : pos + 33 + name_len].decode("ascii", errors="ignore")
                name = raw_name.split(";")[0].upper()
                file_lba = struct.unpack_from("<I", buf, pos + 2)[0]
                file_size = struct.unpack_from("<I", buf, pos + 10)[0]
                if name == target[idx]:
                    if idx + 1 == len(target):
                        return file_lba * SECTOR_SIZE, file_size
                    return walk(file_lba, file_size, idx + 1)
                pos += rec_len
            raise FileNotFoundError(f"Arquivo não encontrado na ISO: {'/'.join(target)}")

        return walk(root_lba, root_size, 0)


def patch_magic_plus(elf: bytearray) -> None:
    off = vaddr_to_off(MAGIC_PLUS_HOOK_VADDR)
    cur = struct.unpack_from("<I", elf, off)[0]
    if cur not in (MAGIC_PLUS_HOOK_ORIG, MAGIC_PLUS_HOOK_NEW):
        raise ValueError(f"Hook inesperado em 0x{MAGIC_PLUS_HOOK_VADDR:08x}: 0x{cur:08x}")
    struct.pack_into("<I", elf, off, MAGIC_PLUS_HOOK_NEW)

    cave_off = vaddr_to_off(MAGIC_PLUS_CAVE_VADDR)
    for idx, insn in enumerate(MAGIC_PLUS_INSNS):
        struct.pack_into("<I", elf, cave_off + idx * 4, insn)


def patch_blink_press_start(elf: bytearray) -> None:
    for base in (0x00276BC8, 0x00276C1C):
        off = vaddr_to_off(base)
        for idx, insn in enumerate(BLINK_BLOCK):
            struct.pack_into("<I", elf, off + idx * 4, insn)

    block3 = list(BLINK_BLOCK)
    block3[10] = 0x10000004  # b 0x00276cdc
    block3.append(0x00000000)  # nop em 0x00276cd8
    off3 = vaddr_to_off(0x00276CA0)
    for idx, insn in enumerate(block3):
        struct.pack_into("<I", elf, off3 + idx * 4, insn)


def patch_coin_sfx(elf: bytearray, sound_id: int = 0x121) -> int:
    """Altera addiu $4, $zero, <id> logo após jal 0x26e370 no handler de ficha."""
    jal_play_sound = (0x03 << 26) | (0x0026E370 >> 2)
    target_insn = 0x24040000 | (sound_id & 0xFFFF)
    for vaddr in (0x00276840, 0x0027683C):
        off = vaddr_to_off(vaddr)
        if struct.unpack_from("<I", elf, off)[0] == jal_play_sound:
            arg_off = off + 4
            cur = struct.unpack_from("<I", elf, arg_off)[0]
            if (cur >> 16) != 0x2404:
                raise ValueError(f"Instrução de argumento inesperada em 0x{vaddr+4:08x}: 0x{cur:08x}")
            struct.pack_into("<I", elf, arg_off, target_insn)
            return vaddr + 4
    raise ValueError("Chamada jal 0x26e370 de inserir ficha não encontrada (ISO não é Arcade Mod?).")


def patch_edit_play_3v3(elf: bytearray) -> None:
    mode_off = vaddr_to_off(0x004B6604)
    cur_mode = struct.unpack_from("<H", elf, mode_off)[0]
    if cur_mode not in (0x0004, 0x0005, 0x0001):
        raise ValueError(f"Valor inesperado em table[2] (0x004b6604): 0x{cur_mode:04x}")
    struct.pack_into("<H", elf, mode_off, 0x0001)

    for vaddr, valid_vals, new_val in EDIT_PLAY_PATCHES_U32:
        off = vaddr_to_off(vaddr)
        cur = struct.unpack_from("<I", elf, off)[0]
        if cur not in valid_vals:
            raise ValueError(f"Instrução inesperada em 0x{vaddr:08x}: 0x{cur:08x}")
        struct.pack_into("<I", elf, off, new_val)


def build_sk_pv_dat(image_path: Path) -> bytes:
    """Converte imagem (PNG/JPG) para DATA/SK_PV.DAT (512x256, 256 cores + CSM1)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Dependências ausentes: instale Pillow e numpy (pip install -r requirements.txt).") from exc

    src = Image.open(image_path)
    if src.mode in ("RGBA", "LA") or (src.mode == "P" and "transparency" in src.info):
        bg = Image.new("RGB", src.size, (0, 0, 0))
        rgba = src.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[3])
        img = bg.resize((512, 256), Image.LANCZOS)
    else:
        img = src.convert("RGB").resize((512, 256), Image.LANCZOS)

    quantized = img.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    pixels = np.array(quantized, dtype=np.uint8)
    raw_pal = np.array(quantized.getpalette(), dtype=np.uint8).reshape((256, 3))

    pal_rgba = np.zeros((256, 4), dtype=np.uint8)
    pal_rgba[:, :3] = raw_pal
    pal_rgba[:, 3] = 0x80

    swiz_pal = np.zeros((256, 4), dtype=np.uint8)
    for i in range(256):
        swiz_idx = (i & 0xE7) | ((i & 0x08) << 1) | ((i & 0x10) >> 1)
        swiz_pal[swiz_idx] = pal_rgba[i]

    out = bytearray(SK_PV_SIZE)
    out[0:0x20000] = pixels.tobytes()
    out[0x20000:0x20400] = swiz_pal.tobytes()
    return bytes(out)


def parse_args() -> argparse.Namespace:
    default_title = Path(__file__).resolve().parent / "assets" / "logo3.png"
    parser = argparse.ArgumentParser(
        prog="patch_magic_plus.py",
        description=(
            "Aplica os patches Magic Plus (barra de especial sempre cheia), correção Edit Play 3v3, "
            "PRESS START piscando, som de ficha e tela título customizada em uma ISO de KOF '94 Re-Bout (PS2)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemplos:\n"
            "  python3 patch_magic_plus.py -rom \"KOF94_EditPlay.iso\"\n"
            "  python3 patch_magic_plus.py -rom \"KOF94_EditPlay.iso\" -title \"minha_logo.png\"\n"
            "  python3 patch_magic_plus.py -rom \"KOF94_EditPlay.iso\" -o \"KOF94_MagicPlus.iso\""
        ),
    )
    parser.add_argument(
        "-rom",
        "--rom",
        required=True,
        type=Path,
        help="Caminho da ISO base (Arcade Mod / Edit Play).",
    )
    parser.add_argument(
        "-title",
        "--title",
        type=Path,
        default=default_title,
        help=f"Caminho da imagem para a tela título (opcional, padrão: {default_title.name}).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Caminho da ISO de saída (padrão: '<nome_da_rom> - Magic Plus.iso').",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Modifica a ISO informada em -rom diretamente, sem criar cópia.",
    )
    parser.add_argument("--no-magic", action="store_true", help="Não aplica o patch Magic Plus (especial infinito).")
    parser.add_argument("--no-edit-fix", action="store_true", help="Não aplica a correção do modo Edit Play 3v3.")
    parser.add_argument("--no-blink", action="store_true", help="Não faz o PRESS START piscar.")
    parser.add_argument("--no-sound", action="store_true", help="Não altera o som de inserir ficha (mantém 0xa).")
    parser.add_argument("--no-title", action="store_true", help="Não altera a imagem da tela título (DATA/SK_PV.DAT).")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rom_path: Path = args.rom
    if not rom_path.is_file():
        print(f"Erro: ROM não encontrada: {rom_path}", file=sys.stderr)
        return 1

    if not args.no_title and not args.title.is_file():
        print(f"Erro: imagem de tela título não encontrada: {args.title}", file=sys.stderr)
        return 1

    if args.in_place:
        target_iso = rom_path
    else:
        target_iso = args.output or rom_path.with_name(f"{rom_path.stem} - Magic Plus{rom_path.suffix}")
        if target_iso.resolve() == rom_path.resolve():
            print("Erro: caminho de saída é igual ao de entrada (use --in-place).", file=sys.stderr)
            return 1
        print(f"Copiando ISO base para: {target_iso}")
        shutil.copy2(rom_path, target_iso)

    slps_off, slps_size = find_iso_file(target_iso, ["SLPS_254.48"])
    skpv_off, skpv_size = find_iso_file(target_iso, ["DATA", "SK_PV.DAT"])
    print(f"SLPS_254.48 encontrado em 0x{slps_off:x} ({slps_size} bytes)")
    print(f"DATA/SK_PV.DAT encontrado em 0x{skpv_off:x} ({skpv_size} bytes)")

    with target_iso.open("rb") as f:
        f.seek(slps_off)
        elf = bytearray(f.read(slps_size))

    if elf[:4] != b"\x7fELF":
        print("Erro: SLPS_254.48 inválido na ISO.", file=sys.stderr)
        return 1

    if not args.no_edit_fix:
        patch_edit_play_3v3(elf)
        print("[OK] Correção Edit Play 3v3 aplicada.")

    if not args.no_magic:
        patch_magic_plus(elf)
        print("[OK] Magic Plus (especial sempre cheio) aplicado.")

    if not args.no_blink:
        patch_blink_press_start(elf)
        print("[OK] PRESS START piscando aplicado.")

    if not args.no_sound:
        sfx_vaddr = patch_coin_sfx(elf, 0x121)
        print(f"[OK] Som de ficha alterado para 0x121 em 0x{sfx_vaddr:08x}.")

    sk_pv_bytes = None
    if not args.no_title:
        if skpv_size != SK_PV_SIZE:
            raise ValueError(f"Tamanho inesperado de DATA/SK_PV.DAT: {skpv_size} bytes")
        sk_pv_bytes = build_sk_pv_dat(args.title)
        print(f"[OK] Tela título convertida de: {args.title}")

    with target_iso.open("r+b") as f:
        f.seek(slps_off)
        f.write(elf)
        if sk_pv_bytes is not None:
            f.seek(skpv_off)
            f.write(sk_pv_bytes)

    with target_iso.open("rb") as f:
        f.seek(slps_off)
        assert f.read(slps_size) == bytes(elf), "Falha na verificação de SLPS_254.48"
        if sk_pv_bytes is not None:
            f.seek(skpv_off)
            assert f.read(skpv_size) == sk_pv_bytes, "Falha na verificação de DATA/SK_PV.DAT"

    print(f"Concluído e verificado com sucesso: {target_iso}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
