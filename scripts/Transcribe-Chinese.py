"""Preserve Chinese UTF-8 token bytes and model timestamps from whisper.cpp.

HyperFrames 0.8.169's native Whisper parser uses English whitespace merging and
decodes split UTF-8 token fragments separately. This adapter keeps the vendor
package unchanged, imports a normalized array, and writes UTF-8 captions locally.
Token groups are model estimates, not phoneme-accurate forced alignment.
"""
from pathlib import Path
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from importlib.metadata import version

try:
    from opencc import OpenCC
except ImportError as exc:
    raise RuntimeError('Install the Python dependencies in requirements.txt to enable Chinese transcription.') from exc

PUNCT = set(' ,.;:!?，。；：！？、…')

def run(args, timeout=180):
    p = subprocess.run([str(x) for x in args], capture_output=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(p.stderr.decode('utf-8', errors='replace')[-2400:])
    return p

def normalize(raw):
    groups, audit = [], []
    for segment_index, segment in enumerate(raw.get('transcription', [])):
        units, pending, pending_offsets = [], bytearray(), []
        broken = False
        for token in segment.get('tokens', []):
            text = token.get('text', '')
            if not text or text.startswith('[_') or text.startswith('<|'):
                continue
            offsets = token.get('offsets', {})
            begin, end = offsets.get('from'), offsets.get('to')
            if not isinstance(begin, (int, float)) or not isinstance(end, (int, float)) or begin < 0 or end < begin:
                broken = True
                break
            pending.extend(text.encode('utf-8', errors='surrogateescape'))
            pending_offsets.append((begin / 1000, end / 1000))
            try:
                decoded = pending.decode('utf-8', errors='strict')
            except UnicodeDecodeError as exc:
                if exc.reason == 'unexpected end of data':
                    continue
                broken = True
                break
            if decoded.strip():
                unit = {'text': decoded.strip(), 'start': min(x[0] for x in pending_offsets),
                        'end': max(x[1] for x in pending_offsets)}
                units.append(unit)
                if token.get('p', 1) < 0.45:
                    audit.append({'segment': segment_index, 'text': unit['text'], 'reason': 'low_model_confidence', 'at': unit['start']})
            pending.clear()
            pending_offsets.clear()
        if pending or broken or not units:
            text = segment.get('text', '').strip()
            bounds = segment.get('offsets', {})
            a, b = bounds.get('from', 0) / 1000, bounds.get('to', 0) / 1000
            if text and b > a and '\ufffd' not in text and not any(0xDC80 <= ord(c) <= 0xDCFF for c in text):
                groups.append({'text': text, 'start': a, 'end': b})
                audit.append({'segment': segment_index, 'reason': 'sentence_fallback_requires_timing_review'})
                continue
            raise RuntimeError(f'Segment {segment_index} has no usable UTF-8/timing data; inspect raw output.')
        fixed, zero_units = [], []
        for unit in units:
            if unit['end'] <= unit['start']:
                audit.append({'segment': segment_index, 'text': unit['text'], 'at': unit['start'], 'reason': 'zero_duration_merged_without_interpolation'})
                if fixed and not zero_units and all(c in PUNCT for c in unit['text']):
                    fixed[-1]['text'] += unit['text']
                    fixed[-1]['end'] = max(fixed[-1]['end'], unit['end'])
                else:
                    zero_units.append(unit)
                continue
            if zero_units:
                unit['text'] = ''.join(x['text'] for x in zero_units) + unit['text']
                unit['start'] = min(unit['start'], *(x['start'] for x in zero_units))
                zero_units = []
            fixed.append(unit)
        if zero_units:
            if not fixed:
                raise RuntimeError('Only zero-duration speech tokens were returned; manual timing required.')
            fixed[-1]['text'] += ''.join(x['text'] for x in zero_units)
            fixed[-1]['end'] = max(fixed[-1]['end'], *(x['end'] for x in zero_units))
        expected = re.sub(r'\s+', '', segment.get('text', ''))
        actual = re.sub(r'\s+', '', ''.join(x['text'] for x in fixed))
        if actual != expected:
            bounds = segment.get('offsets', {})
            a, b = bounds.get('from', 0) / 1000, bounds.get('to', 0) / 1000
            if b <= a:
                raise RuntimeError('Text-integrity check failed and segment timing is invalid.')
            groups.append({'text': segment['text'].strip(), 'start': a, 'end': b})
            audit.append({'segment':segment_index, 'reason':'text_integrity_sentence_fallback_requires_review'})
        else:
            groups.extend(fixed)
    if not groups:
        raise RuntimeError('No speech was recognized.')
    for group in groups:
        group['start'] = round(group['start'], 3)
        group['end'] = round(group['end'], 3)
        if '\ufffd' in group['text'] or group['end'] <= group['start']:
            raise RuntimeError('Unsafe normalized transcript: replacement character or non-positive interval.')
    return groups, audit

def simplify(groups):
    """Convert script only; keep model wording, timing and group boundaries."""
    converter = OpenCC('t2s')
    simplified, changes = [], []
    for index, group in enumerate(groups):
        original = group['text']
        converted = converter.convert(original)
        if not converted or '\ufffd' in converted:
            raise RuntimeError('OpenCC returned empty or invalid text; inspect the recognized transcript.')
        simplified.append({**group, 'text': converted})
        if converted != original:
            changes.append({'groupIndex': index, 'originalText': original, 'normalizedText': converted,
                            'start': group['start'], 'end': group['end']})
    strategy = {'library': 'opencc-python-reimplemented', 'version': version('opencc-python-reimplemented'),
                'config': 't2s', 'scope': 'per_time_group_text_only',
                'policy': 'Traditional-to-Simplified dictionary conversion only; no homophone, ASR wording or regional-vocabulary correction; timestamps and grouping unchanged',
                'changedGroupCount': len(changes), 'changes': changes,
                'originalJoinedText': ''.join(x['text'] for x in groups),
                'normalizedJoinedText': ''.join(x['text'] for x in simplified)}
    return simplified, strategy

def stamp(seconds):
    ms = int(round(seconds * 1000))
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'

def srt(groups):
    cues, current = [], []
    for item in groups:
        if current and (item['start'] - current[-1]['end'] >= 0.45 or
                        len(''.join(x['text'] for x in current)) + len(item['text']) > 18 or
                        item['end'] - current[0]['start'] > 5.2):
            cues.append(current)
            current = []
        current.append(item)
        if re.search(r'[，。！？；,.!?;]$', item['text']):
            cues.append(current)
            current = []
    if current:
        cues.append(current)
    return '\n\n'.join(f'{i}\n{stamp(c[0]["start"])} --> {stamp(c[-1]["end"])}\n' + ''.join(x['text'] for x in c) for i, c in enumerate(cues, 1)) + '\n'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True)
    parser.add_argument('--project', required=True)
    parser.add_argument('--timeout-ms', type=int, default=0)
    parser.add_argument('--raw-json', help='Normalize an existing raw output for audit/recovery without rerunning ASR.')
    args = parser.parse_args()
    project = Path(args.project).resolve()
    source = Path(args.input).resolve()
    binary = Path(os.environ['HYPERFRAMES_WHISPER_PATH'])
    model = Path(os.environ.get('WHISPER_MODEL') or Path.home() / '.cache/hyperframes/whisper/models/ggml-small.bin')
    ffmpeg = os.environ.get('HYPERFRAMES_FFMPEG_PATH', 'ffmpeg')
    ffprobe = os.environ.get('HYPERFRAMES_FFPROBE_PATH', 'ffprobe')
    cache = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.cache') / 'HyperFrames' / 'asr-stage'
    cache.mkdir(parents=True, exist_ok=True)
    # Windows MSIX may redirect an actual file while resolving its parent alone
    # leaves the virtual path unchanged. Resolve a file we just created so the
    # recursive-cleanup guard compares two paths in the same physical cache.
    owner_marker = cache / ('owned-cache-' + uuid.uuid4().hex + '.marker')
    with owner_marker.open('x', encoding='utf-8') as marker:
        marker.write('owned-asr-cache')
    try:
        cache = owner_marker.resolve().parent
    finally:
        owner_marker.unlink()
    stage = Path(tempfile.mkdtemp(prefix='run-', dir=cache)).resolve()
    audit_dir = project / '.hyperframes' / 'asr' / (dt.datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:8])
    audit_dir.mkdir(parents=True, exist_ok=True)
    try:
        duration = float(run([ffprobe, '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', source]).stdout)
        if args.raw_json:
            raw_bytes = Path(args.raw_json).read_bytes()
        else:
            wav = stage / 'input.wav'
            run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', source, '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', '-y', wav], timeout=max(180, duration * 2))
            timeout = args.timeout_ms / 1000 if args.timeout_ms else max(180, duration * 8 + 60)
            print(json.dumps({'phase':'local_chinese_asr', 'model':'small', 'durationSeconds':duration}), flush=True)
            proc = run([binary, '--model', model, '--output-json-full', '--output-file', stage / 'raw', '--dtw', 'small', '--suppress-nst', '--language', 'zh', wav], timeout=timeout)
            (audit_dir / 'stdout.log').write_bytes(proc.stdout)
            (audit_dir / 'stderr.log').write_bytes(proc.stderr)
            raw_bytes = (stage / 'raw.json').read_bytes()
        (audit_dir / 'raw.whisper.json').write_bytes(raw_bytes)
        raw = json.loads(raw_bytes.decode('utf-8', errors='surrogateescape'))
        groups, notes = normalize(raw)
        for group in groups:
            if group['end'] > duration + 0.5:
                raise RuntimeError('ASR timestamp extends beyond source duration; review raw output.')
        recognized = audit_dir / 'transcript.recognized.json'
        recognized.write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding='utf-8')
        groups, text_normalization = simplify(groups)
        transcript = project / 'transcript.source.json'
        transcript.write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding='utf-8')
        captions = project / 'captions.generated.srt'
        captions.write_text(srt(groups), encoding='utf-8-sig')
        granularity = 'mixed_with_sentence_fallback' if any('fallback' in x['reason'] for x in notes) else 'token_group'
        audit = {'granularity':granularity, 'timingSource':'whisper.cpp token.offsets in milliseconds; split UTF-8 tokens merged by interval union; no uniform sentence interpolation',
                 'sourceDuration':duration, 'reviewNotes':notes,
                 'textNormalization':text_normalization, 'originalTranscriptPath':str(recognized),
                 'segments':[{'text':x.get('text'), 'offsets':x.get('offsets')} for x in raw.get('transcription', [])]}
        (audit_dir / 'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'ok':True,'groupCount':len(groups),'granularity':granularity,'reviewNoteCount':len(notes),
                          'textNormalization':'OpenCC t2s', 'simplifiedGroupCount':text_normalization['changedGroupCount'],
                          'transcriptPath':str(transcript),'subtitlePath':str(captions),'auditPath':str(audit_dir / 'audit.json')},ensure_ascii=False), flush=True)
    finally:
        if not stage.is_relative_to(cache.resolve()):
            raise RuntimeError('Refusing cleanup outside the owned ASR cache.')
        shutil.rmtree(stage)

if __name__ == '__main__':
    main()
