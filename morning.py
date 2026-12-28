from typing import TypedDict
from langgraph.graph import START, END, StateGraph
 
from collect import graph as collect_graph
from agent import briefing_graph
from config import settings

from langgraph.runtime import Runtime
import httpx

import operator
from typing import Annotated
from langgraph.types import Send


class MorningState(TypedDict):
    saved_count: int
    briefings: Annotated[list[str], operator.add]
    users: list[dict]

class UserState(TypedDict):
    user: dict


def collect(state: MorningState):
    result = collect_graph.invoke({})
    print('데이터수집 : ', result['saved_count'], '건')
    return {'saved_count': result['saved_count']}


def load_users(state: MorningState, runtime: Runtime):
    users = []

    for item in runtime.store.search(('users',)):
        if item.key in ('me', 'eval'):
            continue
        users.append({'user_id': item.key, 'interests': item.value['interests']})
        
    return {'users': users}


def to_each_user(state: MorningState):
    sends = []

    for user in state['users']:
        sends.append(Send('brief', {'user': user}))

    return sends


def brief(state: UserState):
    user = state['user']
    # item = runtime.store.get(('users', ), 'me')
    result = briefing_graph.invoke({'interests': user['interests']})
    return {'briefings': [ f'<@{user['user_id']}> \n {result['briefing']}']} 


def notify(state: MorningState):
    briefings = state['briefings']

    for briefing in briefings:

        for start in range(0, len(briefing), 2000):
            chunk = briefing[start : start+2000]
            response = httpx.post(settings.DISCORD_WEBHOOK_URL, json={'content': chunk})

        print('디스코드 응답: ', response.status_code)
    return {}


builder = StateGraph(MorningState)
builder.add_node('collect', collect)
builder.add_node('load_users', load_users)
builder.add_node('brief', brief)
builder.add_node('notify', notify)

builder.add_edge(START, 'collect')
builder.add_edge('collect', 'load_users')
builder.add_conditional_edges('load_users', to_each_user, ['brief'])
builder.add_edge('brief', 'notify')
builder.add_edge('notify', END)
graph = builder.compile()
