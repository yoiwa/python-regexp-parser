# regex_parser_combinators: parsing structured string using regex.
# Written by Yutaka OIWA (AIST). (c) 2018 AIST.
# Retain the above copyright notice for reuse. No warranty.

"""Function wrappers to implement regexp-based string parsers.

This small module is to structurally extract information from a single
string.  It's ability is limited to regular languages (not
context-free languages for YACC and others, no recursion), but is much
compact.  It is also flexible when same character behaves differently
in several contexts.

Usage examples are at the bottom of this file.
"""

__all__ = ('tokenparser', 'ParseError')

import re, functools, inspect
ARGTEST=True

class ParseError(Exception): pass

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
        if ARGTEST: inspect.signature(f).bind(**robj.groupindex) # raises TypeError
        @functools.wraps(f)
        def wrapper(s):
            if s == None: return None
            mo = robj.fullmatch(s)
            if not mo: raise ParseError(f.__name__, s)
            mo = mo.groupdict()
            for kwd, ff in trans.items(): mo[kwd] = ff(mo[kwd])
            return f(**mo)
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
        robj2 = re.compile("{}(?P<l>{})(?P<r>({}{})*)".format(sep, rex_elem, sep, rex_elem))

        def _rest(s, l):
            if s == "": return
            mo = robj2.fullmatch(s)
            l.append(f(mo.group('l')))
            _rest(mo.group('r'), l)
        def _parser(s):
            if s == None: return None
            mo = robj1.fullmatch(s)
            if not mo: raise ParseError(name, s)
            l = mo.group('l')
            if l == None: return []
            l = [f(l)]
            _rest(mo.group('r'), l)
            return l
        _parser.__name__ = name
        _parser._tokenparser_regexp = rex1
        return _parser
    return _repeated

# Usage:
if __name__ == "__main__":
  # Substrings bound to named patterns are passed to keyword arguments.
  @tokenparser(r'(?P<s>\d+)-(?P<t>\d+)')
  def integer_pair(s, t):
      return int(s), int(t)

  assert( integer_pair('123-456')             ==  (123, 456) )

  # Variables not bound by optional patterns receive Null's.
  @tokenparser(r'(?P<s>\w+)(\s+(?P<t>\w+))?')
  def one_or_two_str(s, t):
      return s, t
  
  assert( one_or_two_str('abc')               ==  ("abc", None) )
  assert( one_or_two_str('abc def')           ==  ("abc", "def") )

  
  # Subpatterns can be included by formatting string-style quotation.
  # Note that braces in regexp must be doubled in this case.
  @tokenparser(r'{i}/{s}', i=integer_pair, s=one_or_two_str)
  def combined(i, s):
      return [i, s]

  assert( combined('123-456/abc def')         ==  [(123, 456), ("abc", "def")] )

  # Repeated matching can be done by .repeated method.
  # sep is a capture-less regexp matching the separators.
  intpairs = integer_pair.repeated(sep=r'\s+')
  assert( intpairs("123-456  789-123   456-789")  ==  [(123, 456), (789, 123), (456, 789)] )

  assert( integer_pair.repeated(empty_ok=True)("")  == [] )

  eis = tokenparser(r'(?P<s>aaa?)')(lambda s: s).repeated()

  # eager tokenization do not work with this case
  assert( eis("aaaaaaa")                      == ["aaa", "aa", "aa"] )

  print("That's all!")

# Limitations:
#   - Do not use capture pattern references in patterns --
#     ((?P=), (?(id/name)|), \number are forbidden.
#     Group id and names are to be renamed internally.
