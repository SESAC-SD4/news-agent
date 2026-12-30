# news-agent

긱뉴스(GeekNews)와 Hacker News(HN)의 새 글을 모아 DB에 저장하고, 채팅으로 물어보면 AI가 찾아서 알려주는 **개발 소식 비서**입니다. 관심 기술에 맞는 브리핑을 만들어 매일 아침 Discord로 보냅니다.

## 전체 흐름

```
뉴스 사이트(RSS) → collect.py(수집) → PostgreSQL DB → agent.py(AI가 DB 검색) → agentchat(채팅 화면)

morning.py: 수집 → 브리핑 → Discord로 보내기 (cron.py로 매일 예약)
```

> RSS = 사이트가 "새 글 목록"을 프로그램이 읽기 좋게 내보내는 주소

## 파일별 역할

| 파일 | 역할 |
|---|---|
| `config.py` | `.env` 값 읽기 |
| `database.py` | DB 연결 |
| `models.py` | `articles` 테이블 모양 |
| `alembic/` | DB 테이블 만들고 바꾸는 기록(마이그레이션) |
| `collect.py` | 글 수집 → 새 글 확인 → 번역 → 저장 |
| `agent.py` | AI 에이전트와 도구(글 찾기, 원문 요약, 관심 기술 저장, 브리핑) |
| `morning.py` | 수집, 브리핑, Discord 보내기를 잇는 그래프 |
| `run_morning.py` | `morning` 그래프를 한 번 실행 |
| `cron.py` | `morning` 예약 추가(`add`), 보기(`list`), 지우기(`clear`) |
| `bot.py` | Discord 메시지를 받는 봇 |
| `measure.py` | 질문마다 토큰과 시간을 재는 파일 |
| `langgraph.json` | 서버에 그래프 3개를 등록 (`news`, `collect`, `morning`) |
| `compose.yaml` | DB(PostgreSQL)를 Docker로 실행하는 설정 |
| `look.py` | RSS 구조를 눈으로 확인해 보는 실험용 파일 |

## 사전 준비

- Python 3.12 이상
- [uv](https://docs.astral.sh/uv/) (파이썬 패키지 관리 도구)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (프로그램을 상자(컨테이너)에 담아 실행해 주는 도구)
- Anthropic API 키
- Discord 계정과 웹후크 URL (서버의 채널 편집 → 연동 → 웹후크 만들기 → 웹후크 URL 복사)
- Discord 봇 토큰 (10번의 ① 참고)
- (윈도우 사용자만) 한글 깨짐 방지 설정 후 **터미널을 껐다 켜야 적용됩니다**
  ```
  setx PYTHONUTF8 1
  ```
  VS Code의 터미널을 쓰면 VS Code를 완전히 껐다 켭니다.

## 실행 순서

### 1. 코드 받기와 패키지 설치

```bash
git clone https://github.com/SESAC-SD4/news-agent.git
cd news-agent
uv sync
```

> `uv sync` = `pyproject.toml`에 적힌 목록대로 설치. (처음 프로젝트를 만들 때만 아래 `uv add`를 썼습니다.)

<details>
<summary>처음 만들 때 사용한 명령 (따라 할 필요 없음)</summary>

```bash
uv add "langgraph-cli[inmem]" langchain langchain-anthropic feedparser sqlalchemy "psycopg[binary]" alembic pydantic-settings colorama
uv run alembic init alembic
```

`alembic init`은 이미 끝났습니다. 대신 `alembic/env.py`를 직접 고쳤습니다.
- `sqlalchemy.url`에 `settings.DB_URL` 연결
- `target_metadata = Base.metadata` 지정
</details>

### 2. DB 켜기

```bash
docker compose up -d
```

> 포트는 **5435**입니다 (`compose.yaml` 기준). 계정/비밀번호는 `postgres` / `postgres`, DB 이름은 `news`.

### 3. `.env` 만들기

`.env.example`을 복사해서 `.env`를 만들고 값을 채웁니다. (`.env`는 비밀 정보라 git에 올라가지 않습니다.)

```
DB_URL=postgresql+psycopg://postgres:postgres@localhost:5435/news
ANTHROPIC_API_KEY=발급받은_키
DISCORD_WEBHOOK_URL=복사한_웹후크_URL
DISCORD_BOT_TOKEN=복사한_봇_토큰
```

> 주의: 주소에 `psycopg`가 들어가야 하고, 포트는 5432가 아니라 5435입니다.
>
> 봇 토큰은 [10번의 ①](#10-discord-봇-연결)을 먼저 따라 해서 받습니다.
>
> 네 줄이 모두 있어야 합니다. 빠진 줄이 있으면 `Field required` 오류가 납니다. 이 오류 화면에는 API 키의 일부가 보일 수 있으니 캡처해서 올리지 않습니다.

### 4. 테이블 만들기 (마이그레이션)

> 마이그레이션 = DB 테이블 구조를 코드로 기록해서 만들고 바꾸는 것

```bash
uv run alembic upgrade head
```

<details>
<summary>모델(models.py)을 바꿨을 때만</summary>

```bash
uv run alembic revision --autogenerate --rev-id 0002 -m "설명"
uv run alembic upgrade head
```

(처음 `articles` 테이블은 `--rev-id 0001`로 만들었습니다.)
</details>

### 5. 데이터 수집

```bash
uv run python collect.py
```

`저장 40 건`처럼 저장한 글의 수가 나옵니다. 다시 실행하면 새 글만 저장합니다.

### 6. 에이전트 서버 실행

```bash
uv run langgraph dev --no-reload
```

> 서버가 `http://localhost:2024`에서 켜집니다.

### 7. agentchat 연결

<https://agentchat.vercel.app/> 에 접속해서 아래 값을 입력합니다.

- Deployment URL: `http://localhost:2024`
- Graph ID: `news` (`langgraph.json`에 적은 이름)

연결되면 "최근 HN 글 5개 알려줘", "AI 관련 글 찾아줘"처럼 물어볼 수 있습니다.

### 8. 관심 기술 말하기

agentchat에서 관심 기술을 말합니다.

```
내 관심 기술은 AI 에이전트, Python이야
```

### 9. 아침 브리핑 보내기

서버를 켜 둔 채로 새 터미널에서 실행합니다. Discord 채널에 브리핑이 오면 끝입니다.

```bash
uv run python run_morning.py
```

> `'NoneType' object has no attribute 'value'` 오류가 나면 저장된 관심 기술이 없는 것입니다. 8번을 먼저 합니다.

### 10. Discord 봇 연결

> 봇 = Discord에서 사람 대신 메시지를 읽고 쓰는 프로그램 계정
> 웹후크(9번에서 사용)는 메시지를 보내기만 하고, 봇은 읽을 수도 있습니다.

**① 봇 만들기**

1. <https://discord.com/developers/applications> 접속 → 새 애플리케이션 만들기 → 이름 입력
2. 왼쪽 `봇` 메뉴 → `토큰 초기화` → 토큰 복사

> 토큰 = 봇의 비밀번호. 다시 볼 수 없으니 바로 `.env`에 붙여 넣고, 남에게 보여주거나 git에 올리지 않습니다.

**② 메시지 읽기 권한 켜기**

같은 `봇` 화면에서 `메시지 콘텐츠 인텐트(Message Content Intent)`를 켜고 저장합니다.

> 인텐트 = 봇이 어떤 정보를 받을지 정하는 설정

**③ 내 서버에 초대하기**

1. 왼쪽 `OAuth2` 메뉴 → URL 생성기로 이동
2. 위쪽 체크 목록에서 `bot` 체크
3. 아래에 나타나는 `봇 권한`에서 3개 체크

   | 묶음 | 체크할 항목 |
   |---|---|
   | 일반 권한 | `채널 보기` |
   | 채팅 권한 | `메시지 보내기`, `메시지 기록 보기` |

4. 화면 맨 아래에 생긴 URL을 복사해 브라우저에 열고, 내 서버 선택

**④ `.env`에 토큰 넣기**

3번에서 만든 `.env`의 `DISCORD_BOT_TOKEN`에 ①에서 복사한 토큰을 넣습니다.

**⑤ 실행하기**

6번의 서버를 켜 둔 채로 새 터미널에서 실행합니다.

```bash
uv run python bot.py
```

`We have logged in as ...`가 나오면 성공입니다. 채널에 아무 말이나 쓰면 터미널에 그 메시지가 출력됩니다. 끌 때는 `Ctrl+C`를 누릅니다.

> 지금 봇은 메시지를 읽기만 하고 답장은 하지 않습니다.

### 11. 아침 브리핑 예약 (cron)

> cron = 정해진 시간에 자동으로 실행하는 예약

6번의 서버를 켜 둔 채로 새 터미널에서 실행합니다.

```bash
# 예약 추가: 매일 한국 시간 아침 8시
uv run python cron.py add "0 23 * * *"

# 예약 보기
uv run python cron.py list

# 예약 모두 지우기
uv run python cron.py clear
```

> `"0 23 * * *"`는 순서대로 `분 시 일 월 요일`입니다. 시간은 UTC(세계 표준시) 기준이라, 한국 시간에서 9시간을 빼고 적습니다.


- claude -p
```bash
claude -p "1번 이슈 고치고 pr올려줘." --allowedTools
"Edit,Write,Bash(git *),Bash(gh issue view *),Bash(gh pr create *)"
```