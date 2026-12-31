"""Exercise the exact runtime transformation, including its CLI boundary."""
import copy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from compile_repositories import compile_program, RUNTIME
from provider_schema import load_schema
from native_scalars import load_native
from deployment import UniqueLoader, REPOSITORY


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema()
        self.source = '''name: sample
runtime: yaml
variables:
  word: on
  other: off
  day: 2026-01-02
  quoted: "false"
  number: 42
  decimal: 1.25
  nil: null
resources:
  repo:
    type: github:index/repository:Repository
    properties:
      name: ${deploymentName}
      allowAutoMerge: false
      description:
        fn::join:
          - " "
          - [hello, '${repo.name}']
    options:
      protect: true
      import: sample
  unrelated:
    type: github:index/repositoryCollaborator:RepositoryCollaborator
    properties:
      repository: ${repo.name}
'''

    def test_only_complement_added_and_no_input_mutation(self):
        before = load_native(self.source)
        snapshot = copy.deepcopy(before)
        compiled = compile_program(self.source, self.schema)
        after = load_native(compiled)
        resource = after['resources']['repo']
        ignored = resource['options'].pop('ignoreChanges')
        inputs = set(self.schema['resources'][REPOSITORY]['inputProperties'])
        self.assertEqual(ignored, sorted(inputs - set(resource['properties'])))
        self.assertNotIn('description', ignored)
        self.assertIn('visibility', ignored)
        self.assertEqual(before, snapshot)
        self.assertEqual(after, before)
        # Removal of generated lines recovers byte-exact original scalars and
        # expressions; no reliance on Python's YAML 1.1 on/off/date resolution.
        generated = '      ignoreChanges:\n' + ''.join('        - ' + k + '\n' for k in ignored)
        self.assertEqual(compiled.replace(generated, ''), self.source)
        self.assertIs(resource['properties']['allowAutoMerge'], False)
        self.assertIs(resource['options']['protect'], True)
        self.assertIsInstance(after['variables']['number'], int)
        self.assertIsInstance(after['variables']['decimal'], float)
        self.assertEqual(after['variables']['quoted'], 'false')

    def test_adding_visibility_takes_ownership(self):
        source = self.source.replace('      allowAutoMerge: false', '      visibility: private\n      allowAutoMerge: false')
        compiled = load_native(compile_program(source, self.schema))
        self.assertNotIn('visibility', compiled['resources']['repo']['options']['ignoreChanges'])

    def test_invalid_mapping_policy_fails_closed(self):
        mutations = [
            self.source.replace('allowAutoMerge:', 'allowAutoMerg:'),
            self.source.replace('      protect: true', '      ignoreChanges: [description]\n      protect: true'),
            self.source.replace('      protect: true', '      protect: true\n      protect: false'),
            self.source.replace('      name: ${deploymentName}', '      name: &name sample\n      homepageUrl: *name'),
            self.source.replace('    properties:\n      name: ${deploymentName}\n      allowAutoMerge: false\n      description:\n        fn::join:\n          - " "\n          - [hello, \'${repo.name}\']', '    properties: ${dynamicProperties}'),
            self.source.replace('      name: ${deploymentName}', '      fn::invoke: dynamic'),
            self.source.replace('    options:\n      protect: true\n      import: sample', '    options: {protect: true}'),
        ]
        for source in mutations:
            with self.subTest(source=source), self.assertRaises((ValueError, yaml.YAMLError)):
                compile_program(source, self.schema)

    def test_schema_missing_or_corrupt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'schema.json'
            with self.assertRaises(OSError):
                load_schema(path)
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                load_schema(path)

    def test_cli_is_same_transformation_and_exact_hook(self):
        source = (ROOT / 'Pulumi.yaml').read_text()
        self.assertEqual(yaml.load(source, Loader=UniqueLoader)['runtime'], RUNTIME)
        result = subprocess.run([sys.executable, 'scripts/compile_repositories.py'], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout, compile_program(source, self.schema))
        for resource in yaml.load(source, Loader=UniqueLoader)['resources'].values():
            if resource['type'] == REPOSITORY:
                self.assertNotIn('ignoreChanges', resource.get('options', {}))

    def test_typed_validation_rejects_quoted_boolean(self):
        import validate
        source = (ROOT / 'Pulumi.yaml').read_text()
        compiled = compile_program(source, self.schema)
        validate.project(load_native(compiled), self.schema, typed=True)
        broken = compiled.replace('allowAutoMerge: true', 'allowAutoMerge: "true"')
        with self.assertRaisesRegex(ValueError, 'Expected boolean'):
            validate.project(load_native(broken), self.schema, typed=True)

    def test_native_plain_string_regression(self):
        import validate
        source = (ROOT / 'Pulumi.yaml').read_text()
        for spelling in ('on', 'off', 'yes', 'no', '2026-01-02', '2026-01-02T03:04:05Z'):
            with self.subTest(spelling=spelling):
                changed = source.replace('      allowAutoMerge:', '      description: ' + spelling + '\n      allowAutoMerge:')
                compiled = compile_program(changed, self.schema)
                doc = load_native(compiled)
                validate.project(doc, self.schema, typed=True)
                for resource in doc['resources'].values():
                    if resource['type'] == REPOSITORY:
                        self.assertEqual(resource['properties']['description'], spelling)
                        self.assertIsInstance(resource['properties']['description'], str)

    def test_native_scalar_values_not_yaml_11_interpretations(self):
        doc = load_native('''plain: on
other: off
date: 2026-01-02
stamp: 2026-01-02
boolean: TRUE
negative: false
integer: 42
float: 1e3
hex: 0x10
octal: 0o10
oldOctal: 010
nonOctal: 08
sexagesimal: 1:20
quotedBool: 'true'
quotedNumber: "42"
explicitString: !!str true
nil: null
expression: ${repo.name}
function: {fn::join: [" ", [on, off]]}
''')
        expected = {'plain': 'on', 'other': 'off', 'date': '2026-01-02',
                    'stamp': '2026-01-02', 'boolean': True, 'negative': False,
                    'integer': 42, 'float': 1000.0, 'hex': 16, 'octal': 8,
                    'oldOctal': 8, 'nonOctal': 8.0, 'sexagesimal': '1:20',
                    'quotedBool': 'true', 'quotedNumber': '42', 'explicitString': 'true',
                    'nil': None, 'expression': '${repo.name}',
                    'function': {'fn::join': [' ', ['on', 'off']]}}
        self.assertEqual(doc, expected)
        for key in expected:
            self.assertIs(type(doc[key]), type(expected[key]), key)

    def test_unsupported_explicit_scalar_tags_fail_in_both_paths(self):
        import validate
        import compile_repositories
        import contextlib
        import io
        from unittest.mock import patch
        # Refuse invalid AND valid tagged scalars rather than implementing
        # go-yaml's general explicit-tag compatibility decoder.
        refused = ('!!timestamp 42', '!!int 1.5', '!!int 1e3', '!!null not-null',
                   '!!timestamp 2026-01-02', '!!int 42', '!!float 1.5',
                   '!!bool true', '!!null null', '!!binary aGVsbG8=', '!custom value')
        for scalar in refused:
            with self.subTest(scalar=scalar):
                source = (ROOT / 'Pulumi.yaml').read_text().replace(
                    '      allowAutoMerge:', '      description: ' + scalar + '\n      allowAutoMerge:')
                with self.assertRaisesRegex(ValueError, 'Unsupported explicit scalar tag'):
                    validate.project(load_native(source), self.schema, typed=True)
                with self.assertRaisesRegex(ValueError, 'Unsupported explicit scalar tag'):
                    compile_program(source, self.schema)
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.object(compile_repositories, 'compile_root',
                                  side_effect=lambda: compile_program(source, self.schema)):
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        self.assertEqual(compile_repositories.main(), 1)
                self.assertEqual(stdout.getvalue(), '')
                self.assertEqual(stderr.getvalue(),
                                 'Repository YAML compilation failed; check source mappings and pinned schema.\n')

    def test_explicit_string_tag_supported_without_reserialization(self):
        import validate
        for value in ('true', '42', 'on', '2026-01-02'):
            with self.subTest(value=value):
                source = (ROOT / 'Pulumi.yaml').read_text().replace(
                    '      allowAutoMerge:', '      description: !!str ' + value + '\n      allowAutoMerge:')
                compiled = compile_program(source, self.schema)
                self.assertIn('description: !!str ' + value, compiled)
                doc = load_native(compiled)
                validate.project(doc, self.schema, typed=True)
                for resource in doc['resources'].values():
                    if resource['type'] == REPOSITORY:
                        self.assertEqual(resource['properties']['description'], value)

    def test_tagged_and_anchored_mappings_preserve_source(self):
        for decoration in ('!!map', '&unused'):
            for location in ('options', 'resource', 'resource-without-options'):
                with self.subTest(decoration=decoration, location=location):
                    source = self.source
                    if location == 'options':
                        source = source.replace('    options:', '    options: ' + decoration)
                    else:
                        source = source.replace('  repo:', '  repo: ' + decoration)
                        if location.endswith('without-options'):
                            source = source.replace('    options:\n      protect: true\n      import: sample\n', '')
                    compiled = compile_program(source, self.schema)
                    before, after = load_native(source), load_native(compiled)
                    repository = after['resources']['repo']
                    ignored = repository['options'].pop('ignoreChanges')
                    inputs = set(self.schema['resources'][REPOSITORY]['inputProperties'])
                    self.assertEqual(ignored, sorted(inputs - set(repository['properties'])))
                    generated = '      ignoreChanges:\n' + ''.join('        - ' + k + '\n' for k in ignored)
                    if location.endswith('without-options'):
                        generated = '    options:\n' + generated
                        del repository['options']
                    self.assertEqual(compiled.replace(generated, ''), source)
                    self.assertEqual(before, after)

    def test_reparse_guard_fails_before_stdout(self):
        from unittest.mock import patch
        import compile_repositories
        original_load = compile_repositories.yaml.load
        calls = []

        def changed_output(source, **kwargs):
            result = original_load(source, **kwargs)
            calls.append(source)
            if len(calls) == 2:
                result['name'] = 'unexpected change'
            return result

        with patch.object(compile_repositories.yaml, 'load', side_effect=changed_output):
            with self.assertRaisesRegex(ValueError, 'differs'):
                compile_program(self.source, self.schema)

    def test_cli_errors_are_fixed_and_stdout_empty(self):
        from unittest.mock import patch
        import contextlib
        import io
        import compile_repositories
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(compile_repositories, 'compile_root', side_effect=ValueError('PRIVATE program/config')):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(compile_repositories.main(), 1)
        self.assertEqual(stdout.getvalue(), '')
        self.assertNotIn('PRIVATE', stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
