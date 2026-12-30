"""Embed the configurator policy in each independently installed input reader."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'sources/bcm-components'
START = '# BEGIN hold policy'
END = '# END hold policy'


def generated():
    toolkit = ROOT/'bcm-toolkit'
    controllers = ROOT/'bcm-controller-shortcuts/src'
    source = (toolkit/'bin/controller_configurator.py').read_text()
    policy = source[source.index(START):source.index(END)]
    for path in (toolkit/'listeners/keyboard_hotkeys.py',controllers/'steam_hid.py',controllers/'bcm-controller-gamepads.py'):
        text = path.read_text()
        yield path, text[:text.index(START)] + policy + text[text.index(END):]


if __name__ == '__main__':
    for path, text in generated():
        path.write_text(text)
