import math
import re

NAME = r'[A-Za-z_:][A-Za-z0-9_:]*'
LABEL = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
REAL = re.compile(r'([+-]?)(?:([0-9]+)(?:\.([0-9]*))?|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?\Z')
INF = re.compile(r'([+-]?)(?:[Ii][Nn][Ff]|[Ii][Nn][Ff][Ii][Nn][Ii][Tt][Yy])\Z')
NAN = re.compile(r'[Nn][Aa][Nn]\Z')
SUFFIX = {'counter': ('_total', '_created'), 'summary': ('', '_count', '_sum', '_created'), 'histogram': ('_bucket', '_sum', '_count', '_created'), 'gaugehistogram': ('_bucket', '_gsum', '_gcount'), 'info': ('_info',), 'gauge': ('',), 'stateset': ('',), 'unknown': ('',)}
ALL_SUFFIX = ('', '_total', '_created', '_info', '_count', '_sum', '_bucket', '_gcount', '_gsum')

class Failure(Exception):
    def __init__(self, reason, line=None):
        self.reason, self.line = reason, line


def number(token):
    m = REAL.fullmatch(token)
    if m:
        try:
            if not math.isfinite(float(token)):
                return None
        except ValueError:
            return None
        whole, frac = m.group(2) or '', m.group(3) if m.group(2) is not None else m.group(4)
        frac = frac or ''
        digits = (whole + frac).lstrip('0')
        if not digits:
            return (0, 0, '')
        exp = m.group(5) or '0'
        neg = exp.startswith('-')
        exp = exp.lstrip('+-')
        e = 0
        for i in range(0, len(exp), 1000):
            part = exp[i:i + 1000]
            e = e * 10 ** len(part) + int(part)
        if neg:
            e = -e
        return (-1 if m.group(1) == '-' else 1, e + len(digits) - len(frac) - 1, digits.rstrip('0'))
    m = INF.fullmatch(token)
    if m:
        return ('-inf' if m.group(1) == '-' else 'inf', 0, '')
    if NAN.fullmatch(token):
        return ('nan', 0, '')
    return None

ZERO = (0, 0, '')
ONE = (1, 0, '1')
PINF = ('inf', 0, '')

def compare(a, b):
    def rank(x):
        return {'-inf': -2, 'inf': 2}.get(x[0], x[0])
    ar, br = rank(a), rank(b)
    if ar != br:
        return (ar > br) - (ar < br)
    if ar in (-2, 0, 2):
        return 0
    if a[1] != b[1]:
        result = (a[1] > b[1]) - (a[1] < b[1])
    else:
        result = (a[2] > b[2]) - (a[2] < b[2])
    return result * ar

def finite(n):
    return isinstance(n[0], int)

def nonnegative(n):
    return n[0] != 'nan' and compare(n, ZERO) >= 0

def integer(n):
    return finite(n) and (n[0] == 0 or n[1] >= len(n[2]) - 1)

def unescape(text):
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in '"\n\r':
            raise ValueError()
        if c == '\\':
            i += 1
            if i == len(text):
                raise ValueError()
            c = text[i]
            out.append({'n': '\n', '"': '"', '\\': '\\'}.get(c, '\\' + c))
        else:
            out.append(c)
        i += 1
    return ''.join(out)

def labels(text, pos, error):
    if pos >= len(text) or text[pos] != '{':
        raise Failure(error)
    pos += 1
    result = {}
    if pos < len(text) and text[pos] == '}':
        return result, pos + 1
    while True:
        m = LABEL.match(text, pos)
        if not m or text[m.end():m.end()+2] != '="':
            raise Failure(error)
        key = m.group()
        pos = m.end() + 2
        start = pos
        while pos < len(text):
            if text[pos] == '\\':
                pos += 2
            elif text[pos] == '"':
                break
            else:
                pos += 1
        if pos >= len(text):
            raise Failure(error)
        try:
            value = unescape(text[start:pos])
        except ValueError:
            raise Failure(error)
        if key in result:
            raise Failure('duplicate-label')
        result[key] = value
        pos += 1
        if pos < len(text) and text[pos] == '}':
            return result, pos + 1
        if pos >= len(text) or text[pos] != ',':
            raise Failure(error)
        pos += 1

def sample(line):
    m = re.match(NAME, line)
    if not m:
        raise Failure('bad-sample')
    name, pos = m.group(), m.end()
    labs = {}
    if pos < len(line) and line[pos] == '{':
        labs, pos = labels(line, pos, 'bad-labels')
    if pos >= len(line) or line[pos] != ' ':
        raise Failure('bad-sample')
    rest = line[pos+1:]
    main, sep, ex = rest.partition(' # ')
    pieces = main.split(' ')
    if len(pieces) not in (1, 2) or not pieces[0]:
        raise Failure('bad-sample')
    val = number(pieces[0])
    ts = number(pieces[1]) if len(pieces) == 2 else None
    if val is None or (len(pieces) == 2 and (ts is None or not finite(ts))):
        raise Failure('bad-sample')
    exemplar = None
    if sep:
        elabs, end = labels(ex, 0, 'bad-exemplar')
        if end >= len(ex) or ex[end] != ' ':
            raise Failure('bad-exemplar')
        parts = ex[end+1:].split(' ')
        if len(parts) not in (1, 2):
            raise Failure('bad-exemplar')
        ev = number(parts[0])
        et = number(parts[1]) if len(parts) == 2 else None
        if ev is None or (len(parts) == 2 and (et is None or not finite(et))):
            raise Failure('bad-exemplar')
        exemplar = (elabs, ev)
    return name, labs, val, ts, exemplar

class Family:
    def __init__(self, name, line, metadata):
        self.name, self.line, self.metadata = name, line, metadata
        self.mtype = 'unknown'
        self.fields = {}
        self.started = False
        self.checked = False
        self.points = {}
        self.counters = {}
        self.quantiles = set()
        self.samples = set()
        self.timestamps = {}

class Validator:
    def __init__(self):
        self.family = None
        self.closed = set()
        self.owners = set()

    def check_family(self):
        f = self.family
        if f.checked:
            return
        unit, line = f.fields.get('UNIT', ('', 0))
        if unit:
            if f.mtype in ('info', 'stateset'):
                raise Failure('unit-forbidden', line)
            if not f.name.endswith('_' + unit) or len(f.name) <= len(unit) + 1:
                raise Failure('unit-suffix-mismatch', line)
        names = {f.name + s for s in SUFFIX[f.mtype]}
        if self.owners.intersection(names):
            raise Failure('sample-name-clash', f.line)
        self.owners.update(names)
        f.checked = True

    def close(self):
        f = self.family
        if f is None:
            return
        self.check_family()
        for p in f.counters.values():
            if not p.get('total'):
                raise Failure('counter-missing-total', p['line'])
        for p in f.points.values():
            line = p['line']
            if not p.get('inf'):
                raise Failure('histogram-missing-inf-bucket', line)
            gauge = f.mtype == 'gaugehistogram'
            s, c = ('_gsum', '_gcount') if gauge else ('_sum', '_count')
            prefix = 'gaugehistogram' if gauge else 'histogram'
            if s in p and c not in p:
                raise Failure(prefix + ('-gsum-without-gcount' if gauge else '-sum-without-count'), line)
            if c in p and s not in p:
                raise Failure(prefix + ('-gcount-without-gsum' if gauge else '-count-without-sum'), line)
            if not gauge and p.get('negative') and s in p:
                raise Failure('histogram-sum-with-negative-le', line)
            if gauge and s in p and compare(p[s], ZERO) < 0 and not p.get('negative'):
                raise Failure('gaugehistogram-negative-gsum-without-negative-le', line)
            if c in p and compare(p[c], p['value']) != 0:
                raise Failure(prefix + ('-gcount-mismatch' if gauge else '-count-mismatch'), line)
        self.closed.add(f.name)
        self.family = None

    def metadata(self, line, n):
        kind = line.split(' ', 2)[1] if ' ' in line else ''
        if kind not in ('TYPE', 'UNIT', 'HELP'):
            raise Failure('bad-comment', n)
        parts = line.split(' ', 3) if kind == 'HELP' else line.split(' ')
        if len(parts) != 4 or not re.fullmatch(NAME, parts[2]):
            raise Failure('bad-metadata', n)
        name, value = parts[2:]
        if kind == 'TYPE' and value not in SUFFIX or kind == 'UNIT' and not re.fullmatch(r'[A-Za-z0-9_:]*', value):
            raise Failure('bad-metadata', n)
        if kind == 'HELP':
            try:
                unescape(value)
            except ValueError:
                raise Failure('bad-metadata', n)
        f = self.family
        if f is None or f.name != name:
            self.close()
            if name in self.closed:
                raise Failure('duplicate-family', n)
            self.family = f = Family(name, n, True)
        if f.started:
            raise Failure('metadata-after-samples', n)
        if kind in f.fields:
            raise Failure('duplicate-metadata', n)
        f.fields[kind] = (value, n)
        if kind == 'TYPE':
            f.mtype = value

    def check_timestamp(self, f, metric_key, ts, n):
        if metric_key in f.timestamps:
            prev = f.timestamps[metric_key]
            if (prev is None) != (ts is None):
                raise Failure('mixed-timestamps', n)
            if ts is not None and compare(ts, prev) < 0:
                raise Failure('out-of-order-timestamp', n)
        f.timestamps[metric_key] = ts

    def add(self, line, n):
        try:
            name, labs, val, ts, ex = sample(line)
        except Failure as e:
            e.line = n
            raise
        f = self.family
        if f is None or name not in {f.name + s for s in SUFFIX[f.mtype]}:
            if f and f.metadata and name in {f.name + s for s in ALL_SUFFIX}:
                raise Failure('invalid-sample-suffix', n)
            self.close()
            if name in self.closed:
                raise Failure('duplicate-family', n)
            self.family = f = Family(name, n, False)
        self.check_family()
        f.started = True
        suffix = name[len(f.name):]
        if ex:
            if not (f.mtype == 'counter' and suffix == '_total' or f.mtype in ('histogram', 'gaugehistogram') and suffix == '_bucket'):
                raise Failure('exemplar-not-allowed', n)
            if sum(len(k) + len(v) for k, v in ex[0].items()) > 128:
                raise Failure('exemplar-too-long', n)
        typ = f.mtype
        full_labs = tuple(sorted(labs.items()))
        if typ == 'counter':
            if suffix == '_total' and not nonnegative(val):
                raise Failure('bad-counter-value', n)
            if suffix == '_created' and not finite(val):
                raise Failure('bad-created-value', n)
            self.check_timestamp(f, full_labs, ts, n)
            sample_key = (full_labs, suffix, ts)
            if sample_key in f.samples:
                raise Failure('duplicate-sample', n)
            f.samples.add(sample_key)
            p = f.counters.setdefault((full_labs, ts), {'line': n})
            if suffix == '_total':
                p['total'] = True
        elif typ == 'info':
            if val != ONE:
                raise Failure('bad-info-value', n)
            self.check_timestamp(f, full_labs, ts, n)
            sample_key = (full_labs, suffix, ts)
            if sample_key in f.samples:
                raise Failure('duplicate-sample', n)
            f.samples.add(sample_key)
        elif typ == 'stateset':
            if f.name not in labs:
                raise Failure('missing-stateset-label', n)
            if val not in (ZERO, ONE):
                raise Failure('bad-stateset-value', n)
            metric_key = tuple(sorted((k, v) for k, v in labs.items() if k != f.name))
            self.check_timestamp(f, metric_key, ts, n)
            sample_key = (full_labs, suffix, ts)
            if sample_key in f.samples:
                raise Failure('duplicate-sample', n)
            f.samples.add(sample_key)
        elif typ == 'summary':
            if suffix:
                if 'quantile' in labs:
                    raise Failure('forbidden-quantile-label', n)
                if suffix == '_created' and not finite(val):
                    raise Failure('bad-created-value', n)
                if suffix == '_count' and (not integer(val) or not nonnegative(val)) or suffix == '_sum' and not nonnegative(val):
                    raise Failure('bad-summary-value', n)
                self.check_timestamp(f, full_labs, ts, n)
                sample_key = (full_labs, suffix, ts)
                if sample_key in f.samples:
                    raise Failure('duplicate-sample', n)
                f.samples.add(sample_key)
            else:
                if 'quantile' not in labs:
                    raise Failure('missing-quantile-label', n)
                q = number(labs['quantile'])
                if q is None or not finite(q) or compare(q, ZERO) < 0 or compare(q, ONE) > 0:
                    raise Failure('bad-quantile-label', n)
                if val[0] != 'nan' and not nonnegative(val):
                    raise Failure('bad-summary-value', n)
                metric_key = tuple(sorted((k, v) for k, v in labs.items() if k != 'quantile'))
                self.check_timestamp(f, metric_key, ts, n)
                key = (metric_key, ts, q)
                if key in f.quantiles:
                    raise Failure('duplicate-quantile', n)
                f.quantiles.add(key)
        elif typ in ('histogram', 'gaugehistogram'):
            if suffix == '_bucket':
                if 'le' not in labs:
                    raise Failure('missing-le-label', n)
                le = PINF if labs['le'] == '+Inf' else number(labs['le'])
                if le is None or (le != PINF and not finite(le)) or (le == PINF and labs['le'] != '+Inf'):
                    raise Failure('bad-le-label', n)
                if not integer(val) or not nonnegative(val):
                    raise Failure('bad-histogram-value', n)
                if ex and (not finite(ex[1]) or compare(ex[1], le) > 0):
                    raise Failure('exemplar-value-out-of-range', n)
            else:
                if 'le' in labs:
                    raise Failure('forbidden-le-label', n)
                if suffix == '_created' and not finite(val):
                    raise Failure('bad-created-value', n)
                if suffix in ('_count', '_gcount') and (not integer(val) or not nonnegative(val)) or suffix == '_sum' and not nonnegative(val) or suffix == '_gsum' and val[0] == 'nan':
                    raise Failure('bad-histogram-value', n)
            metric_key = tuple(sorted((k, v) for k, v in labs.items() if k != 'le'))
            self.check_timestamp(f, metric_key, ts, n)
            key = (metric_key, ts)
            p = f.points.setdefault(key, {'line': n})
            if suffix == '_bucket':
                if 'le' in p:
                    cmp = compare(le, p['le'])
                    if cmp == 0:
                        raise Failure('histogram-duplicate-le', n)
                    if cmp < 0:
                        raise Failure('histogram-unsorted-le', n)
                    if compare(val, p['value']) < 0:
                        raise Failure('histogram-non-cumulative-bucket', n)
                p.update(le=le, value=val, inf=le == PINF, negative=p.get('negative', False) or compare(le, ZERO) < 0)
            else:
                if suffix in p:
                    raise Failure('duplicate-sample', n)
                p[suffix] = val
        else:
            self.check_timestamp(f, full_labs, ts, n)
            sample_key = (full_labs, suffix, ts)
            if sample_key in f.samples:
                raise Failure('duplicate-sample', n)
            f.samples.add(sample_key)

def validate(raw):
    try:
        if not raw:
            raise Failure('empty-file')
        if raw.startswith(b'\xef\xbb\xbf'):
            raise Failure('utf8-bom')
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            raise Failure('not-utf8')
        if '\r' in text:
            raise Failure('cr-not-allowed')
        if text.endswith('\n'):
            text = text[:-1]
        lines = text.split('\n')
        v = Validator()
        seen = False
        for n, line in enumerate(lines, 1):
            if not line.strip(' \t'):
                raise Failure('blank-line', n)
            if line == '# EOF':
                if n < len(lines):
                    raise Failure('trailing-after-eof', n + 1)
                seen = True
                break
            if line.startswith('#'):
                v.metadata(line, n)
            else:
                v.add(line, n)
        if not seen:
            raise Failure('missing-eof')
        v.close()
        return None
    except Failure as e:
        return ('line %d: ' % e.line if e.line is not None else '') + e.reason
