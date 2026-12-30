"""Check exact passwordless operations in the current user's sudo listing."""
import re
import sys


def allows(listing, command):
    lines = listing.splitlines()
    start = 0
    for idx, line in enumerate(lines):
        if 'may run the following commands' in line.lower():
            start = idx + 1
            break
    rules = []
    for line in lines[start:]:
        if not line.strip():
            continue
        if re.match(r'^\s+\(', line):
            rules.append(line.strip())
        elif rules and re.match(r'^\s+', line):
            rules[-1] += ' ' + line.strip()
    tag_re = re.compile(
        r'^(NOPASSWD|PASSWD|SETENV|NOSETENV|EXEC|NOEXEC|FOLLOW|NOFOLLOW|'
        r'LOG_INPUT|NOLOG_INPUT|LOG_OUTPUT|NOLOG_OUTPUT|INTERCEPT|NOINTERCEPT):\s*(.*)$'
    )
    for rule in rules:
        m = re.match(r'^\(([^)]*)\)\s*(.*)$', rule)
        if not m:
            continue
        runas_user = m.group(1).split(':', 1)[0].strip()
        if runas_user not in ('root', 'ALL'):
            continue
        nopasswd = False
        for raw_part in m.group(2).split(','):
            part = raw_part.strip()
            while True:
                t = tag_re.match(part)
                if not t:
                    break
                if t.group(1) == 'NOPASSWD':
                    nopasswd = True
                elif t.group(1) == 'PASSWD':
                    nopasswd = False
                part = t.group(2).strip()
            if nopasswd and part in ('ALL', command):
                return True
    return False


if __name__ == '__main__':
    raise SystemExit(0 if allows(sys.stdin.read(), sys.argv[1]) else 1)
