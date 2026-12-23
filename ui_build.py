"""Assemble the Manager page from its pages, styles and scripts."""
from __future__ import annotations

from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parent / 'sources/ui'
INCLUDE = re.compile(r'^(?:<!--|/\*) include ((?:pages|styles|scripts)/[a-z_]+\.(?:html|css|js)) (?:-->|\*/)\n',re.M)


def assemble(source=SOURCE):
    """Return one self-contained page. Scripts share a single scope in index order."""
    used = []

    def include(match):
        path = source / match[1]
        if path.is_symlink() or not path.is_file():
            raise ValueError('Missing or unsafe Manager page source: '+match[1])
        if match[1] in used:
            raise ValueError('Duplicate Manager page source: '+match[1])
        used.append(match[1])
        text = path.read_text(encoding='utf-8')
        if INCLUDE.search(text) or not text.endswith('\n'):
            raise ValueError('Manager page sources cannot be nested and must end with a newline: '+match[1])
        return text

    page = INCLUDE.sub(include,(source/'index.html').read_text(encoding='utf-8'))
    present = {path.relative_to(source).as_posix() for path in source.rglob('*')
               if path.is_file() and path.name != 'index.html'}
    if present != set(used):
        raise ValueError('Manager page sources missing from index.html: '+', '.join(sorted(present-set(used))))
    return page


if __name__ == '__main__':
    import sys
    sys.stdout.write(assemble())
