# REGEX_PARSER: micro-library for parsing structured string using regular expressions.

# Overview

This is a micro-library to extract information from a short string
with some structures.  The library assists parsing of structured data
by supporting sub-string extraction, sub-patterns, optional and
repeated patterns.

Its parsing ability is limited to regular languages (not context-free
languages like YACC etc; in short, no recursion is possible), but the
code is very compact.  It is also more flexible than usual
lexer-parser combination when same characters behave differently in
several contexts.

# Usage

## Using from your programs

The micro-library currently provides four variants of implementations.

The files `regexp_parser.py` and `regexp_parser_simple.py` are
provided as usual, importable python modules.

Files `regexp_parser.snippet` and `regexp_parser_simple.snippet` can be
copy-pasted in verbatim into your python code.  It is especially
useful for a script needed to be a single file.  Please retain
copyright phrases at the beginning of these snippets when used.

The `simple` variants have dropped a less-frequently-used feature to
make its code size almost halved.
(It might be especially useful for copy-paste usages.)
Sizes of these variants are approximately as follows:

| variant | import library (`.py`) | include snippet (`.snippet`) |
|---------|-----------------------:|-----------------------------:|
| normal  |              420 lines |                    230 lines |
| simple  |              280 lines |                    120 lines |

## Programming interface

### Basic usage

To use this micro library,
 1. write a regexp capturing the required part from given strings,
 2. write a function which interprets (converts) the string into some data,
 3. then wrap the function with a regexp and `@tokenparser` decorator,
    to make a "parser function".

The regexp is expected to make one or more named captures (in usual
cases) from a given string.  Each captured substring is passed to the
function with a corresponding argument name.  The generated parser
function, as a whole, will receive a single string, extracts subparts
from it, and pass it to the interpreting function.  If the received
string does not match the given regular grammar, a `ParseError`
exception is raised.

For example, the following will parse strings like `123-456` into
integer pairs (e.g. `(123, 456)`).

``` python
@tokenparser(r'(?P<s>\d+)-(?P<t>\d+)')
def integer_pair(s, t):
    return int(s), int(t)

# integer_pair("123-456") == (123, 456)
# integer_pair("abc-def") => Fail
```

For very simple cases, unnamed patterns can be used as well.
If there exist any named patterns, unnamed captures are ignored.

``` python
@tokenparser(r'(\w+)(-)(\w+)')
def string_pair_sep(*l):
    return l

# string_pair_sep('abc-def') == ('abc', '-', 'def')
```

### Optional parameters

Arguments not bound by optional capture patterns will receive
null values (`None`).

``` python
@tokenparser(r'(?P<s>\w+)(\s+(?P<t>\w+))?')
def one_or_two_str(s, t):
    return s, t

# one_or_two_str('abc')     ==  ("abc", None)
# one_or_two_str('abc def') ==  ("abc", "def")
```

Please note that "unbound" is different from "empty".

``` python
@tokenparser(r'(.)(.?)')
def g1(*x):
    return x

@tokenparser(r'(.)(.)?')
def g2(*x):
    return x

# g1('a')     == ("a", "")
# g2('a')     == ("a", None)
```

### Subpatterns

Parser functions can be included into another parser by using `{var}`
syntax in the regexp.  Parser functions for subpatterns are passed
as named arguments to `tokenparser`.  Note that original braces in
regexp must be doubled in this case.

Strings matching to subpatterns are first interpreted using
subpattern parser functions, and then passed to the outer functions.
This enables reuse of existing parser functions with interpretations.

``` python
@tokenparser(r'{i}/{s}', i=integer_pair, s=one_or_two_str)
def combined(i, s):
    return [i, s]

# combined('123-456/abc def') == [(123, 456), ("abc", "def")]
```

Optional sub patterns are also useful.

``` python
@tokenparser(r'({i}|{s})', i=integer_pair, s=one_or_two_str)
    def choice(i, s):
    return i or s

# choice('123-456') == (123, 456)
# choice('abc')     == ("abc", None)
```

### Repeation

Repeated matching can be done by `.repeated` (pseudo) method of parser
functions.  Results are automatically encoded to lists.

The method will receive following parameters:

`sep`: separators between parsed elements, specified by a capture-less regexp.
The default separator is an empty string.

``` python
intpairs = integer_pair.repeated(sep=r'\s+')

# intpairs("123-456  789-123   456-789") == [(123, 456), (789, 123), (456, 789)]
```

`nargs`: number of required repeats, specified by
one of characters `+`, `*`, or `?`.
Each character corresponds to the repeat directives in
regular expressions (one or more, zero or more, zero or one).
By default, the parser will require one or more repeats of 
the given pattern (`+`).

``` python
# integer_pair.repeated(nargs='*')("") == []
# integer_pair.repeated(nargs='+')("") => Fail
# integer_pair.repeated()("")          => Fail

# integer_pair.repeated(nargs='?')("")        == []
# integer_pair.repeated(nargs='?')("123-456") == [(123, 456)] 
```

With `normal` variants, `nargs` will also accept the following
values (corresponding to the `{ }` directive in regexp):

 * single integer _n_: _n_ repeats.
 * one-element tuple (_n_,): _n_ or more repeats.
 * two-element tuple (_m_, _n_): repeats between _m_ and _n_, inclusive.

Repeated parsers can also be included in other parsers.

``` python
@tokenparser(r'(?P<tag>\w+):\s*{pairs}', pairs=intpairs)
    def tagged_intpairs(tag, pairs):
        return {tag: pairs}

# tagged_intpairs("abc: 123-456  789-123") == {"abc": [(123, 456), (789, 123)]}
```

Repeated matching can also be repeated, if you really want.

``` python
intpairslist = intpairs.repeated(sep=r'\s*/\s*')

# intpairslist("123-456  789-123 / 456-789") == [[(123, 456), (789, 123)], [(456, 789)]]
```

## Limitations and usage notes:

 - Pattern matching is always done a with full string: no `^` or `$` is
   required.  When substring match is really needed, put `.*` around.

 - Captured pattern references are not useful in patterns:
   `((?P=), (?(id/name)|)`, `\number` are forbidden.

# Copyright and licensing

(c) 2018 National Institute of Advanced Industrial Science and Technology.

A part of make-password [AIST program registration #H30PRO-2263].
Retain the copyright notices for reuse. No warranty.

Written by Yutaka OIWA <y.oiwa@aist.go.jp>.
