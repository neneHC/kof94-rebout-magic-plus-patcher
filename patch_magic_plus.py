#!/usr/bin/env python3
"""Patcher CLI para The King of Fighters '94 Re-Bout (PS2) - Arcade Mod / Edit Play / Magic Plus."""

from __future__ import annotations

import argparse
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable

VADDR_TO_FILE_OFFSET = 0xFFF00
SECTOR_SIZE = 2048
PVD_SECTOR = 16
SK_PV_SIZE = 229376  # 512*256 pixels + 256*4 palette + zero padding
MOVIE_AFS_SIZE = 118364160
OPENING_AFS_SIZE = 116205568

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

# Base do Arcade Mod (diferença de SLPS_254.48 entre Special Genteiban.iso e Arcade Mod.iso,
# excluindo logos iniciais e auto-skip da intro que têm flags próprias)
ARCADE_MOD_DETECT_VADDR = 0x00267810
ARCADE_MOD_ORIG_WORD = 0x03E00008
ARCADE_MOD_PATCHED_WORD = 0x0809DA00
ARCADE_MOD_BASE_CHUNKS: list[tuple[int, bytes]] = [
    (0x00264B18, bytes.fromhex("28db0908")),
    (0x00264BEC, bytes.fromhex("3edb090c")),
    (0x00264C24, bytes.fromhex("3edb090c")),
    (0x00267810, bytes.fromhex("00da0908")),
    (0x00276780, bytes.fromhex("5300023c007043900400601000000000ffff632454d30f08007043a00800e003000000005300023c007043900400601000000000ffff632410d30f08007043a00800e003000000005300023c007043900400601000000000ffff632424d10f08007043a00800e003000000005201023c003440a0b83340a0e8db0908c83340a0f0ffbd270000bfff5201023ce21f4394ee1f44942518640001006330090060105300023c007044906300852c0500a0100000000001008424007044a0dcb8090c0a0004245300023c00704390220060145400023c78cd439002000424070064145500023c70ce43900400601478cf43900300042418006414000000005201023ce01f4394f7ff6330e01f43a4e21f4394f7ff6330e21f43a4ec1f4394f7ff6330ec1f43a4ee1f4394f7ff6330ee1f43a45500023c98944390f5006330989443a099944390f5006330999443a09a944390f50063309a9443a00000bfdf0800e0031000bd27")),
    (0x00276950, bytes.fromhex("0c00001000000000000000000000000004000000000000100e0000000000000000000000000000003f00000000000000003932250660072006000000000000006000000000000000140000000000000005000000")),
    (0x002769A8, bytes.fromhex("08000000000000000180000000408b6013355100000000000800000008000000000000000000000080000000800000008000000080000000006c0000007200000000000000000000f81f0000f80f000000000000000000008000000080000000800000008000000000940000008e0000000000000000000000000070000000000000000000000000534b5f50562e44415400000080ffbd270000bfff5300023c1470438c070060140000000001000324147043ac2700043c306a8424d879080cd901053c1000a427003905240800062413000724254000002548000000020a246e05040c00010b248832040c252000001000a4273806040cd901053c252000009004040c252800001000a427003b05240100062425380000254000002548000010000a246e05040c10000b248832040c252000001000a4273806040cdb01053c252000009004040c252800008832040c252000006e01023c4841448c2700053c620a040c5069a5240110033c00a0648c00018430fdff8014000000000000bfdf0800e0038000bd27f0ffbd270000bfffb901023c584640ac5300023c1070438c01006324107043ac007044900a0005241b00850012300000103800003000c6243000e7244544033c43526334047043ac2020033c49546334087043ac0b7046a00c7047a00d7040a004704424f8000524a80106246000072409000824f8b70d0c800009245400023c78cd43900200052418006510000000008fda090c000000005300023c0070439009006014800009241070438c200063300200601000000000254800004d00043c03000010302d84244b00043c68488424e80005245c01062450000724f8b70d0c0b0008241d000010000000005300023c0070439009006014800009241070438c200063300200601000000000254800004d00043c03000010302d84244b00043c684884245500023cc0ce4390010065300300a0144c0005240400001000000000020065300500a014640105240800062450000724f8b70d0c0b000824ecb10d0c000000000000bfdf0800e0031000bd275300023c0070439005006010800009244b00043c6848842408000010000000001070438c200063300200601000000000254800004d00043c302d8424e80005245c01062450000724f8b70d0c0b00082415930908000000005300023c0070439008006014000000001070438c200063300200601000000000254800004d00043c302d8424f8b70d0800000000")),
    (0x0027748C, bytes.fromhex("ec678424")),
    (0x00277498, bytes.fromhex("fbd9090c")),
    (0x002C318C, bytes.fromhex("ccda090c")),
    (0x003F15F0, bytes.fromhex("0800e00300000000")),
    (0x003F5550, bytes.fromhex("e0d9090c")),
    (0x003F5560, bytes.fromhex("e9d9090c")),
    (0x003F5580, bytes.fromhex("f2d9090c")),
    (0x003F5590, bytes.fromhex("f2d9090c")),
]

ARCADE_MOD_ORIG_CHUNKS: list[tuple[int, bytes]] = [
    (0x00264B18, bytes.fromhex("f8b70d0c")),
    (0x00264BEC, bytes.fromhex("f8b70d0c")),
    (0x00264C24, bytes.fromhex("f8b70d0c")),
    (0x00267810, bytes.fromhex("0800e003")),
    (0x00276780, bytes.fromhex("e0ffbd275201023c1000bfff0000b07fe61f43945201023cf21f429425106200ffff5030500002322a0040140000000080020624c0010724cc010a3c2d2000002d2800002d40c0002d48e000006b4a254cbd0d0cf0ff0b345201023c80020624d8334a8cc00107242d2000002d2800002d40c0002d48e0004cbd0d0cf3ff0b345201023c4500043c0034459070bb842408cd090cf1ff06345201043c5201033ce21f8494ee1f639425188300ffff633000206330ffff63302b18030001006338231803001e00601000000000360000101000bfdfdcb8090c200104245201023c10000332003444805201023c010084240b006014003444a03c1604003f1602000b0040040000000009004128c8ff2014000000005201023cc5ff0010003440a0feff84245201023cf3ff0010003444a0080004245201023cbdff0010003444a0010003245400023cc0c443a0210104245201023c003443805201023ca4b8090cb93343a0")),
    (0x00276950, bytes.fromhex("98c00d0c0000b07f5201033c5201023cc001638c2d200000d0bf0d0cd83343acd0bf0d0c010004242700043c54b8090c806784245201033c5201023ce61f6394f21f429425106200ffff50305000023243004014")),
    (0x002769A8, bytes.fromhex("80020624c0010724cc010a3c2d2000002d2800002d40c0002d48e000006b4a254cbd0d0cf0ff0b345201023c80020624d8334a8cc00107242d2000002d2800002d40c0002d48e0004cbd0d0cf3ff0b345201023c4500043c0034459070bb842408cd090cf1ff06345201043c5201033ce21f8494ee1f639425188300ffff633000206330ffff63302b18030001006338231803003700601400000000010003245400023cc0c443a0210104245201023c003443805201023ca4b8090cb93343a05201023c5201033ce21f45945201023c0020a53000344480ffffa5304b00023c8020040040664224211044002b200500010085380000448c54b8090cc83365a01d0000101000bfdfdcb8090c200104245201023c10000332003444805201023c010084240b006014003444a03c1604003f1602000b0040040000000009004128afff2014000000005201023cacff0010003440a0feff84245201023cf3ff0010003444a0080004245201023ca4ff0010003444a01000bfdf0000b07b0800e0032000bd2700000000e0ffbd275201023c1000bfff0000b07fe61f43945201023cf21f429425106200ffff5030500002324e0040140000000080020624c0010724cc010a3c2d2000002d2800002d40c0002d48e000006b4a254cbd0d0cf0ff0b345201023c80020624d8334a8cc00107242d2000002d2800002d40c0002d48e0004cbd0d0cf3ff0b345201023c4500043c0034459050bd842408cd090cf1ff06345201043c5201033ce21f8494ee1f639425188300ffff633000206330ffff63302b18030001006338231803004200601400000000020003245400023cc0c443a05201023c03000324003444805201023c0c008314ba3344a0a4b8090c210104245201033c2700043cb93365905201023c4069842454b8090c003445a02f0000101000bfdfe0c00d0c00000000a4b8090c210104245201023ca4ad0d0c003444802d20000098c00d0c010005240100042498c00d0c0f0005245201043c5201033cc001848c1c000010d83364acdcb8090c200104245201023c10000332003444805201023c010085240b006014003445a03c1605003f1602000b0040040000000004004128a4ff2014000000005201023ca1ff0010003440a0feffa5245201023cf3ff0010003445a0030005245201023c99ff0010003445a01000bfdf0000b07b0800e0032000bd27f0ffbd275201023c0000bfff01000424003440a098c00d0c0f000524")),
    (0x0027748C, bytes.fromhex("60728424")),
    (0x00277498, bytes.fromhex("98dc090c")),
    (0x002C318C, bytes.fromhex("ecb10d0c")),
    (0x003F15F0, bytes.fromhex("f0ffbd275700033c")),
    (0x003F5550, bytes.fromhex("54d30f0c")),
    (0x003F5560, bytes.fromhex("10d30f0c")),
    (0x003F5580, bytes.fromhex("24d10f0c")),
    (0x003F5590, bytes.fromhex("24d10f0c")),
]
MAGIC_PLUS_CAVE_ORIG = bytes.fromhex("0000bfffd0cc648c00ff033c2418830030006014000000005400033c80c46394000163300b006010000000007f00033c2418830007006014000000005500043c60cf842400008390800063380c000010000083a05400033cf8c4638c1d00601400000000b601033cf067638c010063300500601000000000170000100000bfdf1400001000000000dcb8090c")

# Blocos originais da HUD (Arcade Mod, sem piscar o PRESS START)
BLINK_ORIG_1_2 = [
    0x3C020053,  # lui   $2, 0x53
    0x90437000,  # lbu   $3, 0x7000($2)
    0x14600009,  # bnez  $3, +9
    0x24090080,  # addiu $9, $zero, 0x80
    0x8C437010,  # lw    $3, 0x7010($2)
    0x30630020,  # andi  $3, $3, 0x20
    0x10600002,  # beqz  $3, +2
    0x00000000,  # nop
    0x00004825,  # move  $9, $zero
]

BLINK_ORIG_3 = [
    0x3C020053,  # lui   $2, 0x53
    0x90437000,  # lbu   $3, 0x7000($2)
    0x10600005,  # beqz  $3, +5
    0x24090080,  # addiu $9, $zero, 0x80
    0x3C04004B,  # lui   $4, 0x4b
    0x24844868,  # addiu $4, $4, 0x4868    # "PRESS START"
    0x10000008,  # b     +8
    0x00000000,  # nop
    0x8C437010,  # lw    $3, 0x7010($2)
    0x30630020,  # andi  $3, $3, 0x20
    0x10600002,  # beqz  $3, +2
    0x00000000,  # nop
    0x00004825,  # move  $9, $zero
    0x3C04004D,  # lui   $4, 0x4d
    0x24842D30,  # addiu $4, $4, 0x2d30    # "INSERT COIN"
]

# Patches de boot do Arcade Mod (logos iniciais e vídeo de abertura MOVIE.AFS)
ARCADE_LOGO_PATCHES = [
    (0x003F5A88, 0x0C09A93C, 0x00000000),  # jal 0x0026a4f0 (logos iniciais) <-> nop
    (0x003F5AB8, 0x0C0DAB44, 0x00000000),  # jal 0x0036ad10 (boot logo/áudio) <-> nop
]
ARCADE_INTRO_PATCH = (0x0036BA88, 0x3C020152, 0x1000000B)  # lui $v0, 0x152 <-> b 0x0036bab8 (auto-skip)
CLEAN_INTRO_PATCH = (0x0036BE94, 0x24040003, 0x24040002)  # addiu $a0, $zero, 3 (MOVIE.AFS) <-> 2 (OPENING.AFS)
# Permite sair do vídeo de introdução com START (0x8) ou SELECT/Ficha (0x1)
INTRO_COIN_SKIP_PATCHES = [
    (0x0036BA94, 0x30420008, 0x30420009),  # andi $v0, $v0, 0x9 (P1 START|SELECT)
    (0x0036BA98, 0x10430007, 0x14400007),  # bne  $v0, $zero, 0x0036bab8
    (0x0036BAA8, 0x30420008, 0x30420009),  # andi $v0, $v0, 0x9 (P2 START|SELECT)
    (0x0036BAAC, 0x14430024, 0x10400024),  # beq  $v0, $zero, 0x0036bb40
]

# Evita que 0x00276b30 desenhe SK_PV.DAT / HUD antes de sair das logos/intro (flag em 0x00537018)
BOOT_FLASH_FIX_CAVE_VADDR = 0x003F1650
BOOT_FLASH_FIX_INSNS = [
    # 0x003f1650: chamado de 0x002767f8 (ao entrar na tela título/arcade)
    0x3C020053,  # lui   $2, 0x53
    0x24030001,  # addiu $3, $zero, 1
    0xAC437018,  # sw    $3, 0x7018($2)
    0x0809DBE8,  # j     0x00276fa0
    0x00000000,  # nop
    # 0x003f1664: chamado de 0x002c318c (loop principal)
    0x3C020053,  # lui   $2, 0x53
    0x8C437018,  # lw    $3, 0x7018($2)
    0x10600002,  # beqz  $3, +2
    0x00000000,  # nop
    0x0809DACC,  # j     0x00276b30
    0x00000000,  # nop
    0x03E00008,  # jr    $ra
    0x00000000,  # nop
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


def is_arcade_mod(elf: bytearray) -> bool:
    cur = struct.unpack_from("<I", elf, vaddr_to_off(ARCADE_MOD_DETECT_VADDR))[0]
    if cur == ARCADE_MOD_PATCHED_WORD:
        return True
    if cur == ARCADE_MOD_ORIG_WORD:
        return False
    raise ValueError(f"Instrução inesperada em 0x{ARCADE_MOD_DETECT_VADDR:08x}: 0x{cur:08x}")


def patch_arcade_mod_base(elf: bytearray, revert: bool = False) -> None:
    """Aplica ou reverte o patch base do Arcade Mod em SLPS_254.48."""
    chunks = ARCADE_MOD_ORIG_CHUNKS if revert else ARCADE_MOD_BASE_CHUNKS
    for vaddr, data in chunks:
        off = vaddr_to_off(vaddr)
        elf[off : off + len(data)] = data
    if revert:
        cave_off = vaddr_to_off(MAGIC_PLUS_CAVE_VADDR)
        elf[cave_off : cave_off + len(MAGIC_PLUS_CAVE_ORIG)] = MAGIC_PLUS_CAVE_ORIG


def patch_magic_plus(elf: bytearray, revert: bool = False) -> None:
    off = vaddr_to_off(MAGIC_PLUS_HOOK_VADDR)
    cur = struct.unpack_from("<I", elf, off)[0]
    if cur not in (MAGIC_PLUS_HOOK_ORIG, MAGIC_PLUS_HOOK_NEW):
        raise ValueError(f"Hook inesperado em 0x{MAGIC_PLUS_HOOK_VADDR:08x}: 0x{cur:08x}")
    if revert:
        struct.pack_into("<I", elf, off, MAGIC_PLUS_HOOK_ORIG)
        return

    struct.pack_into("<I", elf, off, MAGIC_PLUS_HOOK_NEW)
    cave_off = vaddr_to_off(MAGIC_PLUS_CAVE_VADDR)
    for idx, insn in enumerate(MAGIC_PLUS_INSNS):
        struct.pack_into("<I", elf, cave_off + idx * 4, insn)


def patch_blink_press_start(elf: bytearray, revert: bool = False) -> None:
    if revert:
        for base in (0x00276BC8, 0x00276C1C):
            off = vaddr_to_off(base)
            for idx, insn in enumerate(BLINK_ORIG_1_2):
                struct.pack_into("<I", elf, off + idx * 4, insn)
        off3 = vaddr_to_off(0x00276CA0)
        for idx, insn in enumerate(BLINK_ORIG_3):
            struct.pack_into("<I", elf, off3 + idx * 4, insn)
        return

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


def patch_edit_play_3v3(elf: bytearray, revert: bool = False) -> None:
    mode_off = vaddr_to_off(0x004B6604)
    cur_mode = struct.unpack_from("<H", elf, mode_off)[0]
    if cur_mode not in (0x0004, 0x0005, 0x0001):
        raise ValueError(f"Valor inesperado em table[2] (0x004b6604): 0x{cur_mode:04x}")
    struct.pack_into("<H", elf, mode_off, 0x0004 if revert else 0x0001)

    for vaddr, valid_vals, new_val in EDIT_PLAY_PATCHES_U32:
        off = vaddr_to_off(vaddr)
        cur = struct.unpack_from("<I", elf, off)[0]
        if cur not in valid_vals:
            raise ValueError(f"Instrução inesperada em 0x{vaddr:08x}: 0x{cur:08x}")
        struct.pack_into("<I", elf, off, valid_vals[0] if revert else new_val)


def patch_boot_logos(elf: bytearray, restore: bool) -> None:
    for vaddr, orig_val, skip_val in ARCADE_LOGO_PATCHES:
        off = vaddr_to_off(vaddr)
        cur = struct.unpack_from("<I", elf, off)[0]
        if cur not in (orig_val, skip_val):
            raise ValueError(f"Instrução inesperada de logo em 0x{vaddr:08x}: 0x{cur:08x}")
        struct.pack_into("<I", elf, off, orig_val if restore else skip_val)


def patch_boot_intro(elf: bytearray, restore: bool) -> None:
    vaddr, orig_val, skip_val = ARCADE_INTRO_PATCH
    off = vaddr_to_off(vaddr)
    cur = struct.unpack_from("<I", elf, off)[0]
    if cur not in (orig_val, skip_val):
        raise ValueError(f"Instrução inesperada de intro em 0x{vaddr:08x}: 0x{cur:08x}")
    struct.pack_into("<I", elf, off, orig_val if restore else skip_val)


def patch_clean_intro(elf: bytearray, clean: bool) -> None:
    """Alterna o vídeo de abertura entre MOVIE.AFS (com PRESS START) e OPENING.AFS (limpo),
    permitindo pular para a tela título ao inserir ficha (SELECT) ou apertar START."""
    vaddr, movie_val, opening_val = CLEAN_INTRO_PATCH
    off = vaddr_to_off(vaddr)
    cur = struct.unpack_from("<I", elf, off)[0]
    if cur not in (movie_val, opening_val):
        raise ValueError(f"Instrução inesperada em 0x{vaddr:08x}: 0x{cur:08x}")
    struct.pack_into("<I", elf, off, opening_val if clean else movie_val)

    for pvaddr, orig_val, coin_val in INTRO_COIN_SKIP_PATCHES:
        poff = vaddr_to_off(pvaddr)
        pcur = struct.unpack_from("<I", elf, poff)[0]
        if pcur not in (orig_val, coin_val):
            raise ValueError(f"Instrução inesperada em 0x{pvaddr:08x}: 0x{pcur:08x}")
        struct.pack_into("<I", elf, poff, coin_val if clean else orig_val)


def patch_boot_flash_fix(elf: bytearray) -> None:
    """Impede que 0x00276b30 desenhe SK_PV.DAT / HUD antes de 0x002767ec rodar."""
    cave_off = vaddr_to_off(BOOT_FLASH_FIX_CAVE_VADDR)
    for idx, insn in enumerate(BOOT_FLASH_FIX_INSNS):
        struct.pack_into("<I", elf, cave_off + idx * 4, insn)
    struct.pack_into("<I", elf, vaddr_to_off(0x002767F8), (0x02 << 26) | (0x003F1650 >> 2))
    struct.pack_into("<I", elf, vaddr_to_off(0x002C318C), (0x03 << 26) | (0x003F1664 >> 2))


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


def _encode_ts(prefix_nibble: int, ts_90k: int) -> bytes:
    """Codifica timestamp PTS/DTS de 33 bits no formato MPEG-1 (5 bytes)."""
    ts = ts_90k & 0x1FFFFFFFF
    b0 = (prefix_nibble << 4) | (((ts >> 30) & 0x07) << 1) | 1
    b1 = (ts >> 22) & 0xFF
    b2 = (((ts >> 15) & 0x7F) << 1) | 1
    b3 = (ts >> 7) & 0xFF
    b4 = ((ts & 0x7F) << 1) | 1
    return bytes((b0, b1, b2, b3, b4))


def _pack_sector(scr_90k: int, payload: bytes, mux_rate: int = 0x6BE9) -> bytes:
    """Empacota um setor ISO (2048 bytes) MPEG-1 System Stream."""
    scr = scr_90k & 0x1FFFFFFFF
    s0 = 0x20 | (((scr >> 30) & 0x07) << 1) | 1
    s1 = (scr >> 22) & 0xFF
    s2 = (((scr >> 15) & 0x7F) << 1) | 1
    s3 = (scr >> 7) & 0xFF
    s4 = ((scr & 0x7F) << 1) | 1
    mr = struct.pack(">I", 0x800000 | mux_rate)[1:]  # 3 bytes: 1 + 22-bit rate + 1
    pack_hdr = b"\x00\x00\x01\xba" + bytes((s0, s1, s2, s3, s4)) + mr
    body = pack_hdr + payload
    if len(body) > SECTOR_SIZE:
        raise ValueError(f"Setor MPEG-PS excedeu {SECTOR_SIZE} bytes: {len(body)}")
    rem = SECTOR_SIZE - len(body)
    if rem >= 6:
        body += b"\x00\x00\x01\xbe" + struct.pack(">H", rem - 6) + b"\xff" * (rem - 6)
    elif rem > 0:
        body += b"\x00" * rem
    return body


def _build_sofdec_header_sectors(mux_rate: int = 0x6BE9) -> list[bytes]:
    """Gera os 4 setores iniciais do cabeçalho CRI Sofdec (.sfd)."""
    mr = struct.pack(">I", 0x800000 | mux_rate)[1:]
    sys_audio = b"\x00\x00\x01\xbb\x00\x09" + mr + b"\x06\x20\xff\xc0\xc0\x04"
    sys_video = b"\x00\x00\x01\xbb\x00\x09" + mr + b"\x02\x21\xff\xe0\xe0\x2e"

    sofdec_meta = (
        b"\x00" * 14
        + b"SofdecStream            "
        + b"\x02\x19\x00\x00\x00\x00\x00\x00"
        + b"CUSTOM  .sfd200410221554"
        + b"\x00" * 8
        + b"Sofdec CRAFT/GUI Ver.1.71"
        + b"\x00" * 7
    )
    pes_meta = b"\x00\x00\x01\xbf" + struct.pack(">H", 2030) + sofdec_meta.ljust(2030, b"\x00")

    critags = (
        b"CRITAGS\x000000230\x00SFVFTRS\x000000210\x00SFV\x00    200\x00"
        b"    SFV:TOP\x0030\x00     000:00:00:00\x000V029970\x005714\x00"
        b"     IPB\x00234\x000\x00  1 "
    )
    pes_tags = b"\x00\x00\x01\xbf" + struct.pack(">H", len(critags)) + critags
    if len(pes_tags) < 2036:
        pes_tags = pes_tags.ljust(2036, b"\x00")

    return [
        _pack_sector(0, sys_audio, mux_rate),
        _pack_sector(537, sys_video, mux_rate),
        _pack_sector(1071, pes_meta, mux_rate),
        _pack_sector(1605, pes_tags, mux_rate),
    ]


def build_sofdec_sfd(video_path: Path, target_size: int) -> bytes:
    """Converte qualquer vídeo via ffmpeg para CRI Sofdec (.sfd) no tamanho exato da ISO."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg não encontrado no PATH; instale o ffmpeg para converter vídeos.")

    # Estima duração para calcular bitrate que caiba em target_size
    duration = 60.0
    if shutil.which("ffprobe") is not None:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
            ],
            capture_output=True, text=True,
        )
        try:
            val = float(probe.stdout.strip())
            if val > 0:
                duration = val
        except ValueError:
            pass

    audio_bps = 432000  # adpcm_adx 48kHz stereo
    usable_bytes = int(target_size * 0.92)  # margem para headers MPEG-PS
    max_video_bps = int((usable_bytes * 8) / duration) - audio_bps
    video_bps = max(500_000, min(4_200_000, max_video_bps))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        m2v_path = tmp / "video.m2v"
        adx_path = tmp / "audio.adx"

        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
            "-vf", "scale=640:448:force_original_aspect_ratio=decrease,pad=640:448:(ow-iw)/2:(oh-ih)/2,setsar=14/15",
            "-r", "30000/1001", "-c:v", "mpeg2video",
            "-b:v", str(video_bps), "-maxrate", "5000000", "-bufsize", "1572864",
            "-pix_fmt", "yuv420p", "-an", "-f", "mpeg2video", str(m2v_path),
            "-vn", "-ar", "48000", "-ac", "2", "-c:a", "adpcm_adx", "-f", "adx", str(adx_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Falha ao converter vídeo com ffmpeg:\n{res.stderr}")

        m2v = m2v_path.read_bytes()
        adx = adx_path.read_bytes()

    # Encontra offsets de cada frame de vídeo (00 00 01 00) para atribuir PTS
    pic_offsets: list[int] = []
    pos = 0
    while True:
        idx = m2v.find(b"\x00\x00\x01\x00", pos)
        if idx == -1:
            break
        pic_offsets.append(idx)
        pos = idx + 4

    sectors = _build_sofdec_header_sectors()
    v_off = 0
    a_off = 0
    v_pic_idx = 0
    v_first_in_frame = True
    scr = 2139

    while v_off < len(m2v) or a_off < len(adx):
        v_pts = int(v_pic_idx * 90000 * 1001 / 30000)
        # ADX: header 44 bytes (ou similar), 36 bytes por 32 amostras (stereo) a 48kHz -> 54000 bytes/s
        a_pts = int((max(0, a_off - 44) / 54000.0) * 90000)

        send_audio = a_off < len(adx) and (v_off >= len(m2v) or a_pts <= v_pts)
        if send_audio:
            pes_hdr = b"\x40\x04" + _encode_ts(0x2, a_pts)
            max_pay = 2036 - 6 - len(pes_hdr)
            chunk = adx[a_off : a_off + max_pay]
            a_off += len(chunk)
            pes = b"\x00\x00\x01\xc0" + struct.pack(">H", len(pes_hdr) + len(chunk)) + pes_hdr + chunk
        else:
            if v_first_in_frame:
                pes_hdr = b"\x60\x2e" + _encode_ts(0x2, v_pts)
                v_first_in_frame = False
            else:
                pes_hdr = b"\x0f"
            max_pay = 2036 - 6 - len(pes_hdr)
            chunk = m2v[v_off : v_off + max_pay]
            next_v_off = v_off + len(chunk)
            while v_pic_idx + 1 < len(pic_offsets) and next_v_off >= pic_offsets[v_pic_idx + 1]:
                v_pic_idx += 1
                v_first_in_frame = True
            v_off = next_v_off
            pes = b"\x00\x00\x01\xe0" + struct.pack(">H", len(pes_hdr) + len(chunk)) + pes_hdr + chunk

        sectors.append(_pack_sector(scr, pes))
        scr += 534

    sectors.append(_pack_sector(scr, b"\x00\x00\x01\xb9"))
    raw = b"".join(sectors)
    if len(raw) > target_size:
        raise ValueError(
            f"Vídeo convertido ({len(raw)} bytes) excede o espaço máximo na ISO ({target_size} bytes). "
            "Use um vídeo mais curto."
        )
    return raw.ljust(target_size, b"\x00")


def parse_args() -> argparse.Namespace:
    default_title = Path(__file__).resolve().parent / "assets" / "logo3.png"
    parser = argparse.ArgumentParser(
        prog="patch_magic_plus.py",
        description=(
            "Aplica (ou reverte) Arcade Mod, Magic Plus, correção Edit Play 3v3, PRESS START piscando, "
            "som de ficha, tela título customizada, controle de logos/intro e substituição do vídeo de abertura "
            "em uma ISO de KOF '94 Re-Bout (PS2) — original (Special Genteiban) ou Arcade Mod."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemplos:\n"
            "  python3 patch_magic_plus.py -rom \"KOF94_Special_Genteiban.iso\" -video \"intro.mp4\" -skip-logos -o \"kof94.iso\"\n"
            "  python3 patch_magic_plus.py -rom \"kof94.iso\" -in-place -restore-logos -restore-intro\n"
            "  python3 patch_magic_plus.py -rom \"KOF94_ArcadeMod.iso\" -title \"minha_logo.png\""
        ),
    )
    parser.add_argument("-rom", "--rom", required=True, type=Path, help="Caminho da ISO base (Original ou Arcade Mod).")
    parser.add_argument(
        "-title", "--title", type=Path, default=default_title,
        help=f"Caminho da imagem para a tela título (opcional, padrão: {default_title.name}).",
    )
    parser.add_argument(
        "-video", "--video", type=Path, default=None,
        help="Caminho de um vídeo (MP4/MKV/AVI/etc.) para substituir o vídeo de introdução (requer ffmpeg).",
    )
    parser.add_argument(
        "-video-target", "--video-target", choices=("movie", "opening", "both"), default="movie",
        help="Qual arquivo de vídeo substituir na ISO quando -video é usado (padrão: movie = ADX/MOVIE.AFS).",
    )
    parser.add_argument(
        "-o", "-output", "--output", dest="output", type=Path, default=None,
        help="Caminho da ISO de saída (padrão: '<nome_da_rom> - Magic Plus.iso').",
    )
    parser.add_argument("-in-place", "--in-place", action="store_true", help="Modifica a ISO informada em -rom diretamente.")

    # Flags para pular aplicação
    parser.add_argument("-no-arcade", "--no-arcade", action="store_true", help="Não aplica o patch base do Arcade Mod em ROM original.")
    parser.add_argument("-no-magic", "--no-magic", action="store_true", help="Não aplica o patch Magic Plus (especial infinito).")
    parser.add_argument("-no-edit-fix", "--no-edit-fix", action="store_true", help="Não aplica a correção do modo Edit Play 3v3.")
    parser.add_argument("-no-blink", "--no-blink", action="store_true", help="Não faz o PRESS START piscar.")
    parser.add_argument("-no-sound", "--no-sound", action="store_true", help="Não altera o som de inserir ficha (mantém 0xa).")
    parser.add_argument("-no-title", "--no-title", action="store_true", help="Não altera a imagem da tela título (DATA/SK_PV.DAT).")

    # Flags para desfazer/restaurar modificações existentes
    parser.add_argument("-revert-arcade", "--revert-arcade", action="store_true", help="Remove o Arcade Mod (restaura SLPS_254.48 original).")
    parser.add_argument("-revert-magic", "--revert-magic", action="store_true", help="Desfaz o patch Magic Plus (restaura 0x0c0db1ec).")
    parser.add_argument("-revert-edit-fix", "--revert-edit-fix", action="store_true", help="Desfaz a correção do modo Edit Play 3v3.")
    parser.add_argument("-revert-blink", "--revert-blink", action="store_true", help="Desfaz o piscar do PRESS START (restaura Arcade Mod).")
    parser.add_argument("-revert-sound", "--revert-sound", action="store_true", help="Restaura o som original de ficha (0xa).")
    parser.add_argument("-restore-logos", "--restore-logos", action="store_true", help="Restaura as logos iniciais removidas pelo Arcade Mod.")
    parser.add_argument("-restore-intro", "--restore-intro", action="store_true", help="Restaura a reprodução do vídeo de introdução (remove auto-skip).")
    parser.add_argument("-skip-logos", "--skip-logos", action="store_true", help="Remove/pula as logos iniciais (comportamento Arcade Mod).")
    parser.add_argument("-skip-intro", "--skip-intro", action="store_true", help="Pula automaticamente o vídeo de introdução (comportamento Arcade Mod).")
    parser.add_argument("-clean-intro", "--clean-intro", action="store_true", help="Usa ADX/OPENING.AFS no boot (vídeo limpo, sem PRESS START BUTTON).")
    parser.add_argument("-revert-clean-intro", "--revert-clean-intro", action="store_true", help="Volta o vídeo de boot para ADX/MOVIE.AFS (com PRESS START BUTTON).")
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

    if args.video is not None and not args.video.is_file():
        print(f"Erro: vídeo não encontrado: {args.video}", file=sys.stderr)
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

    video_writes: list[tuple[str, int, bytes]] = []
    if args.video is not None:
        targets = ["MOVIE.AFS", "OPENING.AFS"] if args.video_target == "both" else [f"{args.video_target.upper()}.AFS"]
        for name in targets:
            v_off, v_size = find_iso_file(target_iso, ["ADX", name])
            print(f"Convertendo vídeo '{args.video}' para ADX/{name} ({v_size} bytes)...")
            sfd_bytes = build_sofdec_sfd(args.video, v_size)
            video_writes.append((name, v_off, sfd_bytes))
            print(f"[OK] Vídeo convertido para ADX/{name} em 0x{v_off:x}.")

    with target_iso.open("rb") as f:
        f.seek(slps_off)
        elf = bytearray(f.read(slps_size))

    if elf[:4] != b"\x7fELF":
        print("Erro: SLPS_254.48 inválido na ISO.", file=sys.stderr)
        return 1

    remove_arcade = args.no_arcade or args.revert_arcade
    if is_arcade_mod(elf):
        if remove_arcade:
            patch_edit_play_3v3(elf, revert=True)
            patch_arcade_mod_base(elf, revert=True)
            print("[OK] Arcade Mod removido (SLPS_254.48 restaurado para o original).")
    else:
        if remove_arcade:
            print("[INFO] ROM original detectada (-no-arcade ativo: mantendo sem Arcade Mod).")
        else:
            patch_arcade_mod_base(elf)
            print("[OK] ROM original detectada: patch base Arcade Mod aplicado.")

    if not remove_arcade:
        patch_boot_flash_fix(elf)
        print("[OK] Correção de piscada da tela título no boot aplicada.")

        if args.revert_edit_fix:
            patch_edit_play_3v3(elf, revert=True)
            print("[OK] Correção Edit Play 3v3 revertida.")
        elif not args.no_edit_fix:
            patch_edit_play_3v3(elf)
            print("[OK] Correção Edit Play 3v3 aplicada.")

        if args.revert_magic:
            patch_magic_plus(elf, revert=True)
            print("[OK] Magic Plus revertido.")
        elif not args.no_magic:
            patch_magic_plus(elf)
            print("[OK] Magic Plus (especial sempre cheio) aplicado.")

        if args.revert_blink:
            patch_blink_press_start(elf, revert=True)
            print("[OK] PRESS START piscando revertido.")
        elif not args.no_blink:
            patch_blink_press_start(elf)
            print("[OK] PRESS START piscando aplicado.")

        if args.revert_sound:
            sfx_vaddr = patch_coin_sfx(elf, 0x000A)
            print(f"[OK] Som de ficha restaurado para 0xa em 0x{sfx_vaddr:08x}.")
        elif not args.no_sound:
            sfx_vaddr = patch_coin_sfx(elf, 0x121)
            print(f"[OK] Som de ficha alterado para 0x121 em 0x{sfx_vaddr:08x}.")

    if args.restore_logos:
        patch_boot_logos(elf, restore=True)
        print("[OK] Logos iniciais restauradas.")
    elif args.skip_logos:
        patch_boot_logos(elf, restore=False)
        print("[OK] Logos iniciais removidas (skip).")

    if args.restore_intro:
        patch_boot_intro(elf, restore=True)
        print("[OK] Vídeo de introdução restaurado (auto-skip removido).")
    elif args.skip_intro:
        patch_boot_intro(elf, restore=False)
        print("[OK] Vídeo de introdução configurado para pular automaticamente.")

    if args.clean_intro:
        patch_clean_intro(elf, clean=True)
        print("[OK] Vídeo de abertura alterado para ADX/OPENING.AFS (sem PRESS START BUTTON; SELECT/START vai para a tela título).")
    elif args.revert_clean_intro:
        patch_clean_intro(elf, clean=False)
        print("[OK] Vídeo de abertura restaurado para ADX/MOVIE.AFS (com PRESS START BUTTON).")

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
        for _, v_off, sfd_bytes in video_writes:
            f.seek(v_off)
            f.write(sfd_bytes)

    with target_iso.open("rb") as f:
        f.seek(slps_off)
        assert f.read(slps_size) == bytes(elf), "Falha na verificação de SLPS_254.48"
        if sk_pv_bytes is not None:
            f.seek(skpv_off)
            assert f.read(skpv_size) == sk_pv_bytes, "Falha na verificação de DATA/SK_PV.DAT"
        for name, v_off, sfd_bytes in video_writes:
            f.seek(v_off)
            assert f.read(len(sfd_bytes)) == sfd_bytes, f"Falha na verificação de ADX/{name}"

    print(f"Concluído e verificado com sucesso: {target_iso}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
