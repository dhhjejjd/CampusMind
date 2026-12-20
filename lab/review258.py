"""Static, offline DOCX review for the contest plan. Never authorizes publication.

Only accepts the unchanged media of the supplied, manually reviewed template.
Use a local deny-list to supplement general checks. Never logs matched text.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile


def local(name):
    return name.rsplit('}', 1)[-1]


def normalize(s):
    text = unicodedata.normalize('NFKC', s).casefold()
    return ''.join(c for c in text if not c.isspace() and unicodedata.category(c) != 'Cf')


def media(archive):
    return collections.Counter(
        hashlib.sha256(archive.read(path)).hexdigest()
        for path in archive.namelist() if path.startswith('word/media/') and not path.endswith('/')
    )


def content_blocks(root):
    """Join fragmented words within a paragraph, never between paragraphs or cells."""
    blocks = []
    def walk(node, current):
        if node.text:
            current.append(node.text)
        for child in node:
            if local(child.tag) in {'p', 'tc'}:
                blocks.append(''.join(current))
                current.clear()
                inner = []
                walk(child, inner)
                blocks.append(''.join(inner))
            else:
                walk(child, current)
            if child.tail:
                current.append(child.tail)
    outer = []
    walk(root, outer)
    blocks.append(''.join(outer))
    return blocks


def inspect_docx(plan, template, deny):
    try:
        return _inspect(plan, template, deny)
    except (OSError, UnicodeError, ET.ParseError, zipfile.BadZipFile, RecursionError):
        return {'result': 'NEEDS_REVIEW', 'signals': ['unreadable_input'], 'publishable': False}


def _inspect(plan, template, deny):
    """Report category names only. Input is a locally generated OOXML document."""
    signals = set()
    terms = [normalize(s) for s in deny if normalize(s)]
    if not terms:
        signals.add('local_terms_missing')
    with zipfile.ZipFile(template) as original, zipfile.ZipFile(plan) as item:
        names = item.namelist()
        if len(names) != len(set(names)):
            signals.add('duplicate_part')
        if not {'word/document.xml', '[Content_Types].xml', '_rels/.rels'}.issubset(names):
            signals.add('package_incomplete')
        if media(item) != media(original):
            signals.add('media_changed')
        for path in names:
            if path.endswith('/'):
                continue
            if path.startswith(('word/people', 'word/comment', 'customXml/', 'docProps/custom',
                                'docProps/thumbnail', 'word/embeddings/', 'word/activeX/')):
                signals.add('non_public_part')
            if path.startswith('word/media/'):
                continue
            if not path.endswith(('.xml', '.rels')):
                signals.add('unreviewed_payload')
                continue
            root = ET.fromstring(item.read(path))
            data = [path, *content_blocks(root)]
            for el in root.iter():
                tag = local(el.tag)
                if tag in {'author', 'creator', 'lastModifiedBy', 'Company', 'Manager',
                           'initials', 'userId', 'Application', 'Template'} and (el.text or '').strip():
                    signals.add('authoring_metadata')
                if tag in {'ins', 'del', 'moveFrom', 'moveTo', 'commentReference', 'docVars',
                           'delText',
                           'altChunk', 'customXml', 'attachedTemplate', 'rsids', 'docId'}:
                    signals.add('hidden_or_revision')
                if tag == 'Relationship' and el.get('TargetMode') == 'External':
                    signals.add('external_link')
                if tag in {'vanish', 'webHidden', 'specVanish', 'trackRevisions'}:
                    state = next((v for k, v in el.attrib.items() if local(k) == 'val'), '1')
                    if state.lower() not in {'false', '0', 'off'}:
                        signals.add('hidden_or_revision')
                for attr, value in el.attrib.items():
                    if local(attr) in {'author', 'initials', 'userId', 'paraId', 'textId'} or local(attr).startswith('rsid'):
                        signals.add('author_or_session_attribute')
                    data.append(value)
            text = '\n'.join(normalize(value) for value in data)
            if any(term in text for term in terms):
                signals.add('local_term')
            if re.search(r'@[\w.-]+\.[a-z]{2,}|[a-z]:[\\/](users|documents)[\\/]|/home/|'
                         r'https?://(?:www\.)?(github\.com|gitee\.com)/|file:/|[a-f0-9]{40,}', text):
                signals.add('link_or_contact')
    return {'result': 'NEEDS_REVIEW' if signals else 'STATIC_CHECKS_CLEAN',
            'signals': sorted(signals), 'publishable': False}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('plan', type=Path)
    cli.add_argument('template', type=Path)
    cli.add_argument('--local-terms', required=True, type=Path,
                     help='Private UTF-8 file with one term per line. Keep outside Git.')
    args = cli.parse_args()
    try:
        terms = args.local_terms.read_text('utf-8-sig').splitlines()
        outcome = inspect_docx(args.plan, args.template, terms)
    except (OSError, UnicodeError, ET.ParseError, zipfile.BadZipFile):
        outcome = {'result': 'NEEDS_REVIEW', 'signals': ['unreadable_input'], 'publishable': False}
    print(json.dumps(outcome))
    return int(bool(outcome['signals']))


if __name__ == '__main__':
    raise SystemExit(main())
