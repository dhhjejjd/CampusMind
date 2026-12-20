"""Synthetic unit checks. No real identity, external connection or official attachment."""
from io import BytesIO
import sys
from pathlib import Path
import unittest
import zipfile

# Keep root-level unittest discovery working on Windows and Unix.  The helper
# is intentionally a lab-local module and is not installed as a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from review258 import inspect_docx


def sample(fragment='', extra=None):
    output = BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        z.writestr('word/document.xml', '<body>' + fragment + '</body>')
        z.writestr('[Content_Types].xml', '<Types/>')
        z.writestr('_rels/.rels', '<Relationships/>')
        for path, content in (extra or {}).items():
            z.writestr(path, content)
    output.seek(0)
    return output


class ReviewTests(unittest.TestCase):
    def run_check(self, expected, fragment='', extra=None, deny=('sample-group',)):
        result = inspect_docx(sample(fragment, extra), sample(), deny)
        self.assertFalse(result['publishable'])
        self.assertIn(expected, result['signals'])
        self.assertNotIn('sample-group', str(result))

    def test_clean_still_manual(self):
        result = inspect_docx(sample('ordinary text'), sample(), ['sample-group'])
        self.assertEqual(result['result'], 'STATIC_CHECKS_CLEAN')
        self.assertFalse(result['publishable'])

    def test_run_split_and_width(self):
        self.run_check('local_term', '<r>Ｓａｍｐｌｅ-</r><r> G\u200bROUP</r>')

    def test_header(self):
        self.run_check('local_term', extra={'word/header1.xml': '<h>Sample-group</h>'})

    def test_alt(self):
        self.run_check('local_term', '<shape descr="sample-group"/>')

    def test_revision(self):
        self.run_check('hidden_or_revision', '<ins/>')

    def test_comment(self):
        self.run_check('non_public_part', extra={'word/comments.xml': '<comments/>'})

    def test_author(self):
        self.run_check('authoring_metadata', extra={'docProps/core.xml': '<root><creator>A</creator></root>'})

    def test_media(self):
        self.run_check('media_changed', extra={'word/media/a.png': b'synthetic'})

    def test_relationship(self):
        self.run_check('external_link', extra={'word/_rels/document.xml.rels':
                       '<Relationships><Relationship TargetMode="External"/></Relationships>'})

    def test_local_path(self):
        self.run_check('link_or_contact', '<r>file:///example</r>')

    def test_hidden(self):
        self.run_check('hidden_or_revision', '<vanish/>')

    def test_explicitly_visible(self):
        result = inspect_docx(sample('<vanish val="0"/>'), sample(), ['sample-group'])
        self.assertFalse(result['signals'])

    def test_separate_attributes(self):
        fragment = '<shape color="ffffff" left="123456789" top="2222222222" bottom="123456789012345"/>'
        self.assertFalse(inspect_docx(sample(fragment), sample(), ['sample-group'])['signals'])

    def test_mixed_terms(self):
        self.run_check('local_term', '<p><r>sample-</r><r>group</r></p>', deny=['', ' ＳＡＭＰＬＥ- group '])

    def test_paragraph_boundaries(self):
        for kind in ['p', 'tc']:
            with self.subTest(kind=kind):
                data = f'<{kind}>sample-</{kind}><{kind}>group</{kind}>'
                self.assertFalse(inspect_docx(sample(data), sample(), ['sample-group'])['signals'])

    def test_hidden_states(self):
        for state in ['0', 'false', 'off', '1', 'true', 'on']:
            case = sample(f'<webHidden val="{state}"/>')
            result = inspect_docx(case, sample(), ['sample-group'])
            self.assertEqual('hidden_or_revision' in result['signals'], state in {'1', 'true', 'on'})
            self.assertFalse(result['publishable'])

    def test_unreadable_xml(self):
        self.run_check('unreadable_input', '<unclosed>')

    def test_missing_media_copy(self):
        template = sample(extra={'word/media/a.png': b'x', 'word/media/b.png': b'x'})
        plan = sample(extra={'word/media/a.png': b'x'})
        status = inspect_docx(plan, template, ['sample-group'])
        self.assertIn('media_changed', status['signals'])
        self.assertFalse(status['publishable'])

    def test_incomplete(self):
        result = inspect_docx(BytesIO(b''), sample(), ['sample-group'])
        self.assertIn('unreadable_input', result['signals'])
        self.assertFalse(result['publishable'])

    def test_empty_terms(self):
        self.run_check('local_terms_missing', deny=[])


if __name__ == '__main__':
    unittest.main()
