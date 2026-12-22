from typing import TypedDict
from langgraph.graph import START, END, StateGraph

class MorningState(TypedDict):
    saved_count: int
    briefing: str

def collect():
    pass

def brief():
    pass

def notify():
    pass


builder = StateGraph(MorningState)
builder.add_node('collect', collect)
builder.add_node('brief', brief)
builder.add_node('notify', notify)

builder.add_edge(START, 'collect')
builder.add_edge('collect', 'brief')
builder.add_edge('brief', 'notify')
builder.add_edge('notify', END)
graph = builder.compile()
