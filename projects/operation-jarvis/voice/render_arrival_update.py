"""Stage approved arrival or departure replacements without changing live code, pins or state.

Copies validated existing recordings for other events. Output is unreviewed;
activation still requires catalogue policy/state migration and duration approval.
No playback, downloads, or service changes.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from phrase_banks import Bundle, catalogue, digest, encoded, read_private, wav_info
from render_phrase_banks import sample_quality


def build(source: Path, output: Path, proposals):
    old_raw = read_private(source / 'manifest.json')
    old = json.loads(old_raw)
    bundle = Bundle(source, digest(old_raw))
    if isinstance(proposals, Path):
        proposals = [proposals]
    replacements = {}
    for proposal in proposals:
        replacement = json.loads(proposal.read_text())
        texts = replacement['phrases']
        event = replacement['event']
        if (event not in ('arrival', 'departure') or event in replacements
                or replacement['style'] != 'dry'
                or len(texts) != 12 or len(set(texts)) != 12
                or any(not isinstance(text, str) or not text.strip() for text in texts)):
            raise ValueError('invalid_announcement_proposal')
        replacements[event] = iter(texts)
    if not replacements:
        raise ValueError('invalid_announcement_proposal')
    import clone_tts_client
    settings = old['settings']
    clone = old.get('clone') or {}
    health = clone_tts_client.health()
    # New clips must come from the same cloned voice as the copied ones.
    if (not clone or health.get('model') != clone.get('model')
            or health.get('model') != settings.get('tts_clone_model')
            or health.get('referenceSha256') != clone.get('reference_sha256')
            or health.get('sampleRate') != settings.get('tts_clone_sample_rate')):
        raise ValueError('clone_voice_provenance_mismatch')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = catalogue()
    # Departure v2 retires the twelve old dry IDs, keeping twelve stable IDs.
    if 'departure' in replacements:
        rows = [row for row in rows if row['event'] != 'departure' or '-straight-' in row['id']]
    recordings = {}
    report = []
    for row in rows:
        path = output / (row['id'] + '.wav')
        event = row['event']
        if event in replacements:
            row['text'] = next(replacements[event])
            # Preserve stable IDs for an explicit, separately reviewed migration.
            row['style'] = 'dry'
            path.write_bytes(clone_tts_client.synthesize(
                row['text'], timeout=60, expected_rate=settings['tts_clone_sample_rate']))
        else:
            path.write_bytes(bundle.clips[row['id']].audio)
        path.chmod(0o600)
        data = path.read_bytes()
        info = wav_info(data)
        quality_result = sample_quality(data)
        recordings[row['id']] = dict(text=row['text'], file=path.name,
            sha256=digest(data), audio=info, quality=quality_result)
        if event in replacements:
            report.append(dict(id=row['id'], text=row['text'], seconds=info['seconds'],
                exceeds_existing_limit=info['seconds'] > old['limits_seconds'][event],
                exceeds_hard_limit=event == 'departure' and info['seconds'] > 4.5,
                **quality_result))
    manifest = dict(old, reviewed=False, catalogue_sha256=digest(encoded(rows)), recordings=recordings)
    result = dict(reviewed=False, playback_performed=False,
        events=sorted(replacements),
        existing_limits_seconds={key: old['limits_seconds'][key] for key in replacements},
        recordings=report,
        unchanged_other_recordings=True,
        requires=['duration approval within hard caps', 'all-dry catalogue policy',
                  'reviewed selector-state migration', 'coordinated pinned deployment'])
    for name, value in [('manifest.json', manifest), ('catalogue.json', {'version': 1, 'phrases': rows}),
                        ('duration-report.json', result)]:
        path = output / name
        path.write_text(json.dumps(value, indent=2) + '\n')
        path.chmod(0o600)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--proposal', type=Path, action='append',
                        help='Repeatable; one approved twelve-line proposal per event')
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(build(args.source, args.output,
        args.proposal or [Path(__file__).with_name('arrival-phrases-v2.json')]), indent=2))
