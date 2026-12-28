# KOF '94 Re-Bout (PS2) — Magic Plus & Edit Play 3v3 Patcher

Script Python para aplicar patches *in-place* em ISOs de **The King of Fighters '94 Re-Bout (PS2)** (baseadas no Arcade Mod / Edit Play), automatizando todas as modificações da versão **Magic Plus**:

- **Magic Plus (Especial Sempre Cheio):** mantém barra de Power (`0x7f`), timer MAX (`0x258`) e flag MAX ativo para P1 e P2 durante toda a partida.
- **Correção Edit Play 3v3:** corrige o bug que entrava em Single Play ou time fechado, liberando seleção livre de trio de times diferentes + **Rugal** e **Saisyu**.
- **PRESS START Piscando:** aplica o efeito de piscar no `"PRESS START"` da HUD (tela título, luta e continue).
- **Som de Ficha:** altera o efeito sonoro ao inserir crédito (`SELECT`) para `0x121` (confirmação de personagem).
- **Tela Título Customizada:** converte qualquer imagem PNG/JPG para o formato PS2 de `DATA/SK_PV.DAT` (`512x256` em 256 cores com paleta RGBA32 e swizzle **CSM1**), usando `assets/logo3.png` como padrão.

---

## Requisitos

- Python 3.9+
- Dependências em `requirements.txt`:

```bash
pip install -r requirements.txt
```

---

## Uso

Veja todas as opções com `-h` ou `--help`:

```bash
python3 patch_magic_plus.py --help
```

### Exemplos

Gerar uma nova ISO Magic Plus usando a tela título padrão (`assets/logo3.png`):

```bash
python3 patch_magic_plus.py -rom "King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod - Edit Play).iso"
```

Usar uma imagem customizada como tela título e definir o nome da ISO de saída:

```bash
python3 patch_magic_plus.py \
  -rom "King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod - Edit Play).iso" \
  -title "minha_tela_titulo.png" \
  -o "KOF94_Magic_Plus.iso"
```

Aplicar diretamente na ISO existente (sem criar cópia):

```bash
python3 patch_magic_plus.py -rom "KOF94_EditPlay.iso" --in-place
```

### Parâmetros

| Parâmetro | Obrigatório | Descrição |
| :--- | :--- | :--- |
| `-rom`, `--rom` | Sim | Caminho da ISO base do jogo (PS2). |
| `-title`, `--title` | Não | Caminho da imagem (PNG/JPG) para a tela título (`assets/logo3.png` por padrão). |
| `-o`, `--output` | Não | Caminho da ISO de saída (padrão: `<nome_da_rom> - Magic Plus.iso`). |
| `--in-place` | Não | Modifica a ISO informada em `-rom` diretamente. |
| `--no-magic` | Não | Desativa o patch de especial sempre cheio. |
| `--no-edit-fix` | Não | Desativa a correção do modo Edit Play 3v3. |
| `--no-blink` | Não | Desativa o piscar do `PRESS START`. |
| `--no-sound` | Não | Mantém o som original de ficha (`0xa`). |
| `--no-title` | Não | Não altera a imagem da tela título (`DATA/SK_PV.DAT`). |
| `-h`, `--help` | Não | Exibe a ajuda e o modo de uso. |

---

## Estrutura do Repositório

- `patch_magic_plus.py` — Script principal de patch ISO9660 / ELF MIPS R5900 / `DATA/SK_PV.DAT`.
- `assets/logo3.png` — Imagem padrão usada como tela título.
- `docs/TECHNICAL_NOTES.md` — Mapa de memória, offsets da ISO, endereços virtuais e detalhes em assembly MIPS.
- `requirements.txt` — Dependências Python (`Pillow`, `numpy`).

---

## Aviso

Este repositório contém apenas o código do patcher, documentação e arte customizada. Nenhuma ROM/ISO comercial é distribuída aqui.
