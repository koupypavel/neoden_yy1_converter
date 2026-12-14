# Security

This is a desktop tool that reads CAD exports and writes CSV files. It runs
no code from the files it reads and makes no network connection on its own.
The only exception is *Help → Check for a new version*: when you press it,
the program asks GitHub for this project's latest release, and *Download*
fetches that release's program file from GitHub. Nothing about you or your
boards is sent. The Altium
reader parses a binary container; the PADS and KiCad readers parse text.

**Supported version:** the latest release on the
[releases page](https://github.com/koupypavel/neoden_yy1_converter/releases).

**Reporting a problem:** if you find a way for a crafted board file to make
the tool do something other than read it -- write outside the folder it was
pointed at, run something, hang on input -- please open an issue with the
words "security" in the title and a description of the file shape; do not
attach the file publicly. For something you would rather not describe in
public, open an issue saying only "security: please contact me" and the
maintainer will get in touch.

Expect an answer within two weeks. Fixes ship as a new release.
