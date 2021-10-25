# regex_parser: parsing structured string using regex.
# (c) 2018 National Institute of Advanced Industrial Science and Technology.
# A part of make-password [AIST program registration #H30PRO-2263].
# Retain the above copyright notices for reuse. No warranty.
#
# Written by Yutaka OIWA <y.oiwa@aist.go.jp>.

"""Function wrapper to implement regexp-based string parsing.

This is a micro-library to extract information from a short string
with some structures.  The library assists parsing of structured data
by supporting sub-string extraction, sub-patterns, optional and
repeated patterns.

Its parsing ability is limited to regular languages (not context-free
languages like YACC etc; in short, no recursion is possible), but the
code is very compact.  It is also more flexible than usual
lexer-parser combination when same characters behave differently in
several contexts.

"""

# Limitations:
#
#   - Do not use capture pattern references in patterns:
#     ((?P=), (?(id/name)|), \number are forbidden.
#     Group id and names are renamed internally.
#
#   - Pattern matching is always done with full string.  No ^ or $ is
#     required.
#     When substring match is really needed, put '.*' around.

__all__ = ('tokenparser', 'ParseError')

##== COPY BELOW for embedded-use
# regex_parser. (c) 2018 AIST [a part of reg #H30PRO-2263].
# Retain the above copyright notice for reuse. No warranty.
# Written by Yutaka OIWA <y.oiwa@aist.go.jp>.
import re, functools, inspect
global _REGEXP_PARSER_DEBUG
_REGEXP_PARSER_ARGTEST=True
_REGEXP_PARSER_DEBUG=False

class ParseError(Exception): pass
class _ParserInternalError(Exception): pass
class _FastScanFailure(Exception): pass

def _remove_named_refs(s, quoted=False):
    l = re.split(r'(\\.|\[\^?\]?(?:[^\]\\]|\\.)*\])', s)
    l = [re.sub(r'\(\?P<[^>]+>', '(?:', s) if n % 2 == 0 else s for n, s in enumerate(l)]
    l = "".join(l)
    if quoted: l = "(?:" + l + ")"
    return l

def tokenparser(rex, **kwargs):
    "wraps a string-to-value function to create a regexp parser."
    trans, subrex = {}, {}
    if kwargs:
        for kwd, var in kwargs.items():
            if type(var) == str:
                subrex[kwd] = var
            else:
                trans[kwd] = var
                subrex[kwd] = "(?P<{}>{})".format(kwd, _remove_named_refs(var._tokenparser_regexp))
        try:
            rex = rex.format_map(subrex)
        except KeyError as e:
            raise TypeError("required keyword argument {} (referenced from parser pattern) not given".format(e.args[0]))
    robj = re.compile(rex)
    if _REGEXP_PARSER_ARGTEST:
        for a in trans:
            if a not in robj.groupindex:
                raise TypeError("keyword argument {} not referenced in pattern".format(a))
    def to_wrap(f):
        if _REGEXP_PARSER_ARGTEST:
            try:
                if robj.groupindex: inspect.signature(f).bind(**robj.groupindex) # raises TypeError
                else:               inspect.signature(f).bind(*([None] * robj.groups))
            except ValueError:
                pass # builtin func/type passed?
        @functools.wraps(f)
        def wrapper(s):
            if s == None: return None
            mo = robj.fullmatch(s)
            if not mo: raise ParseError(f.__name__, s)
            g = mo.groupdict()
            if g:
                for kwd, ff in trans.items(): g[kwd] = ff(g[kwd])
                return f(**g)
            else:
                return f(*mo.groups())    
        wrapper._tokenparser_regexp = rex
        wrapper.repeated = repeated(wrapper)
        return wrapper

    # Make a parser for repeated elements, encoding them to list.
    def repeated(f):
        "return a regexp parser for repeation."
        def _irange(p):
            return (('*' if p[0] == 0 else '+' if p[0] == 1 else ("{%d,}" % p[0])) if p[1] == ''\
                    else '?' if p == (0, 1) else ("{%d,%d}" % p))

        def repeated_wrapper(sep='', name=None, nargs='+'):
            if nargs in ('+', (1,), None): simple, empty_ok, mn, mx = True, False, 0, ''
            elif nargs in ('*', (0,)):     simple, empty_ok, mn, mx = True, True, 0, ''
            elif nargs in ('?', (0,1)):    simple, empty_ok, mn, mx = True, True, 0, 0
            else:
                simple, mx, mn, empty_ok = False, False, False, False
                                                                #cut below: numeric-nargs
                if isinstance(nargs, int): nargs = (nargs, nargs)
                if len(nargs) > 2 or not isinstance(nargs[0], int): raise ValueError
                empty_ok, mn = (nargs[0] == 0), (nargs[0] - 1)
                if empty_ok: mn += 1
                if not 0 <= mn: raise ValueError
                if len(nargs) == 1: mx = ''
                else:
                    mx = (nargs[1] - 1)
                    if mx < mn: raise ValueError
                                                                #cut above: numeric-nargs
            if sep != "": sep = "(?:" + sep + ")"
            name = name or (f.__name__ + "_repeated")
            rex_elem = _remove_named_refs(f._tokenparser_regexp, quoted=True)

            if mx == 0: rex1 = "(?P<l>{})(?P<r>)".format(rex_elem, sep, rex_elem)
            else:       rex1 = "(?P<l>{})(?P<r>({}{}){})".format(rex_elem, sep, rex_elem, _irange((mn, mx)))
            if empty_ok: rex1 = "(?:" + rex1 + ")?"
            robj1 = re.compile(rex1)
            robj2 = re.compile("{}(?P<l>{})".format(sep, rex_elem))
            robj2s = re.compile("{}(?P<l>{})(?P<r>({}{})*)".format(sep, rex_elem, sep, rex_elem))

            def fast_iter(s):
                mo = robj1.fullmatch(s)
                if not mo: raise ParseError(name, s)
                if s == "": return
                yield mo.group('l')
                pos = mo.start('r')
                for mo in robj2.finditer(s, pos=pos):
                    if not (mo.start(0) == pos):
                        raise _FastScanFailure("scan skipped some character")
                    yield(mo.group('l'))
                    pos = mo.end(0)
                if pos != len(s):
                    raise _FastScanFailure("character remaining after fast scan")
            def slow_iter_infty(s):
                mo = robj1.fullmatch(s)
                while True:
                    yield mo.group('l')
                    s = mo.group('r')
                    if s == "": break
                    mo = robj2s.fullmatch(s)
            def repeated_parser_simple(s):
                if s == None: return None
                try: l = list(fast_iter(s)) # fast_iter may fail: do not call wrapper here
                except _FastScanFailure as e:
                    if _REGEXP_PARSER_DEBUG: print("Fast scan failed: fallback to slow method: " + str(e))
                    l = list(slow_iter_infty(s))
                return [f(e) for e in l]

            ##cut below: if numeric-nargs is not used
            re_cache = {}
            def slow_iter_bounded_sub(m,n):
                if m == n == 0:
                    def iter0(s):
                        if s != "": raise _ParserInternalError("iter0 internal")
                    return iter0
                if n == 1 and (m == 0 or m == 1):
                    r = re.compile("{}(?P<l>{}){}".format(sep, rex_elem, ("?", "")[m]))
                    def iter1(s):
                        mo = re.fullmatch(r, s)
                        if mo.group('l'): yield mo.group('l')
                        elif m == 1:      raise _ParserInternalError("iter1 internal")
                    return iter1
                half_n = 1 << ((n-1).bit_length() - 1)
                if (1 <= m < n): pt = ('', (m, m), (0, n-m))
                elif (n == m): pt = ('', (half_n, half_n), (n - half_n, n - half_n))
                elif (m == 0):
                    if n == half_n * 2 - 1: pt = ('?', (half_n, half_n), (0, n - half_n))
                    elif n == half_n * 2:   pt = ('', (0, n-1), (0, 1))
                    else:                   pt = ('|', (half_n, n), (0, half_n - 1))
                if pt in re_cache: rrr = re_cache[pt]
                else:
                    r = sep + rex_elem
                    rr = "(?P<l>({}){}){}(?P<r>({}){})".format(r, _irange(pt[1]), pt[0], r, _irange(pt[2]))
                    rrr = re_cache[pt] = re.compile(rr)
                i1 = slow_iter_bounded_sub(*pt[1])
                i2 = slow_iter_bounded_sub(*pt[2])
                def iter_mn(s):
                    mo = rrr.fullmatch(s)
                    if not mo: raise _FastScanFailure(rrr, s)
                    if mo.group('l') != None:
                        yield from i1(mo.group('l'))
                    else: assert(pt[0] != '')
                    if mo.group('r') != None:
                        yield from i2(mo.group('r'))
                    else: assert(pt[0] == '|' and mo.group('l') != None)
                return iter_mn

            def repeated_parser_bounded(m,n):
                slow_iter_sub = slow_iter_bounded_sub(m, n)
                def slow_iter_mn(s):
                    mo = robj1.fullmatch(s)
                    yield mo.group('l')
                    s = mo.group('r')
                    yield from slow_iter_sub(s)
                def parse(s):
                    if s == None: return None
                    try:
                        l = list(fast_iter(s)) # fast_iter may fail: do not call wrapper here
                        ll = len(l) - 1
                        if (not empty_ok if ll == -1 else not (m <= ll <= n)):
                            raise _FastScanFailure("length mismatch")
                    except _FastScanFailure as e:
                        if _REGEXP_PARSER_DEBUG: print("Fast scan failed: fallback to slow method: " + str(e))
                        l = list(slow_iter_mn(s))
                    return [f(e) for e in l]
                return parse

            def slow_iter_rest(s):
                while s != "":
                    mo = robj2s.fullmatch(s)
                    yield mo.group('l')
                    s = mo.group('r')

            def repeated_parser_halfbounded(m):
                slow_iter_sub = slow_iter_bounded_sub(m, m)
                rex_pt = re.compile(r"(?P<m>({}{}){{{}}})(?P<r>({}{}*))".format(sep, rex_elem, m, sep, rex_elem))
                def slow_iter_m(s):
                    mo = robj1.fullmatch(s)
                    yield mo.group('l')
                    s = mo.group('r')
                    mo = rex_pt.fullmatch(s)
                    yield from slow_iter_sub(mo.group('m'))
                    yield from slow_iter_rest(mo.group('r'))
                def parse(s):
                    if s == None: return None
                    try:
                        l = list(fast_iter(s)) # fast_iter may fail: do not call wrapper here
                        ll = len(l) - 1
                        if (not empty_ok if ll == -1 else not (m <= ll)):
                            raise _FastScanFailure("length mismatch")
                    except _FastScanFailure as e:
                        if _REGEXP_PARSER_DEBUG: print("Fast scan failed: fallback to slow method: " + str(e))
                        l = list(slow_iter_m(s))
                    return [f(e) for e in l]
                return parse
            ##cut above: if numeric-nargs is not used

            if (simple):     repeated_parser = repeated_parser_simple
                                                                #cut below: numeric-nargs
            elif (mx == ''): repeated_parser = repeated_parser_halfbounded(mn)
            elif True:       repeated_parser = repeated_parser_bounded(mn, mx)
                                                                #cut above: numeric-nargs
            else: raise ValueError("numeric nargs support omitted")
            repeated_parser.__name__ = name
            repeated_parser._tokenparser_regexp = rex1
            repeated_parser.repeated = repeated(repeated_parser)
            return repeated_parser
        return repeated_wrapper

    return to_wrap
## end of regex_parser snippet. (c) 2018 AIST.
##== COPY ABOVE for embedded-use

# Usage examples and test cases are put in regexp_parser_tests.py.

if __name__ == "__main__":
    full = False
##cut below: if numeric-nargs is not used
    full = True
##cut above: if numeric-nargs is not used
    import regexp_parser_tests
    regexp_parser_tests.tests(full)
