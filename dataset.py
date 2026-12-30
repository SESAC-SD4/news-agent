import json
import sys
from pathlib import Path

from langsmith import Client

from config import settings

langsmith = Client()

# uv run python dataset.py 평가셋
eval_file = sys.argv[1]
name = Path(eval_file).stem

with open(eval_file, encoding='utf-8') as f:
    eval_set = json.load(f)

examples = []
for item in eval_set:
    examples.append({
        'inputs': {'say': item['say']},
        'reference_outputs': {'issue': item['issue']},
    })

if langsmith.has_dataset(dataset_name=name):
    print(name, '데이터셋이 이미 있습니다')
else:
    langsmith.create_dataset(dataset_name=name)
    langsmith.create_examples(dataset_name=name, examples=examples)
    print(name, '데이터셋에', len(examples), '개 넣음')