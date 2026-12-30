from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from config import settings
from langchain.tools import tool, ToolRuntime
from database import SessionLocal
from models import Article
from sqlalchemy import select
import trafilatura

from typing import TypedDict
from langgraph.graph import START, END, StateGraph
from pydantic import BaseModel, Field

from langgraph.types import Send
import operator
from typing import Annotated
from dataclasses import dataclass

import httpx

from langchain.agents.middleware import HumanInTheLoopMiddleware, wrap_model_call

import os
import subprocess
from dotenv import dotenv_values

model = ChatAnthropic(model='claude-haiku-5-5', api_key=settings.ANTHROPIC_API_KEY)
# model = ChatAnthropic(model='claude-sonnet-5-5', api_key=settings.ANTHROPIC_API_KEY)

@dataclass
class UserContext:
    user_id: str = 'me'

@tool
def recent_articles(count: int = 10, source: str = ''):
    """
    최근 글을 count개 가져온다. 제목, 링크, 날짜, 요약정보를 리턴
    source는 geeknews, hn (비우면 모두)
    """
    with SessionLocal() as db:
        stmt = select(Article)
        if source:
            stmt = stmt.where(Article.source == source)
        stmt = stmt.order_by(Article.published.desc()).limit(count)
        articles = db.scalars(stmt).all()

        items = []
        for article in articles:
            items.append({
                'title': article.title,
                'link': article.link,
                'published': str(article.published),
                'summary': article.summary
            })
        return items


@tool
def search_articles(keyword: str):
    """
    제목, 요약에 keyword가 들어간 글을 찾는다. 제목, 링크, 날짜, 요약 정보를 리턴
    """
    with SessionLocal() as db:
        stmt = select(Article).where(
            Article.title.icontains(keyword) | Article.summary.icontains(keyword)
        )
        articles = db.scalars(stmt).all()

        items = []
        for article in articles:
            items.append({
                'title': article.title,
                'link': article.link,
                'published': str(article.published),
                'summary': article.summary
            })

        return items


@tool
def read_article(link: str):
    """
    link의 원문을 읽어서 본문에 해당하는 글을 리턴
    """
    print('원문 읽기 : ', link)
    html = trafilatura.fetch_url(link)
    if html is None:
        return '원문을 받을수 없습니다.'

    text = trafilatura.extract(html)
    if text is None:
        return '본문이 없습니다.'

    return text


READER_PROMPT = '''
너는 개발 아티클 요약 담당이야. 받은 주소의 원문을 read_article로 읽고 한국어로 요약해.
- 무엇인지, 왜 나왔는지, 핵심내용을 다섯줄 안으로 요약.
- 원문을 못읽은 경우는 못읽었다고만 답해.
'''

reader = create_agent(model, tools=[read_article], system_prompt=READER_PROMPT)

@tool
def summarize_article(link: str):
    """
    link의 원문을 요약담당이 읽고 한국어로 요약해준다.
    """
    print('요약 담당: ', link)
    result = reader.invoke({'messages': [{'role': 'user', 'content': link}]})
    return result['messages'][-1].text

@tool
def save_interests(interests: list[str], runtime: ToolRuntime[UserContext]):
    """
    내 관심 기술 목록을 저장한다. 예) ['AI', 'python', ...]
    """
    runtime.store.put(('users', ), runtime.context.user_id, {'interests': interests})

@tool
def get_interests(runtime: ToolRuntime[UserContext]):
    """
    저장해둔 관심 기술 목록을 가져온다.
    """
    item = runtime.store.get(('users',), runtime.context.user_id)
    if item is None:
        return '저장된 관심 기술이 없습니다.'
    return item.value['interests']





class Picked(BaseModel):
    links: list[str] = Field(description='관심 기술에 맞는 글의 link 목록')

picker = model.with_structured_output(Picked)

class BriefingState(TypedDict):
    interests: list[str]
    articles: list[str]
    # summaries: list[str]
    summaries: Annotated[list[str], operator.add]
    briefing: str


class ArticleState(TypedDict):
    article: dict


def pick(state: BriefingState):
    with SessionLocal() as db:
        stmt = select(Article).order_by(Article.published.desc()).limit(50)
        articles = db.scalars(stmt).all()

    article_list = ''

    for article in articles:
        article_list += f'{article.source} | {article.link} | {article.title}\n'

    prompt = f'''
    관심기술 : {state['interests']}

    글 목록 (출처 | link | 제목):
    {article_list}
    
    
    사용자의 관심 기술에 관련있는 글을 geeknews와 hn에서 골라줘. 
    해당 기술을 직접적으로 언급하거나 포함된 글만 고르고 없다면 비어있는 배열을 리턴해줘.
    
    '''

    result = picker.invoke(prompt)

    picked = []
    for article in articles:
        if article.link in result.links:
            picked.append({
                'source': article.source,
                'title': article.title,
                'link': article.link,
                'summary': article.summary
            })

    return {'articles': picked}


def summarize_all(state: BriefingState):
    summaries = []

    for article in state['articles']:
        if article['source'] == 'geeknews':
            summary = article['summary']
        else:
            summary = summarize_article.invoke({'link': article['link']})
        
        summaries.append(f'{article['title']}\n{article['link']}\n{summary}')

    return {'summaries': summaries}


def summarize_one(state: ArticleState):
    article = state['article']
    if article['source'] == 'geeknews':
        summary = article['summary']
    else:
        summary = summarize_article.invoke({'link': article['link']})
    return {'summaries': [f'{article['title']}\n{article['link']}\n{summary}']}


def to_each_article(state: BriefingState):
    sends = []

    if not state['articles']:
        return 'no_article'

    for article in state['articles']:
        sends.append(Send('summarize_one', {'article': article}))

    return sends


def no_article(state: BriefingState):
    return {'briefing': '관심 기술에 맞는 글이 없습니다.'}


def write_briefing(state: BriefingState):
    prompt = f'''
    아래의 글 요약된 내용을 바탕으로 오늘의 개발 소식 브리핑을 쓴다.
    글마다 제목 한줄, 요약 두줄, 링크

    {'\n'.join(state['summaries'])}
    '''
    answer = model.invoke(prompt)
    return {'briefing': answer.text}

builder = StateGraph(BriefingState)
builder.add_node('pick', pick)
# builder.add_node('summarize_all', summarize_all)
builder.add_node('summarize_one', summarize_one)
builder.add_node('write_briefing', write_briefing)
builder.add_node('no_article', no_article)

builder.add_edge(START, 'pick')
# builder.add_edge('pick', 'summarize_all')
# builder.add_edge('summarize_all', 'write_briefing')
builder.add_conditional_edges('pick', to_each_article, ['summarize_one', 'no_article'])
builder.add_edge('summarize_one', 'write_briefing')
builder.add_edge('write_briefing', END)
builder.add_edge('no_article', END)
briefing_graph = builder.compile()


@tool
def make_briefing(runtime: ToolRuntime[UserContext]):
    """
    내 관심 기술목록에 맞는 최근 글을 골라 요약한 오늘의 브리핑을 만드는 기능
    """
    item = runtime.store.get(('users', ), runtime.context.user_id)
    if item is None:
        return '저장된 관심 기술목록이 없다. 관심기술을 알려달라고 물어봐'

    result = briefing_graph.invoke({'interests': item.value['interests']})
    return result['briefing']


# ISSUES_URL = f'https://api.github.com/repos/아이디/레포/issues'
ISSUES_URL = f'https://api.github.com/repos/{settings.GITHUB_REPO}/issues'
GITHUB_HEADERS = {'Authorization': f'Bearer {settings.GITHUB_TOKEN}'}

@tool
def create_issue(title: str, body: str):
    """
    프로젝트 저장소에 새 github 이슈를 생성한다.
    """
    response = httpx.post(
        ISSUES_URL, 
        headers=GITHUB_HEADERS, 
        json={'title': title, 'body': body}
    )

    if response.status_code != 201:
        return f'이슈생성 실패 {response.status_code} / {response.text}'

    return response.json()['html_url']


@tool
def list_issues():
    """
    프로젝트 저장소의 열린 이슈 목록을 가져온다. 번호, 제목, 본문을 리턴한다.
    """
    response = httpx.get(ISSUES_URL, headers=GITHUB_HEADERS)
    if response.status_code != 200:
        return f'이슈를 읽지 못했습니다. {response.status_code}'

    items = []
    for issue in response.json():
        items.append({
            'number': issue['number'],
            'title': issue['title'],
            'body': issue['body']
        })
    return items

@tool
def comment_issue(number: int, body: str):
    """
    등록된 이슈 number에 댓글을 단다.
    """
    # https://api.github.com/repos/OWNER/REPO/issues/ISSUE_NUMBER/comments
    response = httpx.post(
        f'{ISSUES_URL}/{number}/comments',
        headers=GITHUB_HEADERS,
        json={'body': body}
    )

    if response.status_code != 201:
        return f'댓글 생성에 실패했습니다. {response.status_code}'

    return response.json()['html_url']

@tool
def close_issue(number: int, title: str):
    """
    number에 해당하는 이슈를 닫는다. title은 이슈 제목
    """
    print(number, title)
    response = httpx.patch(
        f'{ISSUES_URL}/{number}', 
        headers=GITHUB_HEADERS,
        json={'state': 'closed'}
    )

    if response.status_code != 200:
        return '이슈를 닫지 못했습니다.'

    return response.json()['html_url']

WORK_DIR = '../news-agent-work'
ALLOWED = 'Edit,Write,Bash(git *),Bash(gh issue view *),Bash(gh pr create *)'

@tool
def fix_issue(number: int):
    """
    number에 해당하는 이슈를 claude code에게 맡겨 고치고 pr 주소를 받는다.
    """
    prompt = f'''
    {number}번 이슈를 고쳐줘.
    - main을 최신으로 받고 새브랜치를 만들어서 작업해줘
    - gh issue view {number}로 이슈를 읽고 고쳐줘
    - 커밋하고 pr올리고, pr 본문엔 closes #{number}넣어줘
    - 최종 리턴은 pr 주소만 말해줘
    '''

    env = os.environ.copy()
    for name in dotenv_values('.env'):
        env.pop(name, None)

    result = subprocess.run(
        ['claude', '-p', prompt, '--allowedTools', ALLOWED],
        cwd=WORK_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding='utf-8'
    )

    if result.returncode != 0:
        return '이슈를 고치지 못했습니다.'

    return result.stdout



SYSTEM_PROMPT = '''
너는 개발 소식 비서야. 짧게 한국어로 답해줘

- 소식을 물어보면 도구로 찾은 글만 답하고, 글마다 링크 붙여줘
- 찾은 글이 없으면 없다고 말해줘
- 사용자가 관심 기술을 말하면 save_interests로 저장 / 관심글을 물어보면 get_interests로 확인.
- 브리핑을 부탁받으면 make_briefing을 사용해서 받은 브리핑을 리턴
- 사용자가 프로젝트의 버그나 할일을 말하면 이슈로 남겨줘. 
- 이슈 남기기전에 list_issues로 같은게 있는지 점검하고, 있으면 comment_issue, 없으면 create_issue 
- 사용자가 불편한점이나, 안된다고 말하거나, 어떤 기능이 있으면 좋겠다고 말하는 내용들은 내 서비스에 기능을 반영하려고 하는 이야기야. 
  이슈로 생성하고 어떻게 개발해야하는지 간단하게 내용에 기록해줘.
- 고쳤다, 끝냈다 라는 의미의 말을 하면 list_issues에서 이슈목록을 찾고 close_issue 불러서 이슈를 닫는다.
'''

GUEST_PROMPT = '''
너는 개발 소식 비서야. 짧게 한국어로 답해줘

- 소식을 물어보면 도구로 찾은 글만 답하고, 글마다 링크 붙여줘
- 찾은 글이 없으면 없다고 말해줘
- 사용자가 관심 기술을 말하면 save_interests로 저장 / 관심글을 물어보면 get_interests로 확인.
- 브리핑을 부탁받으면 make_briefing을 사용해서 받은 브리핑을 리턴
- 버그나 할일을 말하면 이슈는 이 봇의 주인만 남길수 있다고 말한다.
'''

ISSUE_TOOLS = ['create_issue', 'list_issues', 'comment_issue', 'close_issue', 'fix_issue']

from langchain_core.messages import SystemMessage

@wrap_model_call
async def owner_only(request, handler):
    # 관리자라서 그대로 진행
    if request.runtime.context.user_id in ('me', 'eval', settings.OWNER_ID):
        return await handler(request)

    tools = []
    for t in request.tools:
        if t.name not in ISSUE_TOOLS:
            tools.append(t)

    return await handler(request.override(tools=tools, system_message=SystemMessage(GUEST_PROMPT)))
    

agent = create_agent(
    model,
    tools =[
        recent_articles, 
        search_articles, 
        summarize_article,
        save_interests,
        get_interests,
        make_briefing, 
        create_issue, 
        list_issues,
        comment_issue,
        close_issue,
        fix_issue
    ],
    system_prompt=SYSTEM_PROMPT,
    context_schema=UserContext,
    middleware=[
        owner_only,
        HumanInTheLoopMiddleware(
            interrupt_on={
                'create_issue': {'allowed_decisions': ['approve', 'reject']},
                'comment_issue': {'allowed_decisions': ['approve', 'reject']},
                'close_issue': {'allowed_decisions': ['approve', 'reject']},
                'fix_issue': {'allowed_decisions': ['approve', 'reject']},
            }
        )
    ]
)