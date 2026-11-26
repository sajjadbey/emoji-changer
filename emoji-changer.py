#!/usr/bin/env python3
"""Emoji Switcher — Linux user-level fontconfig manager, Python 3.9+."""
import curses
import os
import sys
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET

HOME = Path.home()
CONF = Path(os.environ.get('XDG_CONFIG_HOME', HOME / '.config')) / 'fontconfig/conf.d'
FONTS = Path(os.environ.get('XDG_DATA_HOME', HOME / '.local/share')) / 'fonts/emoji-switcher'
RULE = CONF / '99-z-emoji-switcher.conf'
# Only migrate the exact filenames used in the preceding manual instructions,
# and only with explicit permission. Preserve their original bytes.
LEGACY = ['75-twemoji.conf', '99-emoji.conf', '99-disable-noto-emoji.conf']
BACKUP = CONF / '.emoji-switcher-backups'
CATALOG = [
 ('Twemoji', 'Flat Twitter-style artwork (COLRv0)', 'https://github.com/poppingmoon/twemoji-colr/releases/download/v0.7.0%2B2026.09.09/TwemojiMozilla.ttf'),
 ('Google Noto', 'Google color emoji (COLRv1)', 'https://raw.githubusercontent.com/googlefonts/noto-emoji/main/fonts/Noto-COLRv1.ttf'),
 ('OpenMoji', 'Outlined colorful artwork (COLRv0)', 'https://raw.githubusercontent.com/hfg-gmuend/openmoji/master/font/OpenMoji-color-glyf_colr_0/OpenMoji-color-glyf_colr_0.ttf'),
]

def run(*args):
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()

def current():
    return run('fc-match', '-f', '%{family}', 'emoji')

def installed():
    return sorted(set(run('fc-list', '-f', '%{family}\n').splitlines()))

def scan(path):
    family = run('fc-scan', '--format', '%{family}\n', str(path)).splitlines()
    if not family or not family[0].strip():
        raise ValueError('No valid font family found')
    return family[0].split(',')[0].strip()

def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data); f.flush(); os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True); raise
    try: os.replace(temp, path)
    finally: temp.unlink(missing_ok=True)

def download(index, progress):
    name, _, url = CATALOG[index]
    FONTS.mkdir(parents=True, exist_ok=True)
    dest = FONTS / (name.replace(' ', '-') + '.ttf')
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'font.ttf'
        req = urllib.request.Request(url, headers={'User-Agent': 'EmojiSwitcher/1.0'})
        with urllib.request.urlopen(req, timeout=30) as response, p.open('wb') as out:
            total = int(response.headers.get('Content-Length') or 0); count = 0
            while True:
                chunk = response.read(65536)
                if not chunk: break
                count += len(chunk)
                if count > 100 * 1024 * 1024: raise ValueError('Download exceeds 100 MiB')
                out.write(chunk)
                progress(f'Downloading {name}: {count/1048576:.1f} MiB' + (f' / {total/1048576:.1f} MiB' if total else ''))
        with p.open('rb') as f:
            if f.read(4) not in (b'\x00\x01\x00\x00', b'OTTO', b'ttcf'): raise ValueError('Download is not an OpenType font')
        family = scan(p)
        atomic(dest, p.read_bytes())
    return family

def xml_rule(family, strict):
    root = ET.Element('fontconfig')
    m = ET.SubElement(root, 'match', target='pattern')
    test = ET.SubElement(m, 'test', name='family', qual='any')
    ET.SubElement(test, 'string').text = 'emoji'
    edit = ET.SubElement(m, 'edit', name='family', mode='prepend', binding='strong')
    ET.SubElement(edit, 'string').text = family
    if strict and family != 'Noto Color Emoji':
        # KDE explicitly asks for this family; hiding it forces fallback.
        select = ET.SubElement(root, 'selectfont')
        reject = ET.SubElement(select, 'rejectfont')
        pattern = ET.SubElement(reject, 'pattern')
        patelt = ET.SubElement(pattern, 'patelt', name='family')
        ET.SubElement(patelt, 'string').text = 'Noto Color Emoji'
        m = ET.SubElement(root, 'match', target='pattern')
        test = ET.SubElement(m, 'test', name='family', qual='any')
        ET.SubElement(test, 'string').text = 'Noto Color Emoji'
        edit = ET.SubElement(m, 'edit', name='family', mode='prepend', binding='strong')
        ET.SubElement(edit, 'string').text = family
    ET.indent(root)
    return b'<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n' + ET.tostring(root, encoding='utf-8') + b'\n'

def refresh():
    run('fc-cache', '-f')

def apply(family, strict, migrate):
    old = RULE.read_bytes() if RULE.exists() else None
    moved = []
    try:
        if migrate:
            BACKUP.mkdir(parents=True, exist_ok=True)
            for name in LEGACY:
                src, dst = CONF/name, BACKUP/name
                if src.exists():
                    if dst.exists(): raise RuntimeError(f'Backup already exists: {dst}')
                    src.rename(dst); moved.append((src,dst))
        atomic(RULE, xml_rule(family, strict))
        refresh()
        actual = current()
        if family not in actual.split(','):
            raise RuntimeError(f'Fontconfig selected {actual}, not {family}. Check other rules.')
        if strict and family != 'Noto Color Emoji' and 'Noto Color Emoji' in installed():
            raise RuntimeError('Noto Color Emoji is still visible to fontconfig')
        return actual
    except BaseException:
        if old is None: RULE.unlink(missing_ok=True)
        else: atomic(RULE, old)
        for src,dst in reversed(moved): dst.rename(src)
        refresh()
        raise

def restore():
    for name in LEGACY:
        if (BACKUP/name).exists() and (CONF/name).exists():
            raise RuntimeError(f'Restore conflict: {CONF/name}; resolve manually')
    RULE.unlink(missing_ok=True)
    for name in LEGACY:
        if (BACKUP/name).exists(): (BACKUP/name).rename(CONF/name)
    refresh()
    return current()

def ui(stdscr):
    curses.curs_set(0); stdscr.keypad(True)
    if curses.has_colors():
        curses.start_color(); curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_GREEN, -1)
    accent = curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD
    desktop = os.environ.get('XDG_CURRENT_DESKTOP', 'Unknown')
    def put(y,x,s,style=0):
        h,w = stdscr.getmaxyx()
        if y < h-1 and x < w-1:
            try: stdscr.addnstr(y,x,str(s),w-x-1,style)
            except curses.error: pass
    def header():
        stdscr.erase(); put(1,3,'EMOJI SWITCHER  /  Linux',accent)
        put(2,3,f'Desktop: {desktop}   |   User-level configuration')
        put(3,3,'Current: '+current())
        put(4,3,'─' * 62)
    def choose(title, entries):
        idx=0; offset=0
        while True:
            header(); put(6,3,title, curses.A_BOLD)
            h,_=stdscr.getmaxyx(); capacity=max(1,h-10)
            offset=min(offset,idx); offset=max(offset,idx-capacity+1)
            for i in range(offset,min(len(entries),offset+capacity)):
                put(8+i-offset,3,(' > ' if i==idx else '   ')+entries[i], curses.A_REVERSE if i==idx else 0)
            put(h-2,3,'↑ ↓ Navigate    Enter Select    Esc Back',accent)
            stdscr.refresh(); k=stdscr.getch()
            if k in (27,ord('q')): return None
            if k in (curses.KEY_UP,ord('k')): idx=(idx-1)%len(entries)
            if k in (curses.KEY_DOWN,ord('j')): idx=(idx+1)%len(entries)
            if k in (10,13,curses.KEY_ENTER): return idx
    def message(title, lines, wait=True):
        header(); put(6,3,title,accent)
        for i,line in enumerate(lines): put(8+i,3,line)
        if wait: put(stdscr.getmaxyx()[0]-2,3,'Press any key to continue')
        stdscr.refresh()
        if wait: stdscr.getch()
    while True:
        action=choose('Choose an action', [f'{n} — {d}' for n,d,_ in CATALOG]+['Use an installed emoji font','Restore previous configuration','Exit'])
        if action is None or action==len(CATALOG)+2: return
        try:
            if action==len(CATALOG)+1:
                if choose('Remove managed rule and restore migrated files?', ['Cancel','Restore'])==1:
                    message('Restored', [restore(),'Restart applications or log out and back in.','Downloaded fonts are retained.'])
                continue
            if action==len(CATALOG):
                families=[x for x in installed() if any(s in x.lower() for s in ('emoji','twemoji','openmoji','blobmoji'))]
                if not families: message('No emoji fonts found', ['Download one from the main menu.']); continue
                i=choose('Installed emoji families',families)
                if i is None: continue
                family=families[i]
            else:
                # Reuse the exact distro font when available (including Fedora Twemoji).
                aliases={'Twemoji':['Twemoji','Twemoji Mozilla'],'Google Noto':['Noto Color Emoji'],'OpenMoji':['OpenMoji Color','OpenMoji-Color']}
                family=next((x for x in aliases[CATALOG[action][0]] if x in installed()),None)
                if family is None:
                    family=download(action,lambda s:message('Fetching font',[s],False))
            default_strict='kde' in desktop.lower() or 'plasma' in desktop.lower()
            options=['Strict mode — hide Noto Color Emoji (KDE flags fix)','Normal mode — prefer chosen font, keep fallbacks','Cancel']
            if not default_strict: options[0],options[1]=options[1],options[0]
            mode=choose('Choose override mode for '+family,options)
            if mode is None or mode==2: continue
            strict=options[mode].startswith('Strict')
            migrate=False
            if any((CONF/n).exists() for n in LEGACY):
                choice=choose('Earlier manual rules detected. Back up and disable them?', ['Yes — preserve originals for restore','No — leave untouched','Cancel'])
                if choice is None or choice==2: continue
                migrate=choice==0
            if choose('Apply '+family+' for this user?', ['Cancel','Apply'])!=1: continue
            message('Applying configuration',['Refreshing font cache...'],False)
            result=apply(family,strict,migrate)
            message('Fontconfig verified', [result,'Restart applications or log out and back in.','For KDE you can restart plasma-plasmashell.service.'])
        except Exception as exc:
            message('Operation failed',str(exc).splitlines()[:8]+['No successful switch is claimed.'])

def main():
    if not sys.platform.startswith('linux') or os.geteuid()==0:
        sys.exit('Run as a normal user on Linux, not with sudo.')
    missing=[x for x in ('fc-list','fc-match','fc-cache','fc-scan') if not shutil.which(x)]
    if missing: sys.exit('Install fontconfig using your distro package manager: '+', '.join(missing))
    if not sys.stdin.isatty() or not sys.stdout.isatty(): sys.exit('Run in an interactive terminal.')
    curses.wrapper(ui)

if __name__=='__main__': main()

