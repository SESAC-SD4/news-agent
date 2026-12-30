import json
import sys

from langchain_core.messages import convert_to_messages
from langgraph_sdk import get_sync_client

client = get_sync_client(url='http://localhost:2024')

# uv run python score.py 평가셋 기준 ...   (기준: issue tool cost)
eval_file = sys.argv[1]
criteria = sys.argv[2:]

# 토큰 백만 개 값(달러): 입력, 출력
PRICES = {
    'claude-haiku-5-5': (0.1, 0.5),
    'claude-sonnet-5-5': (2, 10),
}

with open(eval_file, encoding='utf-8') as f:
    eval_set = json.load(f)

issue_correct = 0
tool_correct = 0
dollars = 0

for item in eval_set:
    # 비서에게 묻기
    thread = client.threads.create()
    result = client.runs.wait(
        thread['thread_id'], 'news',
        input={'messages': [{'role': 'user', 'content': item['say']}]},
        context={'user_id': 'eval'},
    )
    answer = convert_to_messages(result['messages'])[-1].text

    # 승인 앞에서 멈췄으면 부르려던 도구
    stopped = '__interrupt__' in result
    called = ''
    if stopped:
        called = result['__interrupt__'][0]['value']['action_requests'][0]['name']

    # 기준 1: 이슈로 다뤘나
    if 'issue' in criteria:
        if 'issue' in item:
            expected = item['issue']
        else:
            expected = item['tool'] != ''

        if stopped == expected:
            issue_correct += 1
        else:
            print('틀림 | 이슈 | 기대', expected, '| 실제', stopped, '|', item['say'])
            print('    ', answer)

    # 기준 2: 맞는 도구를 불렀나
    if 'tool' in criteria:
        if called == item['tool']:
            tool_correct += 1
        else:
            print('틀림 | 도구 | 기대', item['tool'] or '없음', '| 실제', called or '없음', '|', item['say'])

    # 기준 3: 얼마가 들었나
    if 'cost' in criteria:
        for message in result['messages']:
            if message['type'] == 'ai':
                input_price, output_price = PRICES[message['response_metadata']['model_name']]
                dollars += message['usage_metadata']['input_tokens'] * input_price / 1_000_000
                dollars += message['usage_metadata']['output_tokens'] * output_price / 1_000_000

print()
if 'issue' in criteria:
    print('이슈', issue_correct, '/', len(eval_set))
if 'tool' in criteria:
    print('도구', tool_correct, '/', len(eval_set))
if 'cost' in criteria:
    print('비용 말 천 개에', round(dollars / len(eval_set) * 1000, 2), '달러')