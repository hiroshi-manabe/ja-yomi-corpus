"""Publish and verify local immutable masks over ordered precision-selection blocks."""
import hashlib
import json
import re
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source

FORMAT = 'ja-yomi-line-wrap-mask-v1'
BINDING = {'policy_sha256', 'shard_sha256', 'rule_sha256', 'profile_sha256'}
HEX = re.compile(r'[0-9a-f]{64}')


def _natural(value):
    if type(value) is not int or value < 0:
        raise ValueError('Expected a nonnegative integer')
    return value


def _hash(value):
    if type(value) is not str or not HEX.fullmatch(value):
        raise ValueError('Expected a lowercase SHA-256 digest')
    return value


def _binding(value):
    if type(value) is not dict or set(value) != BINDING:
        raise ValueError('Unexpected mask binding')
    return {k: _hash(v) for k, v in value.items()}


def _shard(number):
    _natural(number)
    catalog = source.shards()
    if number >= len(catalog) or catalog[number].number != number:
        raise ValueError('Unknown source shard')
    return catalog[number]


class ShardMask:
    def __init__(self, data, root_digest):
        self._groups = tuple((digest, n, frozenset(indices)) for _, digest, n, indices in data['groups'])
        self._binding = data['binding'].copy()
        self._summary = {'shard': data['shard'], 'groups': len(self._groups),
                         'upstream': sum(n for _, n, _ in self._groups),
                         'excluded': sum(len(indices) for _, _, indices in self._groups),
                         'root_sha256': root_digest}

    @property
    def summary(self):
        return {**self._summary, 'binding': self._binding.copy()}

    def for_group(self, group_number, source_block_sha256, upstream_count):
        _natural(group_number)
        _hash(source_block_sha256)
        _natural(upstream_count)
        if group_number >= len(self._groups):
            raise ValueError('Unknown mask group')
        digest, count, indices = self._groups[group_number]
        if digest != source_block_sha256 or count != upstream_count:
            raise ValueError('Source block differs from verified mask binding')
        return indices

    def nonempty_groups(self):
        return tuple(i for i, (_, _, indices) in enumerate(self._groups) if indices)


def _data(shard, binding, groups):
    if isinstance(groups, (str, bytes, dict, set, frozenset)):
        raise ValueError('Expected source-ordered mask groups')
    normalized = []
    for expected, group in enumerate(groups):
        if type(group) not in (list, tuple) or len(group) != 4:
            raise ValueError('Invalid mask group')
        number, digest, count, indices = group
        if _natural(number) != expected or expected >= shard.groups:
            raise ValueError('Mask groups must cover the complete source shard in order')
        _hash(digest)
        _natural(count)
        if type(indices) not in (list, tuple, range):
            raise ValueError('Expected ordered occurrence indices')
        checked = list(indices)
        previous = -1
        for index in checked:
            if not previous < _natural(index) < count:
                raise ValueError('Mask index must be unique, increasing and within the source block')
            previous = index
        normalized.append([number, digest, count, checked])
    if len(normalized) != shard.groups:
        raise ValueError('Mask lacks required source groups')
    return {'format': FORMAT, 'shard': shard.number, 'binding': _binding(binding), 'groups': normalized}


def write_shard(root, shard_number, binding, groups):
    shard = _shard(shard_number)
    data = _data(shard, binding, groups)
    digest = hashlib.sha256(manifest.canonical(data)).hexdigest()
    packet = {'root_sha256': digest, 'data': data}
    directory = Path(root)
    directory.mkdir(parents=True, exist_ok=True)
    manifest._publish(directory / f'shard-{shard.number:03d}.json', manifest.canonical(packet) + b'\n')
    return ShardMask(data, digest)


def load_shard(root, shard_number, binding):
    shard = _shard(shard_number)
    expected = _binding(binding)
    raw = (Path(root) / f'shard-{shard.number:03d}.json').read_bytes()
    packet = json.loads(raw)
    if type(packet) is not dict or set(packet) != {'root_sha256', 'data'}:
        raise ValueError('Invalid mask envelope')
    data = packet['data']
    if (type(data) is not dict or set(data) != {'format', 'shard', 'binding', 'groups'}
            or data['format'] != FORMAT or _natural(data['shard']) != shard_number
            or _binding(data['binding']) != expected):
        raise ValueError('Mask identity differs')
    checked = _data(shard, expected, data['groups'])
    digest = hashlib.sha256(manifest.canonical(checked)).hexdigest()
    if (_hash(packet['root_sha256']) != digest or raw != manifest.canonical(packet) + b'\n'):
        raise ValueError('Mask checksum or canonical encoding differs')
    return ShardMask(checked, digest)
