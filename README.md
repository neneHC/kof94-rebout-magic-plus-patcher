# KOF '94 Re-Bout (PS2) — Magic Plus & Edit Play 3v3 Patcher

Script Python para aplicar patches *in-place* em ISOs de **The King of Fighters '94 Re-Bout (PS2)** (baseadas no Arcade Mod / Edit Play), automatizando todas as modificações da versão **Magic Plus**:

- **Magic Plus (Especial Sempre Cheio):** mantém barra de Power (`0x7f`), timer MAX (`0x258`) e flag MAX ativo para P1 e P2 durante toda a partida.
- **Correção Edit Play 3v3:** corrige o bug que entrava em Single Play ou time fechado, liberando seleção livre de trio de times diferentes + **Rugal** e **Saisyu**.
- **PRESS START Piscando:** aplica o efeito de piscar no `"PRESS START"` da HUD (tela título, luta e continue).
- **Som de Ficha:** altera o efeito sonoro ao inserir crédito (`SELECT`) para `0x121` (confirmação de personagem).
- **Tela Título Customizada:** converte qualquer imagem PNG/JPG para o formato PS2 de `DATA/SK_PV.DAT` (`512x256` em 256 cores com paleta RGBA32 e swizzle **CSM1**), usando `assets/logo3.png` como padrão.
- **Restauração e Reversão:** permite restaurar as logos iniciais (`--restore-logos`), restaurar o vídeo de introdução (`--restore-intro`) e reverter patches individuais (`--revert-magic`, `--revert-edit-fix`, `--revert-blink`, `--revert-sound`).
- **Vídeo de Introdução Customizado (`-video`):** converte qualquer vídeo (MP4/MKV/AVI/etc.) via `ffmpeg` para CRI Sofdec (`mpeg2video` `640x448` + `adpcm_adx` 48 kHz) e substitui `ADX/MOVIE.AFS` / `ADX/OPENING.AFS` *in-place*.

---

## Requisitos

- Python 3.9+
- `ffmpeg` e `ffprobe` no `PATH` (opcional, necessário apenas ao usar `-video`)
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

Gerar uma nova ISO Magic Plus a partir da ROM original (`Special Genteiban.iso`) ou da `Arcade Mod.iso`:

```bash
python3 patch_magic_plus.py -rom "King of Fighters '94, The - Re-Bout (Japan) (Special Genteiban).iso" -o "kof94.iso"
```

Usar uma imagem customizada como tela título, trocar o vídeo de introdução e pular as logos iniciais:

```bash
python3 patch_magic_plus.py \
  -rom "King of Fighters '94, The - Re-Bout (Japan) (Special Genteiban).iso" \
  -title "minha_tela_titulo.png" \
  -video "minha_intro.mp4" \
  -skip-logos \
  -o "KOF94_Magic_Plus.iso"
```

Aplicar diretamente na ISO existente (sem criar cópia):

```bash
python3 patch_magic_plus.py -rom "kof94.iso" -in-place -restore-logos -restore-intro
```

### Parâmetros

*(Todas as flags aceitam um hífen `-` ou dois `--`.)*

| Parâmetro | Obrigatório | Descrição |
| :--- | :--- | :--- |
| `-rom` | Sim | Caminho da ISO base do jogo (PS2 — Original `Special Genteiban` ou `Arcade Mod`). |
| `-title` | Não | Caminho da imagem (PNG/JPG) para a tela título (`assets/logo3.png` por padrão). |
| `-video` | Não | Caminho de um vídeo (MP4/MKV/AVI/etc.) para substituir o vídeo de introdução (requer `ffmpeg`). |
| `-video-target` | Não | Alvo na ISO para `-video`: `movie` (`ADX/MOVIE.AFS`, padrão), `opening` (`ADX/OPENING.AFS`) ou `both`. |
| `-o`, `-output` | Não | Caminho da ISO de saída (padrão: `<nome_da_rom> - Magic Plus.iso`). |
| `-in-place` | Não | Modifica a ISO informada em `-rom` diretamente. |
| `-no-arcade` | Não | Não aplica o patch base do Arcade Mod (ou remove o Arcade Mod se já estiver aplicado). |
| `-revert-arcade` | Não | Remove o Arcade Mod de uma ISO já modificada (restaura `SLPS_254.48` original). |
| `-no-magic` | Não | Desativa a aplicação do patch de especial sempre cheio. |
| `-no-edit-fix` | Não | Desativa a aplicação da correção do modo Edit Play 3v3. |
| `-no-blink` | Não | Desativa a aplicação do piscar do `PRESS START`. |
| `-no-sound` | Não | Mantém o som original de ficha (`0xa`). |
| `-no-title` | Não | Não altera a imagem da tela título (`DATA/SK_PV.DAT`). |
| `-revert-magic` | Não | Desfaz o patch Magic Plus em uma ISO já modificada. |
| `-revert-edit-fix` | Não | Desfaz a correção Edit Play 3v3 em uma ISO já modificada. |
| `-revert-blink` | Não | Desfaz o piscar do `PRESS START` (restaura comportamento Arcade Mod). |
| `-revert-sound` | Não | Restaura o som original de ficha (`0xa`) em uma ISO já modificada. |
| `-restore-logos` | Não | Restaura as logos iniciais removidas pelo Arcade Mod (`0x003f5a88` e `0x003f5ab8`). |
| `-restore-intro` | Não | Restaura a reprodução do vídeo de introdução (`0x0036ba88`, remove auto-skip). |
| `-skip-logos` | Não | Remove/pula as logos iniciais (comportamento Arcade Mod). |
| `-skip-intro` | Não | Pula automaticamente o vídeo de introdução (comportamento Arcade Mod). |
| `-clean-intro` | Não | Usa `ADX/OPENING.AFS` no boot (vídeo limpo, sem `PRESS START BUTTON`) e vai para a tela título ao inserir ficha (`SELECT`) ou `START`. |
| `-revert-clean-intro` | Não | Restaura `ADX/MOVIE.AFS` no boot (com `PRESS START BUTTON`). |
| `-h`, `-help` | Não | Exibe a ajuda e o modo de uso. |

---

## Estrutura do Repositório

- `patch_magic_plus.py` — Script principal de patch ISO9660 / ELF MIPS R5900 / `DATA/SK_PV.DAT`.
- `assets/logo3.png` — Imagem padrão usada como tela título.
- `docs/TECHNICAL_NOTES.md` — Mapa de memória, offsets da ISO, endereços virtuais e detalhes em assembly MIPS.
- `requirements.txt` — Dependências Python (`Pillow`, `numpy`).

---

## Aviso

Este repositório contém apenas o código do patcher, documentação e arte customizada. Nenhuma ROM/ISO comercial é distribuída aqui.
