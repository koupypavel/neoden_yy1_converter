#!/usr/bin/env python3
"""Eagle and Fusion 360 Electronics boards -> NeoDen YY1 placement files.

Two ways in:

  The board itself.  An Eagle 6+ .brd (and what Fusion 360 Electronics
  exports as "EAGLE 9.x BRD") is XML. Every element carries its package,
  value, position and a rotation such as R90 or MR270 -- the M is "mirrored",
  which is the bottom side. Packages list their contacts: <smd> for surface
  mount, <pad> for through-hole, which is how through-hole parts are dropped.
  The outline is the wires on layer 20 (Dimension).

  A mount file.  The .mnt written by the ULP in Daniel Hartung's
  neodenYY1-csv-generator (https://github.com/DanielHartung/neodenYY1-csv-generator,
  Fusion360/mount.ulp): one part per line, name;value;package;x;y;rotation.
  CadSoft's own mountsmd.ulp files are read too (name x y rotation value
  package, .mnt for top and .mnb for bottom). A mount file has no outline
  and no pads, so the board size is estimated and nothing is dropped as
  through-hole.

Positions are placement centres the way both ULPs compute them: the middle
of the contacts' extent, not the package's origin.

    ./eagle2yy1.py path/to/project           # newest .brd, else .mnt
    ./eagle2yy1.py board.brd --outdir /media/sdcard
    ./eagle2yy1.py project.mnt
"""

import argparse
import io
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from glob import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yy1lib as yy1
import pads2yy1 as p2y

FIDUCIAL = re.compile(r'fid|fiducial', re.I)
DIMENSION = '20'


def die(msg):
    sys.stderr.write('error: %s\n' % msg)
    raise SystemExit(msg)


# --- the board (.brd XML) ------------------------------------------------------

def is_eagle_board(path):
    """An Eagle XML board, not another tool's .brd (Allegro, old KiCad)."""
    try:
        with open(path, 'rb') as handle:
            head = handle.read(600)
    except (IOError, OSError):
        return False
    if head[:2] == b'PK':
        try:
            with zipfile.ZipFile(path) as z:
                return any(n.lower().endswith('.brd') for n in z.namelist())
        except zipfile.BadZipFile:
            return False
    return b'<eagle' in head or b'<!DOCTYPE eagle' in head


def _root(path):
    with open(path, 'rb') as handle:
        head = handle.read(2)
    if head == b'PK':                       # a Fusion archive with the board inside
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.lower().endswith('.brd'))
            return ET.fromstring(z.read(name))
    return ET.parse(path).getroot()


def parse_rot(text):
    """'MR270' -> (270.0, mirrored). S (spin) and L (locked) flags are ignored."""
    text = (text or 'R0').upper()
    m = re.search(r'R(-?[\d.]+)', text)
    return (float(m.group(1)) if m else 0.0), 'M' in text.split('R')[0]


def _f(node, name, default=0.0):
    try:
        return float(node.get(name, default))
    except (TypeError, ValueError):
        return default


def read_brd(path):
    """Components and outline points (mm) off an Eagle board file."""
    root = _root(path)
    board = root.find('.//board')
    if board is None:
        raise ValueError('%s has no <board> -- is it a schematic or library?' % path)

    # package -> ([(x, y, w, h)], through-hole?) in the package's own frame
    packages = {}
    for lib in board.iter('library'):
        for pkg in lib.iter('package'):
            contacts, tht = [], False
            for smd in pkg.findall('smd'):
                w, h = _f(smd, 'dx'), _f(smd, 'dy')
                rot, _ = parse_rot(smd.get('rot'))
                if int(round(rot)) % 180 == 90:
                    w, h = h, w
                contacts.append((_f(smd, 'x'), _f(smd, 'y'), w, h))
            for pad in pkg.findall('pad'):
                d = _f(pad, 'diameter') or _f(pad, 'drill') * 1.6
                contacts.append((_f(pad, 'x'), _f(pad, 'y'), d, d))
                tht = True
            packages[(lib.get('name', ''), pkg.get('name', ''))] = (contacts, tht)

    current = None
    for v in root.iter('variantdef'):
        if v.get('current') == 'yes':
            current = v.get('name')

    comps = []
    for el in board.iter('element'):
        populate = el.get('populate', 'yes') != 'no'
        for var in el.findall('variant'):
            if current and var.get('name') == current and var.get('populate') == 'no':
                populate = False
        rot, mirrored = parse_rot(el.get('rot'))
        contacts, tht = packages.get((el.get('library', ''), el.get('package', '')), ([], False))
        ex, ey = _f(el, 'x'), _f(el, 'y')
        a = math.radians(rot)
        cos_a, sin_a = math.cos(a), math.sin(a)
        xs, ys = [], []
        for cx, cy, w, h in contacts:
            if mirrored:
                cx = -cx
            xs.append(ex + cx * cos_a - cy * sin_a)
            ys.append(ey + cx * sin_a + cy * cos_a)
        if contacts:
            x, y = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
            bw = max(c[0] + c[2] / 2 for c in contacts) - min(c[0] - c[2] / 2 for c in contacts)
            bh = max(c[1] + c[3] / 2 for c in contacts) - min(c[1] - c[3] / 2 for c in contacts)
            body = (bw, bh)
        else:
            x, y, body = ex, ey, None
        comps.append({'ref': yy1.clean(el.get('name', '')),
                      'comment': yy1.clean(el.get('value', '')),
                      'pattern': el.get('package', '').strip(),
                      'x': x, 'y': y, 'rot': rot, 'mirrored': mirrored,
                      'tht': tht, 'pads': len(contacts), 'body': body,
                      'populate': populate})

    points = []
    plain = board.find('plain')
    if plain is not None:
        for wire in plain.findall('wire'):
            if wire.get('layer') == DIMENSION:
                points += [(_f(wire, 'x1'), _f(wire, 'y1')), (_f(wire, 'x2'), _f(wire, 'y2'))]
        for circle in plain.findall('circle'):
            if circle.get('layer') == DIMENSION:
                cx, cy, r = _f(circle, 'x'), _f(circle, 'y'), _f(circle, 'radius')
                points += [(cx - r, cy - r), (cx + r, cy + r)]
    return comps, points


# --- mount files ---------------------------------------------------------------

def read_mount(path):
    """A .mnt/.mnb mount file, either flavour. Returns components."""
    bottom = path.lower().endswith('.mnb')
    with io.open(path, encoding='utf-8-sig', errors='replace') as handle:
        lines = [l.strip() for l in handle.read().splitlines()]
    comps = []
    for line in lines:
        if not line or line.startswith(('#', '//')):
            continue
        if ';' in line or ',' in line:
            # Hartung's ULP: name;value;package;x;y;rotation;
            cells = [c.strip() for c in re.split(r'[;,]', line)]
            if len(cells) < 6:
                continue
            name, value, package, x, y, rot = cells[:6]
        else:
            # CadSoft mountsmd.ulp: name x y rotation value package
            cells = line.split()
            if len(cells) < 4:
                continue
            name, x, y, rot = cells[:4]
            value = cells[4] if len(cells) > 5 else ''
            package = cells[-1] if len(cells) > 4 else ''
        try:
            x, y, rot = float(x), float(y), float(rot)
        except ValueError:
            continue                        # a header line
        comps.append({'ref': yy1.clean(name), 'comment': yy1.clean(value),
                      'pattern': package, 'x': x, 'y': y, 'rot': rot,
                      'mirrored': bottom, 'tht': False, 'pads': 1, 'body': None,
                      'populate': True})
    return comps


# --- discovery -----------------------------------------------------------------

def boards_in(folder):
    seen, out = set(), []
    for pattern in ('*.brd', '*.fbrd'):
        for path in glob(os.path.join(folder, pattern)):
            key = os.path.normcase(path)
            if key not in seen and is_eagle_board(path):
                seen.add(key)
                out.append(path)
    return sorted(out, key=os.path.getmtime, reverse=True)


def mounts_in(folder):
    seen, out = set(), []
    for pattern in ('*.mnt', '*.mnb'):
        for path in glob(os.path.join(folder, pattern)):
            if os.path.normcase(path) not in seen:
                seen.add(os.path.normcase(path))
                out.append(path)
    return sorted(out, key=os.path.getmtime, reverse=True)


def ref_key(ref):
    m = re.match(r'^([A-Za-z_]*)(\d*)(.*)$', ref)
    return (m.group(1).upper(), int(m.group(2) or 0), m.group(3)) if m else (ref, 0, '')


# --- the conversion -----------------------------------------------------------

def arguments(argv=None):
    parser = argparse.ArgumentParser(
        description='Convert an Eagle / Fusion 360 board to NeoDen YY1 placement files.')
    parser.add_argument('project', help='project directory, a .brd, or a .mnt mount file')
    parser.add_argument('--outdir', help='where to write (default: <project>)')
    parser.add_argument('--prefix', help='output filename prefix')
    parser.add_argument('--profile', help='settings JSON')
    parser.add_argument('--include-tht', action='store_true',
                        help='keep through-hole parts instead of dropping them')
    parser.add_argument('--exclude', default='',
                        help='comma-separated designators to leave out')
    parser.add_argument('--bottom-rot', default='as-is',
                        choices=['as-is', 'negate', 'mirror180'],
                        help='bottom-side rotation convention (default: as-is)')
    return parser.parse_args(argv)


def defaults(project):
    return arguments([project])


def analyse(args, say=print):
    """Read the board or mount file; return a pads2yy1.Conversion."""
    project = os.path.abspath(args.project)
    source = None
    if os.path.isfile(project):
        source, project = project, os.path.dirname(project)
    if not os.path.isdir(project):
        die('%s is not a directory' % project)
    if not source:
        boards, mounts = boards_in(project), mounts_in(project)
        if boards:
            source = boards[0]
            if len(boards) > 1:
                say('note:   %d boards here, using the newest: %s (others: %s)'
                    % (len(boards), os.path.basename(source),
                       ', '.join(os.path.basename(b) for b in boards[1:])))
        elif mounts:
            source = mounts[0]
        else:
            die('no Eagle .brd and no .mnt mount file in %s' % project)

    points = []
    if source.lower().endswith(('.mnt', '.mnb')):
        comps = read_mount(source)
        # the other side's file, when CadSoft's ULP wrote a pair
        twin = source[:-1] + ('b' if source.lower().endswith('t') else 't')
        if os.path.isfile(twin):
            comps += read_mount(twin)
            say('mount   %s + %s' % (os.path.basename(source), os.path.basename(twin)))
        else:
            say('mount   %s' % os.path.relpath(source, project))
        say('        %d part(s). A mount file has no outline, sides or pads: the '
            'board size is estimated and through-hole parts are not told apart '
            '-- open the .brd instead for those.' % len(comps))
        is_board = False
    else:
        if not is_eagle_board(source):
            die('%s is not an Eagle XML board (Eagle 6 or later, or Fusion 360\'s '
                'EAGLE .brd export)' % os.path.basename(source))
        comps, points = read_brd(source)
        say('board   %s' % os.path.relpath(source, project))
        say('        %d element(s), %d outline point(s)' % (len(comps), len(points)))
        is_board = True
    if not comps:
        die('no parts found in %s' % os.path.basename(source))

    prefix = args.prefix or os.path.splitext(os.path.basename(source))[0]
    profile_path = args.profile or os.path.join(project, '%s_yy1_profile.json' % prefix)
    profile = yy1.Profile.load(profile_path)
    if not profile.board:
        profile.board = prefix

    if points:
        min_x, min_y = min(p[0] for p in points), min(p[1] for p in points)
        width = max(p[0] for p in points) - min_x
        height = max(p[1] for p in points) - min_y
    else:
        xs, ys = [c['x'] for c in comps], [c['y'] for c in comps]
        # A mount file is in the board's own coordinates, whose origin is
        # normally the lower-left corner: keep it when the parts allow.
        min_x = 0.0 if min(xs) >= 0 else min(xs) - 2.0
        min_y = 0.0 if min(ys) >= 0 else min(ys) - 2.0
        width, height = max(xs) - min_x + 3.0, max(ys) - min_y + 3.0
    say('board   %.3f x %.3f mm%s' % (width, height,
                                      '' if points else ' (estimated from the parts)'))

    exclude = set(r.strip() for r in (args.exclude or '').split(',') if r.strip())
    sides = {'T': [], 'B': []}
    dropped, fiducials = [], []
    for c in comps:
        ref = c['ref']
        if not ref:
            continue
        side = 'B' if c['mirrored'] else 'T'
        mm_x, mm_y = c['x'] - min_x, c['y'] - min_y
        if side == 'B':
            mm_x = width - mm_x
        if FIDUCIAL.search(ref) or FIDUCIAL.search(c['pattern']):
            fiducials.append((ref, round(mm_x, 3), round(mm_y, 3), side))
            dropped.append((ref, 'fiducial mark'))
            continue
        if ref in exclude:
            dropped.append((ref, 'excluded on request'))
            continue
        if not c['populate']:
            dropped.append((ref, 'not populated in this assembly variant'))
            continue
        if c['tht'] and not args.include_tht:
            dropped.append((ref, 'through-hole -- the YY1 places SMD only'))
            continue
        if is_board and not c['pads']:
            dropped.append((ref, 'no pads -- graphical footprint, not a part'))
            continue
        package = yy1.normalise_package(c['pattern'], profile.packages)
        comment = yy1.normalise_value(c['comment'], profile.values)
        base = yy1.norm_rot(c['rot'])
        if side == 'B':
            if args.bottom_rot == 'negate':
                base = yy1.norm_rot(-base)
            elif args.bottom_rot == 'mirror180':
                base = yy1.norm_rot(180.0 - base)
        package, comment = profile.alias(package, comment)
        column = profile.settings_for(package, comment, ref)
        body = c.get('body')
        nozzle = yy1.nozzle_for_package(package) or (
            yy1.suggest_nozzle(*body) if body and min(body) > 0.2 else '')
        sides[side].append({
            'ref': ref, 'comment': comment, 'package': package,
            'x': round(mm_x, 4), 'y': round(mm_y, 4), 'base_rot': base,
            'rot': yy1.norm_rot(base + profile.rot_offset + column.get('rot_offset', 0.0)),
            'head': column['head'], 'feeder': column['feeder'],
            'speed': column['speed'], 'pick_h': column['pick_h'],
            'place_h': column['place_h'], 'mode': column['mode'],
            'skip': column['skip'], 'nozzle': nozzle,
            'raw_package': c['pattern'], 'raw_value': c['comment'],
        })
    for side in sides:
        sides[side].sort(key=lambda p: ref_key(p['ref']))
    say('parts   %d on top, %d on the bottom, %d left out'
        % (len(sides['T']), len(sides['B']), len(dropped)))
    blank = sorted(set(p['package'] for s in sides.values() for p in s if not p['comment']))
    if blank:
        say('WARNING: parts with no value on %s -- every one of a footprint would '
            'share a reel' % ', '.join(blank[:6]))

    conv = p2y.Conversion(project=project, prefix=prefix, asc_path=source, sides=sides,
                          dropped=dropped, fiducials=fiducials, width=width,
                          height=height, outline=bool(points), profile=profile)
    conv.board = source
    return conv


def main():
    args = arguments()
    conv = analyse(args)
    if not conv.placed:
        die('nothing to place')
    return 0 if p2y.write_files(conv, outdir=args.outdir, profile_path=args.profile) else 1


if __name__ == '__main__':
    sys.exit(main())
