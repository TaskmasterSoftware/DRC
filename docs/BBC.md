# BBC Master 128 database compilation

This fork adds the **BBC** compiler target with the required **MASTER**
subtarget. It generates databases for the
existing BBC Master V2+ and V3 interpreters. This stage does not convert
graphics/fonts, build DFS images, or supply DAAD Ready `.BAT` integration.
It does not modify the interpreter.

## Build DRF locally

Use Free Pascal 3.2.2 or compatible. The lexer is already generated and
checked in: no lexer generator or Lazarus project is needed for this change.

From the repository root on Windows:

```bat
cd src
fpc -B drf.pas
cd ..
```

This produces `src\drf.exe`. Use the matching `src\drb.php` from this fork,
not an older DAAD Ready copy. DRB needs PHP with the XML/UTF-8 support it
already required upstream. Free Pascal 3.2.2 and PHP 8.4 were used for the
automated checks. PHP 8.4 may report deprecation notices in existing upstream
code; these are not bytes in the output files.

## Compile the supplied example

**V2+** (DDB version 2, including the BBC SETAT extension):

```bat
src\drf.exe BBC MASTER examples\BBC_MINIMAL.DSF BBCMIN.json
php src\drb.php BBC MASTER EN BBCMIN.json BBCMIN.DDB
```

**V3**:

```bat
src\drf.exe BBC MASTER examples\BBC_MINIMAL.DSF BBCMIN.json -v3
php src\drb.php BBC MASTER EN BBCMIN.json BBCMIN.DDB
```

On Linux/macOS, replace `src\drf.exe` with `./src/drf` and backslashes
with forward slashes. `EN` and `ES` select the corresponding English/Spanish
database encoding; use the matching interpreter language.

Always recompile the DSF with target/subtarget `BBC MASTER`; do not reuse JSON previously
compiled for CPC or ZX. Only the frontend takes `-v3`: the backend reads the
version from the generated JSON. Do not use `-7` if you want the original
accented characters preserved.

`BBC` names the machine family; `MASTER` selects the currently supported
BBC Master 128. Both tools require the subtarget, case-insensitively.
The former commands without `MASTER` must be updated. Other BBC subtargets
are rejected, rather than silently compiling for Master.
BBC B+ 128K support is reserved for later work and may require different
interpreter binaries. No B+ runtime, loader or binary format is added here.

Check both commands' exit status. A nonzero status is a failed build;
do not use files left by a failed build.

## Source symbols and layout

| Symbol | Value |
|---|---|
| `BBC` | 1 |
| `MASTER` | 1 |
| `MODE_MASTER` | 1, following DRF's standard subtarget convention |
| `BIT8` | 1 |
| `COLS` | 40 |
| `ROWS` | 32 |
| `BBC_V2PLUS` | 1 in the default build only |
| `BBC_V3` | 1 with `-v3` only |

Use normal DRF conditionals, for example `#ifdef "BBC_V3"`.
`ROWS` describes the **whole screen**, not a particular text window.
In the V3 MODE 2 split, the designer still assigns Window 0 to the 96-pixel
picture area and places text below the separator. The compiler does not
silently alter game windows.

## Binary compatibility

BBC uses project-allocated machine ID 9 and submachine ID 1 for Master 128.
English DDBs therefore begin with `02 90 01` for V2+, while Spanish DDBs use
`02 91 01`; V3 changes the first byte to `03`. This ID is reserved for this
project unless DAAD maintainers confirm that it is already assigned.

The DDB retains little-endian absolute pointers based at `0x8400`, matching
the current Master interpreter's address conversion. Existing Spectrum ID 1
DDBs remain accepted by the interpreter for compatibility with test databases,
but the BBC compiler no longer emits them.

Submachine ID 1 is Master 128. Keep ID 2 available for a possible future BBC
B+ profile; do not treat it as implemented until it has a separate runtime and
compatibility checks.

Do not change that pointer origin using `-b`; `-b=0x8400` is accepted.
The current address representation limits the DDB to **31,743 bytes**,
including its header. A larger database needs interpreter/address-format
work, not simply more sideways RAM.

The DDB is raw: no CPC interpreter merge, DOS/+3 header, Commodore load
address, or word-alignment padding. BBC rejects `-p`, `-np`, and `-x`.
The latter option moves normal messages out of the DDB, which this BBC
format does not support.

## CondAct handling

- Native `BEEP duration pitch` keeps its operand order and 1/50-second
  duration. BBC pitch clamping remains the interpreter's job; the compiler
  does not turn otherwise valid BBC pitches into `PAUSE`.
- `PAUSE` keeps its native duration. Indirect operands are not scaled.
- `XPLAY` expands to native BEEP/PAUSE units; at tempo 120 an O4 quarter-note
  C is `BEEP 25 120`.
- `SETAT` is available in both BBC profiles, at opcode 124.
- V3 `INDIR` and second-operand `@` indirection retain the upstream encoding.
  The upstream direct/indirect entry-sharing fixes are retained.
- V3 `XSPLITSCR value` becomes `GFX value 15`. It does not generate assets.
- `XMES`, `XMESSAGE`, `XSPLITSCR`, and `INDIR` require `-v3` on BBC.
  Alternatively, `-force-normal-messages` explicitly converts XMES/XMESSAGE
  source text into ordinary DDB messages and can be used for V2+.
- `XUNDONE` is rejected; use native `NOTDONE`. Other deprecated upstream
  extensions remain deprecated. Native `EXTERN`, `CALL`, and `SFX` are not
  promises of binary compatibility with another machine's executable code.

## Native V3 XMessages output

When used, XMessages are written beside the DDB as `<DDB basename>.XM`.
For example `BBCMIN.DDB` produces `BBCMIN.XM`. This is one raw resident
stream, not CPC's numbered `00.XMB`, `01.XMB`, etc.

There is no header or chunk padding. Text uses the **same optimised token
dictionary actually written to the DDB**, XOR `0xFF`, with stored `0xF5`
terminators. `XMESSAGE` includes its newline; it is not a separate runtime
opcode. Compiled opcode 120 contains the little-endian offset in this stream.

The XM stream and the combined DDB+XM must each fit the interpreter's
65,535-byte asset accounting. Actual available banks, and later graphics
resources, impose further limits that the release packager must check.

This compiler step does not install files on a BBC disk. With an existing
loader, the compiled DDB ultimately becomes `GAMEDB` and the XM stream
`GAMEXM` for a chosen 1–5-character game stem. The currently required FONT
(V3) or GR/font package (V2+) must still be supplied separately.
Those conversion/packaging steps are intentionally outside this change.

## Regression checks

With Python 3, Free Pascal and PHP available, run from the repository root:

```text
python -m unittest discover -s tests -v
```

The tests build DRF in a temporary directory and examine real compiled
databases, including symbols, geometry, V2+/V3 headers, SETAT, sound,
indirection/entry sharing, XMessages dictionary round-tripping, bank-crossing
offsets, invalid options and oversized output. CPC and ZX builds are also
checked. They do not require this interpreter workspace or its emulator tools.
