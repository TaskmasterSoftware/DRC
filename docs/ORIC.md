# Oric text database compilation

This fork adds the `ORIC` target for the Oric-1 and Oric Atmos text
interpreters. It supports the V1/V2 runtime path and the text-only V3 runtime.
It does not compile graphics for Oric.

The fork uses DAAD machine ID **10** for Oric. This is the ID allocated in this
fork's compiler/runtime pairing; it is not a claim that the upstream DAAD
maintainers have assigned it. The DDB keeps the existing `0x8400` pointer
origin, uses little-endian pointers, and describes a 40-column by 28-row text
screen. `ORIC`, `ORIC_V2` or `ORIC_V3`, `BIT8`, `COLS`, and `ROWS` are available
to DSF conditionals.

## Compile a V3 DDB and XM file

Build the frontend with Free Pascal, then run the frontend and PHP backend:

```sh
fpc -Fu./src ./src/drf.pas
./drf ORIC path/to/GAME.DSF path/to/GAME.json -v3
php ./src/drb.php ORIC EN path/to/GAME.json path/to/GAME.DDB
```

Use `ES` instead of `EN` for a Spanish database. The frontend has no Oric
subtarget. When the game contains `XMES` or `XMESSAGE`, the backend writes the
raw external message stream as `GAME.XM` beside `GAME.DDB`. It uses the DDB's
message dictionary and writes it without a wrapper or load-address header.
Games without external messages do not get an `.XM` file.

`XMES`, `XMESSAGE`, and `INDIR` require `-v3`. The Oric text target rejects
`XSPLITSCR` and `XUNDONE`; it does not support raster/vector picture
extensions, external fonts, or BBC-specific services. The runtime reads XM
from Microdisc OricDOS on demand; see the interpreter repository's
`docs/oric-v3-text-only.md` for its disk format and packaging limits.

## Verify compiler support

From this repository's root:

```sh
python3 -m unittest discover -s tests -v
```

The tests compile a minimal V3 Oric DDB, check its machine ID, geometry and
CondAct bytes, decode the generated `.XM` stream against the DDB dictionary,
and check V2/V3 target gates.
