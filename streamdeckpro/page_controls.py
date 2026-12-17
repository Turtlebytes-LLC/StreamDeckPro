"""Copy independent mappings or follow a page without modifying local mappings."""
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

GROUPS = {'buttons': 'button', 'touchscreen': 'touch', 'dials': 'dial'}


def page_root(cfg, page):
    if page == 'default':
        return cfg.SDP_HOME
    if not re.fullmatch(r'[A-Za-z0-9._-]+', page) or page in ('.', '..'):
        raise ValueError('Invalid page')
    root = cfg.PROFILES_DIR / page
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Missing or invalid page')
    return root


def resolve_group(cfg, page, group, forbidden=None):
    seen = set()
    while True:
        root = page_root(cfg, page)
        if root in seen or root == forbidden:
            raise ValueError('This would create a circular link')
        seen.add(root)
        marker = root / ('.link-' + group)
        if page == 'default' or not marker.exists():
            if (root / group).is_symlink():
                raise ValueError('Linked directory')
            return root / group
        page = marker.read_text().strip()


def describe(cfg, page):
    root = page_root(cfg, page)
    links = {}
    result = {'links': links}
    for group in GROUPS:
        marker = root / ('.link-' + group)
        if page != 'default' and marker.exists():
            links[group] = marker.read_text().strip()
        result['touch' if group == 'touchscreen' else group] = resolve_group(cfg, page, group)
    return result


def change(cfg, page, group, operation, source=None, number=None):
    if group not in GROUPS:
        raise ValueError('Invalid control group')
    root = page_root(cfg, page)
    marker = root / ('.link-' + group)
    if operation == 'unlink' and page != 'default':
        marker.unlink(missing_ok=True)
        return {}
    if marker.exists() or marker.is_symlink():
        raise ValueError('Unlock this group first')
    src = resolve_group(cfg, source, group, root)
    if operation == 'link' and page != 'default':
        with marker.open('x') as f:
            f.write(source)
        return {}
    if operation != 'copy' or (number is not None and (type(number) is not int or number < 1)):
        raise ValueError('Invalid operation')
    dest = resolve_group(cfg, page, group)
    dest.mkdir(exist_ok=True)
    pattern = re.compile(GROUPS[group] + r'-(\d+)(?:[.-].*)?$')

    def selected(folder):
        for file in folder.iterdir():
            match = pattern.fullmatch(file.name)
            if ((match and (number is None or int(match[1]) == number)) or
                    (group == 'touchscreen' and number is None and file.name.startswith('longswipe-'))):
                if file.is_symlink() or not file.is_file():
                    raise ValueError('Only regular files can be copied')
                yield file

    incoming, old = list(selected(src)), list(selected(dest))
    if not incoming:
        raise ValueError('No mappings to copy')
    backups = cfg.SDP_HOME / '.control-backups'
    backups.mkdir(mode=0o700, exist_ok=True)
    backup = Path(tempfile.mkdtemp(dir=backups, prefix=f'{page}-{group}-'))
    for file in old:
        shutil.copy2(file, backup)
    try:
        for file in old:
            file.unlink()
        for file in incoming:
            shutil.copy2(file, dest)
    except OSError:
        for file in incoming:
            (dest / file.name).unlink(missing_ok=True)
        for file in old:
            shutil.copy2(backup / file.name, dest)
        raise
    return {'backup': backup}


if __name__ == '__main__':
    from . import config
    request = json.loads(sys.argv[1])
    try:
        result = change(config, **request) if 'operation' in request else describe(config, **request)
        print(json.dumps(dict(result, success=True), default=str))
    except (OSError, TypeError, ValueError) as error:
        print(json.dumps(dict(success=False, error=str(error))))
