"""P-E103: o pacote de continuidade não segue link simbólico plantado na pasta do projeto.
Uso: python3 -I -B apply_e103.py <árvore>"""
import sys
p = sys.argv[1] + "/src/ai_coordinator/cli.py"
s = open(p, encoding="utf-8").read()
a = """    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(scrub(text), encoding='utf-8')
    return {'task': ident, 'file': str(path.resolve()), 'characters': len(text)}
"""
b = """    path = Path(os.path.abspath(destination))
    _e103_check_destination(path, task.get('project'))
    path.parent.mkdir(parents=True, exist_ok=True)
    _e103_check_destination(path, task.get('project'))
    body = scrub(text)
    _e103_write_replace(path, body)
    return {'task': ident, 'file': str(path), 'characters': len(body)}


def _e103_inside(child, parent):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _e103_check_destination(path, project):
    \"\"\"P-E103: a worker confined to the project can plant links there; refuse any link inside the
    project on the way to the destination (the destination itself is replaced, never followed).\"\"\"
    if not project:
        return
    roots = {Path(os.path.abspath(project))}
    try:
        roots.add(Path(project).resolve())
    except OSError:
        pass
    for anc in path.parents:
        if any(_e103_inside(anc, r) and anc != r for r in roots) and anc.is_symlink():
            raise ValueError('Destino do pacote passa por link simbolico dentro do projeto: ' + str(anc))


def _e103_write_replace(path, body):
    \"\"\"Write to a new file in the destination folder and rename it over the destination:
    a link at the destination is replaced by the file and its target is not touched.\"\"\"
    import secrets as _secrets
    tmp = path.parent / ('.' + path.name + '.' + _secrets.token_hex(6) + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o666)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(body)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
"""
assert s.count(a) == 1
s = s.replace(a, b)
open(p, "w", encoding="utf-8").write(s)
print("P-E103 aplicado em", p)
