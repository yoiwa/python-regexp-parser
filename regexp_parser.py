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
    trans, subrex = ({}, {})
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
        wrapper.repeated = _repeated(wrapper)
        return wrapper
    return to_wrap

def _repeated(f):
    # Make a parser for repeated elements, encoding them to list.
    def _repeated(sep='', name=None, empty_ok=False):
        if sep != "": sep = "(?:" + sep + ")"
        name = name or (f.__name__ + "_repeated")
        rex_elem = _remove_named_refs(f._tokenparser_regexp, quoted=True)

        rex1 = "(?P<l>{})(?P<r>({}{})*)".format(rex_elem, sep, rex_elem)
        if empty_ok: rex1 = "(?:" + rex1 + ")?"
        robj1 = re.compile(rex1)
        robj2 = re.compile("{}(?P<l>{})".format(sep, rex_elem))
        robj2s = re.compile("{}(?P<l>{})(?P<r>({}{})*)".format(sep, rex_elem, sep, rex_elem))

        def iter(s):
            mo = robj1.fullmatch(s)
            if not mo: raise ParseError(name, s)
            if s == "": return
            yield mo.group('l')
            pos, end = mo.start('r'), len(s)
            for mo in robj2.finditer(s, pos=pos):
                assert(mo.start(0) == pos)
                yield(mo.group('l'))
                pos = mo.end(0)
            if pos != end:
                raise _ParserInternalError("needs full backtrack")
        def slow_iter(s):
            mo = robj1.fullmatch(s)
            while True:
                yield f(mo.group('l'))
                s = mo.group('r')
                if s == "": break
                mo = robj2s.fullmatch(s)
        def parser(s):
            if s == None: return None
            try: l = list(iter(s))
            except _ParserInternalError:
                #print("Internal Failure: fallback to slow method")
                return list(slow_iter(s))
            return [f(e) for e in l]
        parser.__name__ = name
        parser._tokenparser_regexp = rex1
        return parser
    return _repeated
### == CUT HERE

# Usage:
if __name__ == "__main__":
  def check(s, t): return True if s == t else print("=== expected {!r}, result {!r}".format(s, t)) and False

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
  # Note that braces in regexp must be doubled in this case.
  @tokenparser(r'{i}/{s}', i=integer_pair, s=one_or_two_str)
  def combined(i, s):
      return [i, s]

  assert(check( combined('123-456/abc def')         ,  [(123, 456), ("abc", "def")] ))

  # Repeated matching can be done by .repeated method.
  # sep is a capture-less regexp matching the separators.
  intpairs = integer_pair.repeated(sep=r'\s+')
  assert(check( intpairs("123-456  789-123   456-789")  ,  [(123, 456), (789, 123), (456, 789)] ))

  try: intpairs("")
  except ParseError: pass
  else: assert False
  
  assert(check( integer_pair.repeated(empty_ok=True)("")  , [] ))

  eis = tokenparser(r'(aaa?)')(str).repeated(empty_ok=True)

  # eager tokenization do not work with this case
  assert(check( eis("aaaaaaa")                      , ["aaa", "aa", "aa"] ))
  assert(check( eis("aaaaaa")                       , ["aaa", "aaa"] ))
  assert(check( eis("aaaaa")                        , ["aaa", "aa"] ))
  assert(check( eis("aaaa")                         , ["aa", "aa"] ))
  assert(check( eis("aaa")                          , ["aaa"] ))
  assert(check( eis("")                             , [] ))

  print("That's all, OK!")

# Limitations:
#
#   - Do not use capture pattern references in patterns:
#     ((?P=), (?(id/name)|), \number are forbidden.
#     Group id and names are to be renamed internally.
#
#   - Pettern matching is always done with full string.  No ^ or $ is
#     required (it is natural when parsing a subelement).
#     When needed, use '.*' outside.
