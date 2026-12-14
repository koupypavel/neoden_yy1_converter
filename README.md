# NeoDen YY1 converter

Turns a board from **KiCad, PADS Layout, Altium Designer or Eagle / Fusion 360**
into the placement file a NeoDen YY1 pick-and-place machine reads off its SD
card, with feeders, nozzles, placement order and nozzle changes already
decided. Runs on Windows and Linux.

![The Feeder bank tab](docs/guide-07-feeder-bank.png)

## What it does

- **Set up board**: one button picks a nozzle per reel, plans the nozzle
  changes (the machine allows four) and numbers the feeders.
- **Feeder list**: keep your common reels on the machine. The tool matches
  each board against them and tells you what to load, what to swap and what
  to place by hand.
- **Feeder bank**: the machine's slots as a picture. Drag a reel onto a slot
  to assign it.
- **Operator sheets**: a printable setup sheet and loading sheet with every
  export, written to the folder or SD card you pick.
- **Guide**: walks a new job through in five steps.
- **Board preview**: click a part to change its settings; both sides of a
  two-sided board are handled.

The output format was matched byte for byte against a file that ran on the
machine.

## Get it

**Windows:** download `yy1_converter.exe` from the
[latest release](https://github.com/koupypavel/neoden_yy1_converter/releases/latest).
One file, nothing to install.

**Linux:** download `yy1_converter-linux-x86_64` from the same page, then
`chmod +x` it and run it.

Later versions: *Help → Check for a new version…* in the program downloads
them for you.

**With Python 3.8+** (on Linux also `sudo apt install python3-tk`):

```bash
python yy1_gui.py
```

It needs only the standard library. For `.xlsx`/`.xls` spreadsheets, run
`pip install -r requirements-optional.txt`.

## Try it

```bash
python examples/make_demo.py
```

Then open `examples/demo_yy1_top.csv` in the window, load
`examples/demo_feeders.csv` as the feeder list and press **Set up board**.

## What to export from your CAD tool

| CAD | What the tool reads |
|---|---|
| KiCad | the *Fabrication Toolkit* plugin's `production/` folder |
| PADS Layout | an ASCII export (`.asc`) with Parts and Lines |
| Altium Designer | the `.PcbDoc` itself |
| Eagle / Fusion 360 | the `.brd` itself, or a `.mnt` mount file |

## Documentation

- **[User guide](docs/USER-GUIDE.md)**: every step with screenshots.
- **[Technical reference](docs/TECHNICAL.md)**: the file format, the rules
  and the command line.
- [Contributing](CONTRIBUTING.md), and how to report a board that converts
  wrong.

## Status

KiCad and PADS output has run on a machine. Altium and Eagle import is new
and not yet machine-tested: step one rotated part per package before a full
run. Reports from other machines are very welcome.

Eagle mount-file support follows the formats of Daniel Hartung's
[neodenYY1-csv-generator](https://github.com/DanielHartung/neodenYY1-csv-generator).

## License

MIT
