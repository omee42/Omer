"""Minimal S-expression reader/writer for KiCad files, plus symbol-library helpers."""
import re, os

class Sym(str):
    """Bare (unquoted) atom."""

_tok = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')

def parse(text):
    pos, stack, cur = 0, [], None
    root = None
    n = len(text)
    while pos < n:
        m = _tok.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1):
            new = []
            if cur is not None:
                cur.append(new)
                stack.append(cur)
            cur = new
        elif m.group(2):
            if stack:
                cur = stack.pop()
            else:
                root = cur
                cur = None
        elif m.group(3) is not None:
            cur.append(m.group(3).replace('\\"', '"').replace('\\\\', '\\'))
        else:
            cur.append(Sym(m.group(4)))
    return root

def _atom(a):
    if isinstance(a, Sym):
        return str(a)
    if isinstance(a, str):
        return '"' + a.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'
    if isinstance(a, float):
        s = f"{a:.4f}".rstrip('0').rstrip('.')
        return s if s not in ('', '-0') else '0'
    return str(a)

def dump(e, indent=0):
    if not isinstance(e, list):
        return _atom(e)
    if all(not isinstance(x, list) for x in e):
        return '(' + ' '.join(_atom(x) for x in e) + ')'
    pad = '  ' * (indent + 1)
    out = '(' + _atom(e[0])
    i = 1
    while i < len(e) and not isinstance(e[i], list):
        out += ' ' + _atom(e[i]); i += 1
    for x in e[i:]:
        out += '\n' + pad + dump(x, indent + 1)
    out += '\n' + '  ' * indent + ')'
    return out

def find(e, key):
    return [x for x in e if isinstance(x, list) and x and x[0] == key]

def first(e, key):
    r = find(e, key)
    return r[0] if r else None

SYMDIR = '/usr/share/kicad/symbols'
LOCALDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kicad')     # project library: bldc_surucu.kicad_sym
_libcache = {}

def _lib(lib):
    if lib not in _libcache:
        local = os.path.join(LOCALDIR, lib + '.kicad_sym')
        with open(local if os.path.exists(local) else os.path.join(SYMDIR, lib + '.kicad_sym')) as f:
            root = parse(f.read())
        _libcache[lib] = {s[1]: s for s in find(root, 'symbol')}
    return _libcache[lib]

def load_symbol(libid):
    """Return a flattened (no 'extends') symbol definition named 'Lib:Name'."""
    import copy
    lib, name = libid.split(':')
    syms = _lib(lib)
    s = copy.deepcopy(syms[name])
    ext = first(s, 'extends')
    if ext:
        parent = copy.deepcopy(syms[ext[1]])
        pname = ext[1]
        props = {p[1]: p for p in find(s, 'property')}
        out = [Sym('symbol'), libid]
        for x in parent[2:]:
            if isinstance(x, list) and x[0] == 'property':
                out.append(props.pop(x[1], x))
            elif isinstance(x, list) and x[0] == 'symbol':
                x[1] = name + x[1][len(pname):]
                out.append(x)
            else:
                out.append(x)
        for p in props.values():
            out.append(p)
        s = out
    else:
        s[1] = libid
    return s

def symbol_pins(symdef):
    """List of dict(number,name,x,y,angle,length,unit) for a flattened symbol."""
    pins = []
    for u in find(symdef, 'symbol'):
        unit = int(u[1].rsplit('_', 2)[-2])
        for p in find(u, 'pin'):
            at = first(p, 'at')
            pins.append(dict(number=first(p, 'number')[1], name=first(p, 'name')[1],
                             x=float(at[1]), y=float(at[2]), angle=float(at[3]) if len(at) > 3 else 0.0,
                             length=float(first(p, 'length')[1]), unit=unit, etype=str(p[1])))
    return pins
