#!/usr/bin/env python3
"""Read-only, bounded Git facts. No repairs, builds, network, or acceptance verdict."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit


def git(repo, *args, optional=False):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
    result = subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                            timeout=15)
    if result.returncode and not (optional and result.returncode == 1):
        raise RuntimeError('GIT_QUERY_FAILED:' + args[0])
    return result.stdout


def status_counts(raw):
    counts = dict(modified=0, deleted=0, added=0, staged=0, untracked=0, conflicted=0)
    entries = iter(raw.split(b'\0'))
    for entry in entries:
        if not entry:
            continue
        code = entry[:2].decode('ascii')
        if code == '??':
            counts['untracked'] += 1
            continue
        counts['modified'] += int(any(c in code for c in 'MT'))
        counts['deleted'] += int('D' in code)
        counts['added'] += int('A' in code)
        counts['staged'] += int(code[0] != ' ')
        counts['conflicted'] += int('U' in code or code in ('AA', 'DD'))
        if 'R' in code or 'C' in code:
            next(entries)  # porcelain -z has a second (original) pathname.
    return counts


def safe_url(value):
    if '://' in value:
        parts = urlsplit(value)
        host = parts.netloc.rsplit('@', 1)[-1]
        value = urlunsplit((parts.scheme, host, parts.path, '', ''))
    return re.sub(r'(?:gh[pousr]_[\w]+|github_pat_[\w]+)', '<redacted>', value)


def read_context(path):
    if not path.is_file():
        return None
    if path.stat().st_size > 65536:
        raise RuntimeError('CONTEXT_EXCEEDS_64K:' + path.name)
    return path.read_text(encoding='utf-8')


def context_paths(root):
    # Reuse the existing single owner; do not invent a second repo-key scheme.
    output = subprocess.check_output(
        ['bash', str(Path(__file__).with_name('runtime_paths.sh')), str(root)],
        env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), timeout=15, text=True)
    paths = dict(line.split('=', 1) for line in output.splitlines() if '=' in line)
    configured = {name: Path(os.environ.get(env) or paths[key]) for name, env, key in (
        ('mission', 'CURRENT_MISSION_FILE', 'CURRENT_MISSION'),
        ('handoff', 'LAST_HANDOFF_FILE', 'LAST_HANDOFF'))}
    active = {name: path.resolve() for name, path in configured.items()}
    # Report the existing explicit route, without changing the legacy gate's routing.
    for name, path in configured.items():
        text = read_context(path)
        if text and text.startswith('# ROUTE ONLY'):
            match = re.search(r'^Canonical ' + name + r': (/.+)$', text, re.M)
            if match:
                candidate = Path(match[1].strip())
                expected = 'CURRENT_MISSION.md' if name == 'mission' else 'LAST_HANDOFF.md'
                if candidate.name == expected:
                    active[name] = candidate
    return configured, active


def source_hashes(text, root):
    # Optional explicit declarations, not inferred from arbitrary receipt mentions:
    # - Source SHA256: `repo/relative/path` `64 hex chars`
    pins = re.findall(r'^- Source SHA256: `([^`\n]+)`\s*(?:=\s*)?`([0-9a-fA-F]{64})`\s*$',
                      text or '', re.M)
    result = []
    budget = 32 * 1024 * 1024
    for name, expected in pins[:16]:
        row = dict(path=name, expected=expected.lower())
        path = root / name
        if Path(name).is_absolute() or '..' in Path(name).parts or not path.resolve().is_relative_to(root):
            row['status'] = 'UNAVAILABLE_UNSAFE_PATH'
        elif path.is_symlink() or not path.is_file():
            row['status'] = 'UNAVAILABLE_NOT_REGULAR'
        elif path.stat().st_size > min(budget, 8 * 1024 * 1024):
            row['status'] = 'UNAVAILABLE_HASH_BUDGET'
        else:
            before = path.stat()
            with path.open('rb') as stream:
                payload = stream.read(min(budget, 8 * 1024 * 1024) + 1)
            after = path.stat()
            budget -= len(payload)
            row['actual'] = hashlib.sha256(payload).hexdigest()
            if len(payload) != before.st_size or (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                row['status'] = 'UNAVAILABLE_CHANGED_DURING_READ'
            else:
                row['status'] = 'MATCH' if row['actual'] == row['expected'] else 'MISMATCH'
        result.append(row)
    return dict(status='NOT_DECLARED' if not pins else 'CHECKED_BOUNDED',
                declared=len(pins), checked=len(result), omitted=max(0, len(pins) - 16), files=result)


def inspect(repo):
    root = Path(git(repo, 'rev-parse', '--show-toplevel').decode().strip()).resolve()
    git_dir = Path(git(root, 'rev-parse', '--absolute-git-dir').decode().strip()).resolve()
    common = git(root, 'rev-parse', '--git-common-dir').decode().strip()
    common = (root / common).resolve()
    head = git(root, 'rev-parse', '--verify', '--quiet', 'HEAD', optional=True).decode().strip() or None
    branch = git(root, 'branch', '--show-current').decode().strip() or '(detached)'
    raw = git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all')
    counts = status_counts(raw)
    configured, active = context_paths(root)
    mission = read_context(active['mission'])
    handoff = read_context(active['handoff'])
    hashes = source_hashes(mission, root)
    warnings = []
    if raw:
        warnings.append('WORKTREE_NOT_COVERED_BY_HEAD')
    if not head:
        warnings.append('NO_COMMITTED_HEAD')
    remotes = []
    for line in git(root, 'config', '--local', '--get-regexp', r'^remote\..*\.url$', optional=True).decode().splitlines():
        key, value = line.split(None, 1)
        url = safe_url(value)
        public_origin = bool(re.search(r'github\.com[:/]AsArtilluman8/SOLUM-Platform(?:\.git)?/?$', url, re.I))
        remotes.append(dict(name=key[7:-4], url=url, known_public_solum_platform=public_origin))
        if public_origin:
            warnings.append('SOLUM_PLATFORM_PUBLIC_DO_NOT_PUSH_WITHOUT_AUTHORITY')
    if hashes['status'] == 'NOT_DECLARED':
        warnings.append('MISSION_SOURCE_HASHES_NOT_DECLARED_NOT_VERIFIED')
    if hashes['omitted'] or any(x['status'] != 'MATCH' for x in hashes['files']):
        warnings.append('MISSION_SOURCE_HASH_MISMATCH_OR_UNAVAILABLE')
    if mission is None or handoff is None:
        warnings.append('MISSION_OR_HANDOFF_MISSING')
    if configured != active:
        warnings.append('ROUTE_ALIAS_PRESENT_LEGACY_GATE_PATHS_UNCHANGED')
    expected_heads = re.findall(r'(?:Expected HEAD/checkpoint:|\bHEAD\s*[:=]?)\s*`?([a-fA-F0-9]{7,40})(?![a-fA-F0-9])', mission or '')
    if any(not head or not head.startswith(value.lower()) for value in expected_heads):
        warnings.append('MISSION_HEAD_MISMATCH')
    if git(root, 'rev-parse', '--verify', '--quiet', 'HEAD', optional=True).decode().strip() != (head or ''):
        warnings.append('HEAD_CHANGED_DURING_PREFLIGHT')
    return dict(owner='SOLUM_GIT_PREFLIGHT', schema=1, repo=str(root), branch=branch, head=head,
                counts=counts, counts_overlap=True, untracked_mode='all_nonignored',
                linked_worktree=git_dir != common, git_dir=str(git_dir), common_git_dir=str(common),
                remotes=remotes, agents=str(root / 'AGENTS.md'), agents_exists=(root / 'AGENTS.md').is_file(),
                configured_context={k:str(v) for k,v in configured.items()},
                active_context={k:str(v) for k,v in active.items()}, source_hashes=hashes,
                status_sha256=hashlib.sha256(raw).hexdigest(), warnings=sorted(set(warnings)),
                action='REPORT_ONLY_NO_REPAIR', task_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', nargs='?', default='.')
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.repo), ensure_ascii=False, separators=(',', ':')))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, StopIteration) as exc:
        print(json.dumps(dict(owner='SOLUM_GIT_PREFLIGHT', reason_code='PREFLIGHT_QUERY_UNAVAILABLE',
                              input_state='requested repository', expected='bounded read-only Git facts',
                              actual=str(exc), action_taken='STOP_NO_REPAIR')))
        return 4
    return 0


if __name__ == '__main__':
    sys.exit(main())
