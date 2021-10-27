# regex_parser: parsing structured string using regex.
# (c) 2018 National Institute of Advanced Industrial Science and Technology.
# A part of make-password [AIST program registration #H30PRO-2263].
# Retain the above copyright notices for reuse. No warranty.
#
# Written by Yutaka OIWA <y.oiwa@aist.go.jp>.

# Usage examples and test cases

import unittest

class NameSpace:
    pass

class TestSimpleRegexp(unittest.TestCase):
    full=False

    @classmethod
    def setUpClass(cls):
        full = cls.full
        if full:
            import regexp_parser as module
        else:
            import regexp_parser_simple as module

        cls.parsers = parsers = NameSpace()
        tokenparser = parsers.tokenparser = module.tokenparser
        ParseError = cls.ParseError = module.ParseError
        #module._REGEXP_PARSER_DEBUG = True

        ## parsers shared by several tests

        # Substrings bound to named patterns are passed as keyword arguments.
        @tokenparser(r'(?P<s>\d+)-(?P<t>\d+)')
        def integer_pair(s, t):
            return int(s), int(t)

        integer_pair('123-456') == (123, 456)

        # For very simple patterns, unnamed patterns can be used.
        @tokenparser(r'(\w+)(-)(\w+)')
        def string_pair_sep(*l):
            return l

        string_pair_sep('abc-def') == ('abc', '-', 'def')

        # Variables not bound by optional patterns receive None's.
        @tokenparser(r'(?P<s>\w+)(\s+(?P<t>\w+))?')
        def one_or_two_str(s, t):
            return s, t

        one_or_two_str('abc') == ('abc', None)
        one_or_two_str('abc def') == ('abc', 'def')

        parsers.integer_pair = integer_pair
        parsers.string_pair_sep = string_pair_sep
        parsers.one_or_two_str = one_or_two_str

    def trial(self, r, s, t):
        with self.subTest(f=self.full, s=s, t=t):
            self.assertEqual(r(s), t)

    def trial_fail(self, r, s):
        with self.subTest(f=self.full, s=s):
            self.assertRaises(self.ParseError, r, s)

    def test_regexp_01_basic(self):
        trial = self.trial

        integer_pair = self.parsers.integer_pair
        trial(integer_pair, '123-456', (123, 456))

        string_pair_sep = self.parsers.string_pair_sep
        trial(string_pair_sep, 'abc-def', ('abc', '-', 'def'))

        one_or_two_str = self.parsers.one_or_two_str
        trial(one_or_two_str, 'abc', ("abc", None))
        trial(one_or_two_str, 'abc def' ,("abc", "def"))

    def test_regexp_02_combined(self):
        trial = self.trial
        parsers = self.parsers
        tokenparser = parsers.tokenparser
        integer_pair = parsers.integer_pair
        one_or_two_str = parsers.one_or_two_str

        # Subpatterns can be included by formatting string-style quotation.
        # Translated values for subpatterns are passed as named argument.
        # Note that original braces in regexp must be doubled in this case.
        @tokenparser(r'{i}/{s}', i=integer_pair, s=one_or_two_str)
        def combined(i, s):
            return [i, s]

        trial(combined, '123-456/abc def', [(123, 456), ("abc", "def")])

        @tokenparser(r'({i}|{s})', i=integer_pair, s=one_or_two_str)
        def choice(i, s):
            return i or s

        trial(choice, '123-456', (123, 456))
        trial(choice, 'abc', ("abc", None))

    def test_regexp_03_repeated(self):
        trial = self.trial
        trial_fail = self.trial_fail
        parsers = self.parsers
        tokenparser = parsers.tokenparser
        integer_pair = parsers.integer_pair

        # Repeated matching can be done by .repeated method.
        # sep is a capture-less regexp matching with the separators.
        intpairs = integer_pair.repeated(sep=r'\s+')
        trial(intpairs, "123-456  789-123   456-789", [(123, 456), (789, 123), (456, 789)])

        trial_fail(intpairs, "")

        # Repeat count can be specified by '+', '*', int, (int,) or (int, int).
        trial(integer_pair.repeated(nargs='*'), "" , [])
        trial(integer_pair.repeated(nargs='?'), "", [])
        trial(integer_pair.repeated(nargs='?'), "123-456" ,[(123, 456)])

        # Repeated matching can also be included inside other parsers.
        @tokenparser(r'(?P<tag>\w+):\s*{pairs}', pairs=intpairs)
        def tagged_intpairs(tag, pairs):
            return {tag: pairs}

        trial(tagged_intpairs, "abc: 123-456  789-123", {"abc": [(123, 456), (789, 123)]})

        # Repeated matching can also be repeated, if you want.
        intpairslist = intpairs.repeated(sep=r'\s*/\s*')
        trial(intpairslist, "123-456  789-123 / 456-789", [[(123, 456), (789, 123)], [(456, 789)]])

    def test_regexp_04_repeat_cornercases(self):
        trial = self.trial
        trial_fail = self.trial_fail
        parsers = self.parsers
        tokenparser = parsers.tokenparser

        # Corner-case tests

        # eager tokenization does not work with some cases.
        ei = tokenparser(r'(aaa?)')(str)
        eis = ei.repeated(nargs='*')

        trial(eis, "aaaaaaa", ["aaa", "aa", "aa"])
        trial(eis, "aaaaaa", ["aaa", "aaa"])
        trial(eis, "aaaaa", ["aaa", "aa"])
        trial(eis, "aaaa", ["aa", "aa"])
        trial(eis, "aaa", ["aaa"])
        trial(eis, "aa", ["aa"])
        trial_fail(eis, "a")
        trial(eis, "", [])

    def test_regexp_05_repeat_cornercases_nongreedy(self):
        trial = self.trial
        trial_fail = self.trial_fail
        parsers = self.parsers
        tokenparser = parsers.tokenparser

        # same with non-eager regexp
        ein = tokenparser(r'(aaa??)')(str)
        eisn = ein.repeated(nargs='*')

        trial(eisn, "aaaaaaa", ["aa", "aa", "aaa"])
        trial(eisn, "aaaaaa", ["aa", "aa", "aa"])
        trial(eisn, "aaaaa", ["aa", "aaa"])
        trial(eisn, "aaaa", ["aa", "aa"])
        trial(eisn, "aaa", ["aaa"])
        trial(eisn, "aa", ["aa"])
        trial_fail(eisn, "a")
        trial(eisn, (""), [])

    def test_regexp_08_repeat_cornercases_2(self):
        trial = self.trial
        parsers = self.parsers
        tokenparser = parsers.tokenparser

        s = "x-s-a-b-c-b-q-b-c-b-a-b-c-r-a-e"
        # "x -s-a-b-c -b-q -b-c -b-a-b-c -r-a-e"
        # "x -s-a-b -c-b -q-b-c-b -a-b -c-r-a-e"

        r0 = tokenparser(r'(?P<s>x|-s-a-b(-c)?|-b-q|-c-b|-q-b-c-b|-b-c|-b-a-b-c|-a-b|-c-r-a-e|-r-a-e)')\
            (lambda s: s)
        r1 = tokenparser(r'(?P<s>x|-s-a-b(-c)?|-b-q|-c-b|-q-b-c-b|-b-c|-b-a-b-c|-a-b|-c-r-a-e)')\
            (lambda s: s)

        trial(r0.repeated(), s, "x -s-a-b-c -b-q -b-c -b-a-b-c -r-a-e".split())
        trial(r1.repeated(), s, "x -s-a-b -c-b -q-b-c-b -a-b -c-r-a-e".split())

    def test_regexp_06_repeat_cornercases_bound(self):
        parsers = self.parsers
        tokenparser = parsers.tokenparser
        ei = tokenparser(r'(aaa?)')(str)

        with self.assertRaises(ValueError):
            ei.repeated(nargs=7)
            # to ensure "simple" module is tested: will raise "numeric nargs support omitted"

class TestFullRegexp(TestSimpleRegexp):
    full=True

    def test_regexp_06_repeat_cornercases_bound(self):
        trial = self.trial
        trial_fail = self.trial_fail
        parsers = self.parsers
        tokenparser = parsers.tokenparser
        ei = tokenparser(r'(aaa?)')(str)

        trial_fail(ei.repeated(nargs=7), "aaaaaaaaaaaa")
        trial(ei.repeated(nargs=6), "aaaaaaaaaaaa", ["aa", "aa", "aa", "aa", "aa", "aa"])
        trial(ei.repeated(nargs=5), "aaaaaaaaaaaa", ["aaa", "aaa", "aa", "aa", "aa"])
        trial(ei.repeated(nargs=4), "aaaaaaaaaaaa", ["aaa", "aaa", "aaa", "aaa"])
        trial_fail(ei.repeated(nargs=3), "aaaaaaaaaaaa")

        trial(ei.repeated(nargs=5, sep=' ?'), "aaaaa aaaaaaa", ["aaa", "aa", "aaa", "aa", "aa"])
        trial(ei.repeated(nargs=5, sep=' ?'), "aaaaaa aaaaaa", ["aaa", "aaa", "aa", "aa", "aa"])
        trial(ei.repeated(nargs=5, sep=' ?'), "aaaaaaa aaaaa", ["aaa", "aa", "aa", "aaa", "aa"])

        trial(ei.repeated(nargs=(4,5)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])
        trial(ei.repeated(nargs=(2,4)), "aaaaaaaa", ["aaa", "aaa", "aa"])

        trial_fail(ei.repeated(nargs=(5,)), "aaaaaaaa")
        trial(ei.repeated(nargs=(4,)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])
        trial(ei.repeated(nargs=(3,)), "aaaaaaaa", ["aaa", "aaa", "aa"])
        trial(ei.repeated(nargs=(2,)), "aaaaaaaa", ["aaa", "aaa", "aa"])
        trial(ei.repeated(nargs=(1,)), "aaaaaaaa", ["aaa", "aaa", "aa"])
        trial(ei.repeated(nargs=(0,)), "aaaaaaaa", ["aaa", "aaa", "aa"])

    def test_regexp_07_repeat_cornercases_bound_nongreedy(self):
        trial = self.trial
        trial_fail = self.trial_fail
        parsers = self.parsers
        tokenparser = parsers.tokenparser
        ein = tokenparser(r'(aaa??)')(str)

        trial_fail(ein.repeated(nargs=7), "aaaaaaaaaaaa")
        trial(ein.repeated(nargs=6), "aaaaaaaaaaaa", ["aa", "aa", "aa", "aa", "aa", "aa"])
        trial(ein.repeated(nargs=5), "aaaaaaaaaaaa", ["aa", "aa", "aa", "aaa", "aaa"])
        trial(ein.repeated(nargs=4), "aaaaaaaaaaaa", ["aaa", "aaa", "aaa", "aaa"])
        trial_fail(ein.repeated(nargs=3),"aaaaaaaaaaaa")

        trial(ein.repeated(nargs=5, sep=' ?'), "aaaaa aaaaaaa", ["aa", "aaa", "aa", "aa", "aaa"])
        trial(ein.repeated(nargs=5, sep=' ?'), "aaaaaa aaaaaa", ["aa", "aa", "aa", "aaa", "aaa"])
        trial(ein.repeated(nargs=5, sep=' ?'), "aaaaaaa aaaaa", ["aa", "aa", "aaa", "aa", "aaa"])

        trial(ein.repeated(nargs=(4,5)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])
        trial(ein.repeated(nargs=(2,4)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])
        trial(ein.repeated(nargs=(2,3)), "aaaaaaaa", ["aa", "aaa", "aaa"])

        trial_fail(ein.repeated(nargs=(5,)), "aaaaaaaa")
        trial(ein.repeated(nargs=(4,)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])
        trial(ein.repeated(nargs=(3,)), "aaaaaaaa", ["aa", "aa", "aa", "aa"])

if __name__ == '__main__':
    unittest.main()
