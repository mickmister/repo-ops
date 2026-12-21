#!/usr/bin/env python3
"""Native Pulumi YAML compiler: declared Repository inputs are owned.

Insert only ignoreChanges text. The original YAML bytes (including scalar styles,
implicit booleans/numbers, functions and interpolation) are never reserialized or
interpreted. BaseLoader is used solely to inspect mapping keys and source marks.
"""
from pathlib import Path
import sys
import copy
import yaml

from deployment import SupportedTagLoader, REPOSITORY
from provider_schema import ROOT, load_schema

RUNTIME = {"name": "yaml", "options": {"compiler": ".venv/bin/python scripts/compile_repositories.py"}}


def compile_program(source, schema):
    # Construct once to reject aliases, duplicate/non-scalar keys at every depth.
    doc = yaml.load(source, Loader=SupportedTagLoader)
    tree = yaml.compose(source, Loader=SupportedTagLoader)

    def mapping(node):
        if not isinstance(node, yaml.MappingNode):
            raise ValueError('Expected explicit YAML mapping')
        return {key.value: value for key, value in node.value}

    root = mapping(tree)
    resources = mapping(root['resources'])
    inputs = set(schema['resources'][REPOSITORY]['inputProperties'])
    insertions = []
    expected = copy.deepcopy(doc)
    for name, resource_node in resources.items():
        resource = mapping(resource_node)
        if doc['resources'][name]['type'] != REPOSITORY:
            continue
        properties = mapping(resource['properties'])
        if any(key.startswith('fn::') for key in properties) or set(properties) - inputs:
            raise ValueError('Unsupported or unknown explicit Repository properties')
        ignored = sorted(inputs - set(properties))
        if 'options' in resource:
            options = mapping(resource['options'])
            if 'ignoreChanges' in options:
                raise ValueError('Repository ignoreChanges is derived; declare owned properties instead')
            # Flow-style maps cannot receive line-oriented insertions safely.
            options_node = resource['options']
            if options_node.flow_style or not options_node.value:
                raise ValueError('Repository options must be a nonempty block mapping')
            first_key = options_node.value[0][0]
            line = first_key.start_mark.line
            indent = first_key.start_mark.column
            prefix = ''
        else:
            first_key = resource_node.value[0][0]
            line = first_key.start_mark.line
            indent = first_key.start_mark.column + 2
            prefix = ' ' * (indent - 2) + 'options:\n'
        if resource_node.flow_style or resource['properties'].flow_style:
            raise ValueError('Repository must use explicit block mappings')
        text = prefix + ' ' * indent + 'ignoreChanges:'
        text += ('\n' + ''.join(' ' * (indent + 2) + '- ' + key + '\n' for key in ignored)) if ignored else ' []\n'
        insertions.append((line, text))
        expected['resources'][name].setdefault('options', {})['ignoreChanges'] = ignored
    lines = source.splitlines(keepends=True)
    for line, text in sorted(insertions, reverse=True):
        lines.insert(line, text)
    compiled = ''.join(lines)
    # Fail closed before stdout even for unusual valid source layouts. Verify
    # both syntax and that only the intended options changed.
    if yaml.load(compiled, Loader=SupportedTagLoader) != expected:
        raise ValueError('Compiled YAML differs from declared ownership transformation')
    return compiled


def compile_root():
    return compile_program((ROOT / 'Pulumi.yaml').read_text(), load_schema())


def main():
    try:
        program = compile_root()
    except Exception:
        # Never print YAML/parser exceptions: they can contain program/config data.
        print('Repository YAML compilation failed; check source mappings and pinned schema.', file=sys.stderr)
        return 1
    sys.stdout.write(program)
    return 0


if __name__ == '__main__':
    sys.exit(main())
