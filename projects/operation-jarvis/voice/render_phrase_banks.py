"""Explicit offline build through the local JARVIS voice-clone daemon; no playback, downloads or activation.

Run with the Operation JARVIS Python environment while the clone daemon is running. Output is a new private
staging directory. A manifest is published only after all catalogue renders validate.
Duration/quality exceptions are reported, never auto-approved or time-stretched.
"""
from __future__ import annotations

import argparse
from array import array
import io
import json
import os
from pathlib import Path
import sys
import wave

from phrase_banks import catalogue, digest, encoded, wav_info, voice_settings


def sample_quality(data):
    with wave.open(io.BytesIO(data), 'rb') as wav:
        samples = array('h', wav.readframes(wav.getnframes()))
    if sys.byteorder != 'little':
        samples.byteswap()
    peak = max(abs(sample) for sample in samples)
    if peak == 0:
        raise ValueError('silent_recording')
    return {'peak': peak, 'clipped_samples': sum(abs(sample) >= 32767 for sample in samples)}


def build(output):
    # Do not start VoicePipeline, its session, ASR, or warm-up paths.
    operation = Path(__file__).resolve().parent.parent
    if str(operation) not in sys.path:
        sys.path.append(str(operation))
    from jarvis_shared import env as config
    for file in (operation.parents[1] / '.env', operation / '.env', operation / 'voice/.env'):
        config.load_project_env(file)
    from voice_pipeline import VoicePipelineConfig, TTS_BACKEND_CLONE
    import clone_tts_client
    pipeline_config = VoicePipelineConfig()
    settings = voice_settings(pipeline_config)
    if settings['tts_backend'] != TTS_BACKEND_CLONE:
        raise ValueError('unsupported_voice_settings')
    health = clone_tts_client.health(socket_path=pipeline_config.tts_clone_socket)
    if (health.get('model') != settings['tts_clone_model']
            or health.get('sampleRate') != settings['tts_clone_sample_rate']):
        raise ValueError('clone_daemon_identity_mismatch')
    clone_identity = {'model': health['model'], 'reference_sha256': health.get('referenceSha256')}
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = catalogue()
    recordings = {}
    for row in rows:
        path = output / (row['id'] + '.wav')
        path.write_bytes(clone_tts_client.synthesize(
            row['text'], socket_path=pipeline_config.tts_clone_socket, timeout=60,
            expected_rate=settings['tts_clone_sample_rate']))
        path.chmod(0o600)
        data = path.read_bytes()
        info = wav_info(data)
        recordings[row['id']] = {'text': row['text'], 'file': path.name,
            'sha256': digest(data), 'audio': info, 'quality': sample_quality(data)}
    # Raw clips exclude output-route padding. Compare like with like; deployment
    # retains room padding and the doorbell's existing 1.5-second leading silence.
    baselines = {event: recordings[f'{event}-straight-01']['audio']['seconds']
                 for event in ('wake', 'processing', 'arrival', 'departure')}
    limits = {event: round(seconds + max(0.5, seconds * 0.25), 4)
              for event, seconds in baselines.items()}
    limits['departure'] = min(4.5, limits['departure'])
    issues = []
    for row in rows:
        entry = recordings[row['id']]
        seconds = entry['audio']['seconds']
        reasons = []
        if seconds > limits[row['event']]:
            reasons.append('longer_than_baseline_tolerance')
        if row['event'] == 'departure' and seconds > 4.5:
            reasons.append('exceeds_protected_4.5_second_limit')
        if entry['quality']['clipped_samples']:
            reasons.append('clipped_samples')
        if reasons:
            issues.append({'id': row['id'], 'text': row['text'], 'seconds': seconds, 'reasons': reasons})
    manifest = {'version': 1, 'reviewed': False, 'catalogue_sha256': digest(encoded(rows)),
        'settings': settings, 'settings_sha256': digest(encoded(settings)),
        'clone': clone_identity,
        'limits_seconds': limits, 'recordings': recordings}
    report = {'recordings': len(rows), 'reviewed': False, 'playback_performed': False,
        'baseline_basis': 'same-settings offline canonical renders; not live cached room clips',
        'baselines_seconds': baselines, 'limits_seconds': limits, 'issues': issues,
        'automatic_checks_do_not_establish': ['pronunciation', 'naturalness', 'physical audibility',
                                             'phonetic truncation', 'live clip duration equivalence']}
    for name, value in (('manifest.json', manifest), ('duration-report.json', report)):
        (output / name).write_text(json.dumps(value, indent=2) + '\n')
        (output / name).chmod(0o600)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='new private staging directory')
    args = parser.parse_args()
    os.umask(0o077)
    report = build(args.output)
    print(json.dumps({'recordings': report['recordings'], 'duration_or_quality_flags': len(report['issues']),
                      'reviewed': False, 'playback_performed': False}))


if __name__ == '__main__':
    main()
