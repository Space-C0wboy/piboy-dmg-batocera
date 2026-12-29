#!/usr/bin/env python3
"""Add the PiBoy pad mapping to es_input.cfg, numbered for the running driver.

usage: pad-mapping.py <es_input.cfg> <mapping.xml>     (or --selftest)
       pad-mapping.py --has-code <code> <device name>

SDL numbers a joystick's buttons by ascending evdev code, so a button's id
depends on which codes the kernel driver declares. Batocera 43's xpi_gamecon
and Batocera 44's declare different sets: a mapping with fixed ids leaves
A and B dead on the other one. The ids are therefore read from the device.
"""
import glob, os, struct, sys, xml.etree.ElementTree as ET

BTN_JOYSTICK = 0x120
# Batocera 44's DMG driver has no BTN_C/BTN_Z: Z and C report as TL/TR and the
# rear shoulders as TL2/TR2 (gc_dmg_btns in xpi_gamecon.c).
DMG_44 = {'a': 304, 'b': 305, 'x': 307, 'y': 308, 'pageup': 312, 'pagedown': 313,
          'l2': 310, 'r2': 311, 'select': 314, 'hotkey': 314, 'start': 315, 'l3': 316}


def sdl_order(codes):
    """Button codes in the order SDL gives them ids."""
    codes = set(codes)
    return sorted(c for c in codes if c >= BTN_JOYSTICK) + sorted(c for c in codes if 0x100 <= c < BTN_JOYSTICK)


def device_codes(name):
    """Key codes the named input device declares, or [] when it is absent."""
    bits = struct.calcsize('L') * 8
    for d in glob.glob('/sys/class/input/event*/device'):
        try:
            if open(d + '/name').read().strip() != name:
                continue
            words = open(d + '/capabilities/key').read().split()
        except OSError:
            continue
        mask = sum(int(w, 16) << (bits * i) for i, w in enumerate(reversed(words)))
        return [c for c in range(mask.bit_length()) if mask >> c & 1]
    return []


def align(cfg, codes):
    """Renumber cfg's buttons for a pad declaring `codes`. True when changed."""
    order = sdl_order(codes)
    if not order:
        return False
    before = ET.tostring(cfg)
    if cfg.get('deviceName') == 'PiBoy DMG Controller' and 306 not in order:
        for i in [i for i in cfg.findall('input') if i.get('type') == 'button']:
            cfg.remove(i)
        for n, c in DMG_44.items():
            ET.SubElement(cfg, 'input', name=n, type='button', id='0', value='1', code=str(c))
    for i in [i for i in cfg.findall('input') if i.get('type') == 'button']:
        c = int(i.get('code'))
        if c in order:
            i.set('id', str(order.index(c)))
        else:
            cfg.remove(i)  # the driver has no such button
    return ET.tostring(cfg) != before


def selftest():
    codes44 = [304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316]
    here = os.path.dirname(os.path.abspath(__file__))
    cfg = ET.parse(os.path.join(here, 'piboy-input.xml')).getroot()
    assert align(cfg, codes44)
    got = {i.get('name'): (i.get('id'), i.get('code')) for i in cfg.findall('input') if i.get('type') == 'button'}
    assert got == {'a': ('0', '304'), 'b': ('1', '305'), 'x': ('2', '307'), 'y': ('3', '308'),
                   'l2': ('4', '310'), 'r2': ('5', '311'), 'pageup': ('6', '312'), 'pagedown': ('7', '313'),
                   'select': ('8', '314'), 'hotkey': ('8', '314'), 'start': ('9', '315'), 'l3': ('10', '316')}, got
    assert len(cfg.findall('input')) == len(got) + 6  # hat and stick entries kept
    assert not align(cfg, codes44)  # second run changes nothing
    assert not align(cfg, [])  # no device: mapping left as shipped
    xrs = ET.parse(os.path.join(here, 'piboy-xrs-input.xml')).getroot()
    assert not align(xrs, [int(i.get('code')) for i in xrs.findall('input') if i.get('type') == 'button'])
    print('ok')


def main(dst, src):
    new = ET.parse(src).getroot()
    if os.path.exists(dst):
        tree = ET.parse(dst); root = tree.getroot()
    else:
        root = ET.Element('inputList'); tree = ET.ElementTree(root)
    # Both PiBoy pads have the same GUID: match the name too.
    mine = [c for c in root.findall('inputConfig')
            if c.get('deviceGUID') == new.get('deviceGUID') and c.get('deviceName') == new.get('deviceName')]
    # xpi_user.py before 2026-09-30 reported the XRS's Select as START and Start
    # as SELECT: a mapping made with it has select on code 315. Swap it back.
    msg = ''
    for c in mine:
        sel = [i for i in c.findall('input') if i.get('name') == 'select']
        if c.get('deviceName') == 'Experimental Pi Controller' and sel and sel[0].get('code') == '315':
            for i in c.findall('input'):
                if i.get('code') in ('314', '315'):
                    i.set('code', '315' if i.get('code') == '314' else '314')
            msg = 'Select and Start swapped back (older xpi-user driver)'
    if not mine:
        root.append(new); mine = [new]; msg = 'added'
    codes = device_codes(new.get('deviceName'))
    if any([align(c, codes) for c in mine]) and msg != 'added':
        msg = msg or 'button ids renumbered for this driver'
    if msg:
        tree.write(dst, encoding='utf-8', xml_declaration=True)
    print('  pad mapping ' + (msg or 'already present'))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--has-code']:  # exit 0 when the named pad declares the code
        sys.exit(0 if int(sys.argv[2]) in device_codes(sys.argv[3]) else 1)
    selftest() if sys.argv[1:] == ['--selftest'] else main(*sys.argv[1:3])
