# regex_parser: parsing structured string using regex.
# Written by Yutaka OIWA (AIST). (c) 2018 AIST.
# Retain the above copyright notice for reuse. No warranty.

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
# regex_parser by Yutaka OIWA (AIST). (c) 2018 AIST.
# Retain the above copyright notice for reuse. No warranty.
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
                simple = False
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
##== COPY ABOVE for embedded-use

# Usage examples and test cases

if __name__ == "__main__":
    _REGEXP_PARSER_DEBUG = True

    def check(s, t):
        if s == t:
            print("=== result {!r}".format(s))
            return True
        else:
            print("*** expected {!r}, result {!r}".format(t, s))
            return False
    def check_fail(f, v):
        try:
            f(v)
            print("*** expected failure, not failed ({})".format((f, v)))
            return False
        except ParseError:
            print("=== result: failed as expected")
            return True

    # Substrings bound to named patterns are passed as keyword arguments.
    @tokenparser(r'(?P<s>\d+)-(?P<t>\d+)')
    def integer_pair(s, t):
        return int(s), int(t)
  
    assert(check( integer_pair('123-456')             ,  (123, 456) ))

    # For very simple patterns, unnamed patterns can be used.
    @tokenparser(r'(\w+)(-)(\w+)')
    def string_pair_sep(*l):
        return l

    assert(check( string_pair_sep('abc-def')          ,  ('abc', '-', 'def') ))

    # Variables not bound by optional patterns receive None's.
    @tokenparser(r'(?P<s>\w+)(\s+(?P<t>\w+))?')
    def one_or_two_str(s, t):
        return s, t

    assert(check( one_or_two_str('abc')               ,  ("abc", None) ))
    assert(check( one_or_two_str('abc def')           ,  ("abc", "def") ))

    # Subpatterns can be included by formatting string-style quotation.
    # Translated values for subpatterns are passed as named argument.
    # Note that original braces in regexp must be doubled in this case.
    @tokenparser(r'{i}/{s}', i=integer_pair, s=one_or_two_str)
    def combined(i, s):
        return [i, s]

    assert(check( combined('123-456/abc def')         ,  [(123, 456), ("abc", "def")] ))

    @tokenparser(r'({i}|{s})', i=integer_pair, s=one_or_two_str)
    def choice(i, s):
        return i or s

    assert(check( choice('123-456')                   ,  (123, 456) ))
    assert(check( choice('abc')                       ,  ("abc", None) ))

    # Repeated matching can be done by .repeated method.
    # sep is a capture-less regexp matching with the separators.
    intpairs = integer_pair.repeated(sep=r'\s+')
    assert(check( intpairs("123-456  789-123   456-789")  ,  [(123, 456), (789, 123), (456, 789)] ))

    assert(check_fail(intpairs,("") ))

    # Repeat count can be specified by '+', '*', int, (int,) or (int, int).
    assert(check( integer_pair.repeated(nargs='*')("") , [] ))
    assert(check( integer_pair.repeated(nargs='?')("") , [] ))
    assert(check( integer_pair.repeated(nargs='?')("123-456")  , [(123, 456)] ))

    # Repeated matching can also be included inside other parsers.
    @tokenparser(r'(?P<tag>\w+):\s*{pairs}', pairs=intpairs)
    def tagged_intpairs(tag, pairs):
        return {tag: pairs}

    assert(check( tagged_intpairs("abc: 123-456  789-123") , {"abc": [(123, 456), (789, 123)]} ))

    # Repeated matching can also be repeated, if you want.
    intpairslist = intpairs.repeated(sep=r'\s*/\s*')
    assert(check( intpairslist("123-456  789-123 / 456-789"), [[(123, 456), (789, 123)], [(456, 789)]] ))

    # Corner-case tests
    
    # eager tokenization does not work with some cases.
    ei = tokenparser(r'(aaa?)')(str)
    eis = ei.repeated(nargs='*')

    assert(check( eis("aaaaaaa")                      , ["aaa", "aa", "aa"] ))
    assert(check( eis("aaaaaa")                       , ["aaa", "aaa"] ))
    assert(check( eis("aaaaa")                        , ["aaa", "aa"] ))
    assert(check( eis("aaaa")                         , ["aa", "aa"] ))
    assert(check( eis("aaa")                          , ["aaa"] ))
    assert(check( eis("aa")                           , ["aa"] ))
    assert(check_fail( eis,("a") ))
    assert(check( eis("")                             , [] ))

##cut below: numeric-nargs
    assert(check_fail( ei.repeated(nargs=7), ("aaaaaaaaaaaa") ))
    assert(check( ei.repeated(nargs=6)("aaaaaaaaaaaa")    , ["aa", "aa", "aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=5)("aaaaaaaaaaaa")    , ["aaa", "aaa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=4)("aaaaaaaaaaaa")    , ["aaa", "aaa", "aaa", "aaa"] ))
    assert(check_fail( ei.repeated(nargs=3),("aaaaaaaaaaaa") ))

    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaa aaaaaaa")  , ["aaa", "aa", "aaa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaaa aaaaaa")  , ["aaa", "aaa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaaaa aaaaa")  , ["aaa", "aa", "aa", "aaa", "aa"] ))

    assert(check( ei.repeated(nargs=(4,5))("aaaaaaaa")    , ["aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=(2,4))("aaaaaaaa")    , ["aaa", "aaa", "aa"] ))

    assert(check_fail( ei.repeated(nargs=(5,)), ("aaaaaaaa") ))
    assert(check( ei.repeated(nargs=(4,))("aaaaaaaa")     , ["aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=(3,))("aaaaaaaa")     , ["aaa", "aaa", "aa"] ))
    assert(check( ei.repeated(nargs=(2,))("aaaaaaaa")     , ["aaa", "aaa", "aa"] ))
    assert(check( ei.repeated(nargs=(1,))("aaaaaaaa")     , ["aaa", "aaa", "aa"] ))
    assert(check( ei.repeated(nargs=(0,))("aaaaaaaa")     , ["aaa", "aaa", "aa"] ))
##cut above: numeric-nargs

    # same with non-eager regexp
    ei = tokenparser(r'(aaa??)')(str)
    eis = ei.repeated(nargs='*')

    assert(check( eis("aaaaaaa")                      , ["aa", "aa", "aaa"] ))
    assert(check( eis("aaaaaa")                       , ["aa", "aa", "aa"] ))
    assert(check( eis("aaaaa")                        , ["aa", "aaa"] ))
    assert(check( eis("aaaa")                         , ["aa", "aa"] ))
    assert(check( eis("aaa")                          , ["aaa"] ))
    assert(check( eis("aa")                           , ["aa"] ))
    assert(check_fail( eis,("a") ))
    assert(check( eis("")                             , [] ))

##cut below: numeric-nargs
    assert(check_fail( ei.repeated(nargs=7), ("aaaaaaaaaaaa") ))
    assert(check( ei.repeated(nargs=6)("aaaaaaaaaaaa")    , ["aa", "aa", "aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=5)("aaaaaaaaaaaa")    , ["aa", "aa", "aa", "aaa", "aaa"] ))
    assert(check( ei.repeated(nargs=4)("aaaaaaaaaaaa")    , ["aaa", "aaa", "aaa", "aaa"] ))
    assert(check_fail( ei.repeated(nargs=3),("aaaaaaaaaaaa") ))

    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaa aaaaaaa")  , ["aa", "aaa", "aa", "aa", "aaa"] ))
    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaaa aaaaaa")  , ["aa", "aa", "aa", "aaa", "aaa"] ))
    assert(check( ei.repeated(nargs=5, sep=' ?')("aaaaaaa aaaaa")  , ["aa", "aa", "aaa", "aa", "aaa"] ))

    assert(check( ei.repeated(nargs=(4,5))("aaaaaaaa")    , ["aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=(2,4))("aaaaaaaa")    , ["aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=(2,3))("aaaaaaaa")    , ["aa", "aaa", "aaa"] ))

    assert(check_fail( ei.repeated(nargs=(5,)), ("aaaaaaaa") ))
    assert(check( ei.repeated(nargs=(4,))("aaaaaaaa")     , ["aa", "aa", "aa", "aa"] ))
    assert(check( ei.repeated(nargs=(3,))("aaaaaaaa")     , ["aa", "aa", "aa", "aa"] ))
##cut above: numeric-nargs

    s = "x-s-a-b-c-b-q-b-c-b-a-b-c-r-a-e"
    # "x -s-a-b-c -b-q -b-c -b-a-b-c -r-a-e"
    # "x -s-a-b -c-b -q-b-c-b -a-b -c-r-a-e"

    r0 = tokenparser(r'(?P<s>x|-s-a-b(-c)?|-b-q|-c-b|-q-b-c-b|-b-c|-b-a-b-c|-a-b|-c-r-a-e|-r-a-e)')\
         (lambda s: s)
    r1 = tokenparser(r'(?P<s>x|-s-a-b(-c)?|-b-q|-c-b|-q-b-c-b|-b-c|-b-a-b-c|-a-b|-c-r-a-e)')\
         (lambda s: s)

    assert(check( r0.repeated()(s) , "x -s-a-b-c -b-q -b-c -b-a-b-c -r-a-e".split() ))
    assert(check( r1.repeated()(s) , "x -s-a-b -c-b -q-b-c-b -a-b -c-r-a-e".split() ))
    
    print("That's all, OK!")
