"""Structural checks; does not falsely certify missing candidate metadata."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
submission = (root / 'SUBMISSION.md').read_text(encoding='utf-8')
words = len(submission.split())
if words > 800:
    raise SystemExit(f'SUBMISSION exceeds 800 words: {words}')
for index in range(1, 9):
    if not re.search(rf'^## {index}\. ', submission, re.M):
        raise SystemExit(f'Missing template section {index}')
for field in ['Submission Header:', 'Candidate Name:', 'Institution & Roll Identifier:', 'GitHub Repository Link:', 'Target Commit Hash:']:
    if field not in submission:
        raise SystemExit(f'Missing header field {field}')
print(f'Schema valid; {words}/800 words.')
if 'UNSET' in submission:
    print('NOT READY TO SUBMIT: candidate/repository metadata remains UNSET.')
