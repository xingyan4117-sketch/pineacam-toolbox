"""Generate a build-only target in a disposable copy of the vendor tree."""
from pathlib import Path
import hashlib
import re
import shutil
import sys
import xml.etree.ElementTree as ET

def extract_lcd(example, mdk):
    # Only use the reviewed DM MC02 driver. Never compile demo main or GPIO code.
    def checked(name, digest):
        data = (example / 'User' / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f'unreviewed LCD source: {name}')
        return data.decode('latin1').replace('\r\n', '\n')

    source = checked('lcd.c', 'fb0a3c9896b243deaa982d7e6cb71cbfbfa88266cc2ac4f040dfa010c878392f')
    fonts = checked('lcdfont.h', '927e68520a748cba2b52c37e018416616eb8b8e6061bf7cf50b428e70a769d5c')
    parts = ['#define USE_HORIZONTAL 2']
    for name in ('LCD_Init', 'LCD_Address_Set'):
        start = source.index('void ' + name + '(')
        body = source[start:source.index('\n}', start) + 2]
        parts.append('static ' + re.sub(r'//[^\n]*', '', body))
    start = fonts.index('const unsigned char ascii_2412[')
    font = fonts[start:fonts.index('};', start) + 2]
    parts.append('static ' + re.sub(r'/\*.*?\*/', '', font, flags=re.S))
    (mdk / 'dm_lcd.inc').write_text('\n'.join(parts) + '\n', encoding='ascii')


if len(sys.argv) != 3:
    raise SystemExit('usage: prepare.py agv-fw-bench CtrBoard-H7_LCD')
root = Path(sys.argv[1]).resolve()
if root.name != 'agv-fw-bench':
    raise SystemExit('expected separate agv-fw-bench copy')
mdk = root / 'src/代码/MDK-ARM'
extract_lcd(Path(sys.argv[2]), mdk)
project = ET.parse(mdk / 'DM_AGV.uvprojx')
target, = project.findall('./Targets/Target')
for key in ('TargetName', 'OutputName', 'OutputDirectory', 'ListingPath'):
    target.find('.//' + key).text = 'BENCH' + ('\\' if key in ('OutputDirectory', 'ListingPath') else '')
for element in target.iter():
    if element.tag.startswith('RunUserProg'):
        element.text = '0'
    if element.tag.startswith('UserProg'):
        element.text = ''
    if element.tag == 'IncludePath' and element.text:
        element.text = element.text.split(';../BSP')[0]
project.find('RTE').clear()
groups = target.find('Groups')
groups.clear()
group = ET.SubElement(groups, 'Group')
ET.SubElement(group, 'GroupName').text = 'BENCH'
files = ET.SubElement(group, 'Files')
sources = ('bench.c', 'protocol.c', 'layout.c', 'display.c')
for path in ('startup_stm32h723xx.s', '../Core/Src/system_stm32h7xx.c', *sources):
    if path in sources:
        shutil.copyfile(Path(__file__).with_name(path), mdk / path)
    item = ET.SubElement(files, 'File')
    ET.SubElement(item, 'FileName').text = Path(path).name
    ET.SubElement(item, 'FileType').text = '2' if path.endswith('.s') else '1'
    ET.SubElement(item, 'FilePath').text = path
shutil.copyfile(Path(__file__).with_name('bench.h'), mdk / 'bench.h')
project.write(mdk / 'BENCH.uvprojx', encoding='utf-8', xml_declaration=True)
