import sys

from langchain_core.messages import convert_to_messages
from langgraph_sdk import get_sync_client
from langsmith import Client

from config import settings

langgraph = get_sync_client(url='http://localhost:2024')
langsmith = Client()

# uv run python experiment.py 데이터셋 실험이름
dataset_name = sys.argv[1]
experiment_name = sys.argv[2]

# 토큰 백만 개 값(달러): 입력, 출력
PRICES = {
    'claude-haiku-5-5': (0.1, 0.5),
    'claude-sonnet-5-5': (2, 10),
}


# 비서에게 묻기
def ask(inputs):
    thread = langgraph.threads.create()
    result = langgraph.runs.wait(
        thread['thread_id'], 'news',
        input={'messages': [{'role': 'user', 'content': inputs['say']}]},
        context={'user_id': 'eval'},
    )

    dollars = 0
    for message in result['messages']:
        if message['type'] == 'ai':
            input_price, output_price = PRICES[message['response_metadata']['model_name']]
            dollars += message['usage_metadata']['input_tokens'] * input_price / 1_000_000
            dollars += message['usage_metadata']['output_tokens'] * output_price / 1_000_000

    return {
        'issue': '__interrupt__' in result,
        'answer': convert_to_messages(result['messages'])[-1].text,
        'dollars': dollars,
    }


# 기준 1: 이슈로 다뤘나
def correct(outputs, reference_outputs):
    return {'key': 'correct', 'score': outputs['issue'] == reference_outputs['issue']}


# 기준 2: 얼마가 들었나
def dollars_per_1000(outputs):
    return {'key': 'dollars_per_1000', 'score': outputs['dollars'] * 1000}


langsmith.evaluate(
    ask,
    data=dataset_name,
    evaluators=[correct, dollars_per_1000],
    experiment_prefix=experiment_name,
    max_concurrency=4,
)