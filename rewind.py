import asyncio
import sys

from langgraph_sdk import get_client

async def main():
    clinet = get_client(url='http://localhost:2024')
    thread_id = sys.argv[2]

    # uv run python rewind.py list <thread_id>
    if sys.argv[1] == 'list':
        for state in await clinet.threads.get_history(thread_id, limit=20):
            messages = state['values'].get('messages', [])
            names = []
            if state['next'] == ['tools']:
                for call in messages[-1]['tool_calls']:
                    names.append(call['name'])
            print(state['checkpoint']['checkpoint_id'], state['next'], names)


    # uv run python rewind.py run <thread_id> <chackpoint> <user_id>
    if sys.argv[1] == 'run':
        pass



asyncio.run(main())