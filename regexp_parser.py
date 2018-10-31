# regex_parser: parsing structured string using regex.
# Written by Yutaka OIWA (AIST). (c) 2018 AIST.
# Retain the above copyright notice for reuse. No warranty.

"""Function wrapper to implement regexp-based string parsing.

This snippet is to structurally extract information from a single
string.
 
It's ability is limited to regular languages (not context-free
languages like YACC etc; in short, no recursion is possible), but is
very compact.  It is also much flexible than usual lexer-parser
combination when same character behaves differently in several
contexts.

Usage examples are at the bottom of this file.

"""

# Limitations:
#
#   - Do not use capture pattern references in patterns:
#     ((?P=), (?(id/name)|), \number are forbidden.
#     Group id and names are renamed internally.
#
#   - Pettern matching is always done with full string.  No ^ or $ is
#     required (it is natural when parsing a subelement).
#     When substring match is really needed, put '.*' around.

__all__ = ('tokenparser', 'ParseError')

## == CUT HERE to embed
# regex_parser by Yutaka OIWA (AIST). (c) 2018 AIST.
# Retain the above copyright notice for reuse. No warranty.
import re, functools, inspect
ARGTEST=True

class ParseError(Exception): pass
class _ParserInternalError(Exception): pass

def _remove_named_refs(s, quoted=False):
    l = re.split(r'(\\.|\[\^?\]?(?:[^\]\\]|\\.)*\])', s)
    l = [re.sub(r'\(\?P<[^>]+>', '(?:', s) if n % 2 == 0 else s for n, s in enumerate(l)]
    l = "".join(l)
    if quoted: l = "(?:" + l + ")"
    return l

def tokenparser(rex, **kwargs):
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
    if ARGTEST:
        for a in trans:
            if a not in robj.groupindex:
                raise TypeError("keyword argument {} not referenced in pattern".format(a))
    def to_wrap(f):
        if ARGTEST:
            try:
                if robj.groupindex:
                    inspect.signature(f).bind(**robj.groupindex) # raises TypeError
                else:
                    inspect.signature(f).bind(*([None] * robj.groups))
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
        def repeated_wrapper(sep='', name=None, empty_ok=False):
            if sep != "": sep = "(?:" + sep + ")"
            name = name or (f.__name__ + "_repeated")
            rex_elem = _remove_named_refs(f._tokenparser_regexp, quoted=True)

            rex1 = "(?P<l>{})(?P<r>({}{})*)".format(rex_elem, sep, rex_elem)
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
                    assert(mo.start(0) == pos)
                    yield(mo.group('l'))
                    pos = mo.end(0)
                if pos != len(s):
                    raise _ParserInternalError("needs full backtrack")
            def slow_iter(s):
                mo = robj1.fullmatch(s)
                while True:
                    yield mo.group('l')
                    s = mo.group('r')
                    if s == "": break
                    mo = robj2s.fullmatch(s)
            def repeated_parser(s):
                if s == None: return None
                try: l = list(fast_iter(s)) # fast_iter may fail: do not call wrapper here
                except _ParserInternalError:
                    #print("Internal Failure: fallback to slow method")
                    l = list(slow_iter(s))
                return [f(e) for e in l]
            repeated_parser.__name__ = name
            repeated_parser._tokenparser_regexp = rex1
            repeated_parser.repeated = repeated(repeated_parser)
            return repeated_parser
        return repeated_wrapper

    return to_wrap

### == CUT HERE

# Usage:
if __name__ == "__main__":
    def check(s, t):
        if s == t:
            print("=== result {!r}".format(s))
            return True
        else:
            print("*** expected {!r}, result {!r}".format(t, s))
            return False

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

    # Variables not bound by optional patterns receive Null's.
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
    # sep is a capture-less regexp matching the separators.
    intpairs = integer_pair.repeated(sep=r'\s+')
    assert(check( intpairs("123-456  789-123   456-789")  ,  [(123, 456), (789, 123), (456, 789)] ))

    try: intpairs("")
    except ParseError: pass
    else: assert False

    intpairslist = intpairs.repeated(sep=r'\s*/\s*')
    assert(check( intpairslist("123-456  789-123 / 456-789"), [[(123, 456), (789, 123)], [(456, 789)]] ))

    assert(check( integer_pair.repeated(empty_ok=True)("")  , [] ))

    # Repeated matching can also be included inside other parsers.
    @tokenparser(r'(?P<tag>\w+):\s*{pairs}', pairs=intpairs)
    def tagged_intpairs(tag, pairs):
        return {tag: pairs}

    assert(check( tagged_intpairs("abc: 123-456  789-123") , {"abc": [(123, 456), (789, 123)]} ))

    eis = tokenparser(r'(aaa?)')(str).repeated(empty_ok=True)

    # eager tokenization do not work with this case
    assert(check( eis("aaaaaaa")                      , ["aaa", "aa", "aa"] ))
    assert(check( eis("aaaaaa")                       , ["aaa", "aaa"] ))
    assert(check( eis("aaaaa")                        , ["aaa", "aa"] ))
    assert(check( eis("aaaa")                         , ["aa", "aa"] ))
    assert(check( eis("aaa")                          , ["aaa"] ))
    assert(check( eis("")                             , [] ))

    print("That's all, OK!")
