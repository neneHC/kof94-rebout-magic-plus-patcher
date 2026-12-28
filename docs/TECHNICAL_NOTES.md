# Documentação Técnica — KOF '94 Re-Bout (PS2) Arcade Mod / Edit Play / Magic Plus

Este documento resume todas as descobertas, endereços de memória, offsets na ISO e patches aplicados até o momento para que outro agente de IA ou desenvolvedor possa continuar o projeto sem retrabalho.

---

## 1. Arquivos no Diretório de Trabalho

### ISOs Principais (todas com `2.719.744.000` bytes — patch in-place)
- `King of Fighters '94, The - Re-Bout (Japan) (Special Genteiban).iso` — ISO original japonesa (não modificada).
- `King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod).iso` — Versão Arcade (Team Play 3v3 com times nacionais fixos).
- `King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod - Edit Play).iso` — Versão Arcade com seleção livre de trio (Edit Play 3v3 + Rugal/Saisyu).
- `King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod - Edit Play - Magic Plus).iso` — Versão Edit Play 3v3 com **barra de especial sempre cheia (MAX)**, tela título customizada (`logo3.png`), **PRESS START piscando** e som de ficha alterado.
- `King of Fighters '94, The - Re-Bout (Japan) (Arcade Mod - Edit Play - Magic Plus).iso.bak` — Backup da ISO Magic Plus antes da alteração do som de ficha.
- `kof94-arcade-v19.iso`, `kof94-arcade-v20.iso`, `kof94-arcade-v21.iso` — Revisões anteriores (não modificadas nesta sessão).

### Mídias e Guias
- `title.jpg` — JPEG `640x480` usado originalmente como base da tela título do Arcade Mod.
- `logo2.jpg` — JPEG `1448x1086` (usado anteriormente na Magic Plus).
- `logo3.png` — PNG `1155x995 RGBA` (tela título atual da Magic Plus).
- `neo-geo-coin-variant.mp3` — MP3 `48000 Hz stereo` (`20 KB`) enviado pelo usuário (não injetado; ver Seção 6).
- `kof94_rebout_arcade_mod_info.jpg`, `kof94_rebout_arcade_mod_guia.jpg`, `kof94_rebout_magic_plus_info.jpg` — Infográficos explicativos.

---

## 2. Estrutura da ISO e Endereçamento do ELF

Todas as ISOs mantêm o mesmo layout ISO9660, permitindo patch **in-place** sem reconstruir a ISO:

| Arquivo na ISO | LBA | Offset na ISO | Tamanho (bytes) | Descrição |
| :--- | :--- | :--- | :--- | :--- |
| `SLPS_254.48` | `627678` | `0x4c9ef000` | `4.052.056` | Executável principal PS2 (ELF32 MIPS R5900 little-endian) |
| `DATA/SK_PV.DAT` | — | `0x5812f800` | `229.376` | Imagem da tela título do Arcade Mod |

### Mapeamento Virtual ↔ Arquivo no `SLPS_254.48`
- Seção `PROGBITS` principal: `VirtAddr = 0x00100000`, `FileOffset = 0x000100`, `FileSiz = 0x3dd180`, `MemSiz = 0x1cea800` (RWE).
- Fórmula de conversão:
  - `file_offset = vaddr - 0xfff00`
  - `vaddr = file_offset + 0xfff00`

---

## 3. Mapa de Variáveis e Funções Descobertas (`SLPS_254.48`)

### Estado do Jogo e Arcade Mod
- `0x00537000` (`u8`): Contador de fichas (`CREDIT`).
- `0x00537010` (`u32`): Contador de frames do Arcade Mod (bit `0x20` alterna a cada 32 frames para piscar HUD).
- `0x0053cd78` (`u8`): Estado da tela (`2` = dentro da luta/partida; diferente de `2` = título/menus).
- `0x0053c480` (`u16`): Bitmask do modo de jogo atual (carregado da tabela `0x004b6600[0x01523400]`):
  - `0x0001`: Team Play (3v3).
  - `0x0002`: Single Play (1v1, 2 rounds).
  - `0x0004`: Edit / Single-char / desbloqueia Rugal & Saisyu em `0x00387e78`.
  - `0x0008`: Practice Mode.
  - `0x0040`: Versus.
  - `0x0100` / `0x0400`: Flags internos/Practice/Netplay.
- `0x01521fe2` (`u16`): Botões P1 (`0x0001` = Select, `0x2000` = Círculo).
- `0x01521fee` (`u16`): Botões P2.
- `0x01523400` (`u8`): Índice do modo selecionado (`0` = Team Play, `2` = Edit Play).
- `0x015233c8` (`u8`): Lado 1P/2P (`0` = P1, `1` = P2).

### Estruturas de Lutadores e Barra de Especial
- `0x00557a30`: Estrutura do **P1**.
- `0x00557c50`: Estrutura do **P2**.
- Offsets relevantes dentro da estrutura do lutador:
  - `+0x118` (`u16`): Barra de especial (Power Gauge, máximo = `0x007f` / `127`).
  - `+0x150` (`u16`): Timer do modo MAX (ex.: `0x0258` = 600 frames).
  - `+0x0e4` (`u16`): Flags de estado (bit `0x1` = modo MAX ativo).
  - `+0x131` (`u8`): ID do time (`0..7` = times fixos; `>= 8` = time customizado Edit).
  - `+0x135`, `+0x136`, `+0x137` (`u8`): IDs dos 3 lutadores escolhidos no time.

### Áudio
- `0x0026e370`: Função `PlaySound(u16 sound_id)` que lê a tabela `0x0044fca0` e envia via RPC IOP (`0x003f0a98`).
  - `0x000a` → `0x007f`: Som original de ficha (`COIN`).
  - `0x0120` → `0x0060`: Som de mover cursor na seleção de personagem.
  - `0x0121` → `0x0061`: Som de confirmação na seleção de personagem.
  - `0x0122` → `0x0063`: Som da tela de Continue.

---

## 4. Modificações Aplicadas por ISO

### A. Correção do Modo Edit Play 3v3
Aplicado em:
- `Arcade Mod - Edit Play.iso`
- `Arcade Mod - Edit Play - Magic Plus.iso`

A ISO base `Arcade Mod - Edit Play.iso` entrava em **Single Play (1 personagem em 2 rounds)** porque `table[2]` (`0x004b6604`) era `0x0004` (sem bit `0x0001` de 3v3), e as checagens de Team vs Edit estavam acopladas ao bit `0x0001` / `0x0004`.

Patches aplicados no `SLPS_254.48`:
1. **`0x00276e20`**: `0xa06433c8` → `0xa06033c8` (`sb $zero, 0x33c8($3)`) — garante entrada no lado 1P ao apertar Start.
2. **`0x004b6604` (`u16`)**: `0x0004` → `0x0001` — usa flags puros de **Team 3v3** (`0x0001`), evitando o bug do bit `0x0004` que marcava 1 personagem como derrotado no Order Select (`0x0021bd38`, `0x0021ca64`, `0x0021cc54`).
3. **`0x00218fe4`**: `0x30a50101` (`andi $5, $5, 0x101`) → `0x30a50100` (`andi $5, $5, 0x100`) — exibe grade de personagens individuais no Character Select.
4. **`0x0038932c`**: `0x30420001` → `0x30420000` (`andi $2, $2, 0x0`) — desvia para a seleção individual (`0x00387e20`).
5. **`0x003898c4`**: `0x30630001` → `0x30630000` (`andi $3, $3, 0x0`) — navegação livre do cursor na seleção individual.
6. **`0x00389cc8`**: `0x30630001` → `0x30630000` (`andi $3, $3, 0x0`) — navegação livre do cursor na seleção individual.
7. **`0x00387e7c`**: `0x104000c2` → `0x00000000` (`nop`) — libera **Rugal e Saisyu** mesmo sem o bit `0x0004`.
8. **`0x003880ac`**: `0x30630004` → `0x30630000` (`andi $3, $3, 0x0`) — desenha os 3 slots do trio na seleção.
9. **`0x003880c0`**: `0x30630004` → `0x30630000` (`andi $3, $3, 0x0`) — executa o loop completo de 3 personagens (`slti $1, $16, 0x2`).
10. **`0x0025a9d4`**: `0x10800036` → `0x00000000` (`nop`) — carrega na luta os 3 personagens escolhidos em `0x135..0x137` quando `0x131 >= 8` (time misto).

---

### B. Barra de Especial Sempre Cheia (Magic Plus)
Aplicado **apenas** em:
- `Arcade Mod - Edit Play - Magic Plus.iso`

1. **Hook em `0x00276c8c`**: `0x0c0db1ec` (`jal 0x36c7b0`) → `0x0c0fc57e` (`jal 0x3f15f8`).
2. **Rotina em `0x003f15f8..0x003f164c`** (área morta logo após `0x003f15f0: jr $ra; nop`):
   - Verifica se `*(u8*)0x0053cd78 == 2` (em partida).
   - Se sim, grava em **P1 (`0x00557a30`)** e **P2 (`0x00557c50`)**:
     - `+0x118 = 0x7f` (barra cheia)
     - `+0x150 = 0x258` (timer MAX)
     - `+0x0e4 |= 0x1` (flag MAX ativo)
   - Finaliza com `j 0x0036c7b0; nop`.

---

### C. "PRESS START" Piscando
Aplicado em **todas as três ISOs modificadas**:
- `Arcade Mod.iso`
- `Arcade Mod - Edit Play.iso`
- `Arcade Mod - Edit Play - Magic Plus.iso`

Substituídos os três blocos da HUD (`0x00276bc8` tela título, `0x00276c1c` durante a luta, `0x00276ca0` continue) para calcular `$9` (`0x80` ou `0x00` usando `0x00537010 & 0x20`) **antes** de verificar se `creditos != 0`, fazendo tanto `"INSERT COIN"` quanto `"PRESS START"` piscarem.

---

### D. Som ao Inserir Ficha (`SELECT`)
Aplicado em **todas as três ISOs modificadas**:
- Em `Arcade Mod.iso`: **`0x00276840`** alterado de `0x2404000a` (`0xa`) → `0x24040121` (`0x121`, som de confirmação de personagem).
- Em `Arcade Mod - Edit Play.iso` e `Magic Plus.iso`: **`0x00276844`** alterado de `0x2404000a` → `0x24040121` (`0x121`).
*(Observação: a diferença de 4 bytes entre `Arcade Mod.iso` e `Edit Play.iso` ocorre porque `0x002767f0` tem 1 instrução a menos na `Arcade Mod.iso`.)*

---

### E. Logos Iniciais e Vídeo de Introdução (Patches do Arcade Mod)
Comparação direta do `SLPS_254.48` entre `Special Genteiban.iso` e `Arcade Mod.iso`:
- **Logos iniciais (`0x003f5a88` e `0x003f5ab8`):**
  - `0x003f5a88`: `0x0c09a93c` (`jal 0x0026a4f0`) → `0x00000000` (`nop`) no Arcade Mod.
  - `0x003f5ab8`: `0x0c0dab44` (`jal 0x0036ad10`) → `0x00000000` (`nop`) no Arcade Mod.
- **Vídeo de introdução (`0x0036ba88` na função player `0x0036b690`):**
  - `0x0036ba88`: `0x3c020152` (`lui $v0, 0x152`, início da checagem do botão `START` para pular o vídeo) → `0x1000000b` (`b 0x0036bab8`) no Arcade Mod, simulando o aperto de `START` imediatamente para pular a abertura.
- **Arquivos de vídeo na ISO (`MPEG-PS` / CRI Sofdec `.sfd`, `640x448` `mpeg2video` 29.97 fps + `adpcm_adx` 48 kHz estéreo):**
  - `ADX/MOVIE.AFS` (`off=0x585d4000`, `118.364.160` bytes) — vídeo de abertura com `PRESS START BUTTON` (chamado em `0x0036be90` via `0x0036b690(3)`).
  - `ADX/OPENING.AFS` (`off=0x5f6b5800`, `116.205.568` bytes) — vídeo de abertura limpo (índice `2` na tabela `0x0044e360`).
  - Alterar **`0x0036be94`** de `0x24040003` (`addiu $a0, $zero, 3`) para `0x24040002` (`addiu $a0, $zero, 2`) faz o boot exibir `ADX/OPENING.AFS` (flag `-clean-intro`).
  - Junto com `-clean-intro`, `0x0036ba94..0x0036baac` é ajustado (`andi $v0, $v0, 0x9` + `bne/beq` contra `$zero`) para que inserir ficha (`SELECT`, bit `0x1`) ou apertar `START` (`0x8`) no P1/P2 saia da intro e vá para a tela título.

---

## 5. Tela Título Customizada (`DATA/SK_PV.DAT`)
Aplicado **apenas** em:
- `Arcade Mod - Edit Play - Magic Plus.iso`

- A imagem `logo3.png` (`1155x995 RGBA`) foi composta sobre fundo preto `(0,0,0)`, redimensionada para `512x256` e quantizada para 256 cores.
- Formato exato de `DATA/SK_PV.DAT` (`229.376` bytes, offset `0x5812f800`):
  - `0x00000..0x20000` (`131.072` bytes): pixels indexados 8-bit (`512x256`).
  - `0x20000..0x20400` (`1.024` bytes): paleta `256 x RGBA32` com alpha fixo em `0x80` e **swizzle PS2 GS CSM1**:
    `swizzled_idx = (i & 0xE7) | ((i & 0x08) << 1) | ((i & 0x10) >> 1)`
  - `0x20400..0x38000`: preenchido com zeros (`0x00`).

---

## 6. Pendências / Limitações Conhecidas
- **Áudio externo (`neo-geo-coin-variant.mp3`):** O jogo não reproduz MP3 nativamente; os efeitos sonoros são disparados por ID via RPC IOP (`0x003f0a98`) a partir do banco de áudio proprietário interno (provavelmente embutido em `KOF_0000.DAT` / driver IOP). Para usar um áudio externo real seria necessário engenharia reversa do formato do banco de SFX ou injeção de stream ADX/SPU2 sem conflitar com a música de fundo (`CRI_ADXI.IRX`).
- **Testes finais em emulador/PS2:** Os patches de `SLPS_254.48` e `DATA/SK_PV.DAT` foram verificados byte a byte nas ISOs após gravação; validar em hardware/emulador (PCSX2 / OPL) após as últimas alterações de `PRESS START` piscando e som `0x121`.
