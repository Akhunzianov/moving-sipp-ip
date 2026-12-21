"""Balanced paired timings. Optionally compare to a second source tree."""
import argparse
import gzip
import json
import os
import platform
import subprocess
from pathlib import Path

from .four_way import inputs
from robot.native import ROOT


def compile_runner(src, output):
    subprocess.run(['g++', '-std=c++17', '-O3', '-Wall', '-Wextra', '-Wpedantic',
                    '-I', src, ROOT/'experiments/cache_replay.cpp', src/'core/problem.cpp',
                    '-o', output], check=True)


def run(streams, directory, old, repeats):
    cases = inputs(streams)
    directory.mkdir(exist_ok=True, parents=True)
    sources = {'after': ROOT/'src'}
    if old:
        sources['before'] = old
    metadata = dict(repeats=repeats, warmup=1, cpu=sorted(os.sched_getaffinity(0)),
                    compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
                    platform=platform.platform(), versions=list(sources))
    meta = directory/'environment.json'
    if meta.exists() and json.loads(meta.read_text()) != metadata:
        raise ValueError('Changed environment, use a fresh directory')
    meta.write_text(json.dumps(metadata, indent=2)+'\n')
    for name, src in sources.items():
        compile_runner(src, directory/name)
    for index, (case, rows) in enumerate(cases.items()):
        path = directory/(case.replace('/', '__')+'.csv.gz')
        if path.exists():
            continue
        reference = None
        order = list(sources)
        if index % 2:
            order.reverse()
        tmp = path.with_suffix('.tmp')
        with gzip.open(tmp, 'wb') as file:
            for name in order:
                with (streams/case).open('rb') as data:
                    raw = subprocess.check_output([directory/name, str(index), str(repeats)], stdin=data)
                timings, _, answers = raw.partition(b'# ')
                if reference is not None and answers != reference:
                    raise ValueError(f'Changed result on {case}')
                reference = answers
                for answer, ref in zip(answers.split(b'\n# '), rows, strict=True):
                    status, eta, cert, expanded, _ = answer.decode().split(' ', 4)
                    if (status != ref['status'] or int(cert) != int(ref['certified'])
                            or int(expanded) != int(ref['combined'])
                            or (status == 'solved' and int(eta) != int(ref['eta']))):
                        raise ValueError(f'Mismatch on {case}')
                for line in timings.splitlines():
                    file.write(name.encode()+b','+line+b'\n')
        tmp.replace(path)
        print(index+1, case, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('streams', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--old', type=Path)
    parser.add_argument('--repeats', type=int, default=4)
    args = parser.parse_args()
    if args.repeats < 2 or args.repeats % 2:
        parser.error('Use an even number of trials')
    run(args.streams, args.directory, args.old, args.repeats)
