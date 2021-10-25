# regex_parser: parsing structured string using regex.
# (c) 2018 National Institute of Advanced Industrial Science and Technology.
# A part of make-password [AIST program registration #H30PRO-2263].
# Retain the above copyright notices for reuse. No warranty.
#
# Written by Yutaka OIWA <y.oiwa@aist.go.jp>.

# Usage examples and test cases

def tests(full=True):
    m = None
    if full:
        import regexp_parser
        m = regexp_parser
    else:
        import regexp_parser_simple
        m = regexp_parser_simple

    tokenparser = m.tokenparser
    ParseError = m.ParseError
    m._REGEXP_PARSER_DEBUG = True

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

    if full:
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

    if full:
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

if __name__ == '__main__':
    import sys
    print(repr(sys.path))
    if sys.argv[1] == 'full':
        tests(True)
    elif sys.argv[1] == 'simple':
        tests(False)
    else:
        print("usage: {} {{full / simple}}".format(sys.argv[0]), file=stderr)

