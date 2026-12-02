"""Check the files of the PATHOS release against CHECKSUMS.csv (standard library only)."""
from pathlib import Path
import csv
import hashlib
import sys


def main():
    root = Path(__file__).resolve().parent
    manifest = root / 'CHECKSUMS.csv'
    if not manifest.is_file():
        print('CHECKSUMS.csv was not found next to verify_files.py.')
        return 1
    totals = {}
    problems = []
    with manifest.open(encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            counts = totals.setdefault(row['package'], {'matched': 0, 'missing': 0, 'changed': 0})
            path = root / row['path']
            if not path.is_file():
                counts['missing'] += 1
                problems.append((row['package'], 'missing', row['path']))
                continue
            content = path.read_bytes()
            if len(content) != int(row['bytes']) or hashlib.sha256(content).hexdigest() != row['sha256']:
                counts['changed'] += 1
                problems.append((row['package'], 'changed', row['path']))
            else:
                counts['matched'] += 1
    failed = False
    present = set()
    for package, counts in sorted(totals.items()):
        listed = sum(counts.values())
        if counts['matched'] == 0 and counts['changed'] == 0:
            print(f'{package}: not present ({listed} files listed)')
            continue
        present.add(package)
        line = f"{package}: {counts['matched']} of {listed} files match"
        if counts['missing']:
            line += f", {counts['missing']} missing"
        if counts['changed']:
            line += f", {counts['changed']} changed"
        print(line)
        if counts['missing'] or counts['changed']:
            failed = True
    for package, kind, path in problems:
        if package in present:
            print(f'  {kind}: {path}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
