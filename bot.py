# This example requires the 'message_content' intent.

import discord
from config import settings
from langgraph_sdk import get_client
import uuid
from langchain_core.messages import convert_to_messages
import base64
from voice import listen, speak
import io
from approval import is_approval

intents = discord.Intents.default()
intents.message_content = True

VOICE_RULE = '''
사용자가 음성파일로 전달받을 답을 생성. 두문장안으로 요약하고, 링크와 목록, 기호등은 쓰지 않는다.
'''

client = discord.Client(intents=intents)

langgraph = get_client(url='http://localhost:2024')

@client.event
async def on_ready():
    print(f'We have logged in as {client.user}')

@client.event
async def on_message(message):
    if message.author.bot:
        return

    # 답변을 만드는 동안 "입력 중..." 표시, 끝나거나 에러가 나면 자동으로 멈춤
    async with message.channel.typing():
        await reply(message)

async def reply(message):
    print('디스코드에서: ', message.author, message.author.id, message.channel.id, message.content)
    
    user_id = str(message.author.id)
    thread_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f'{message.channel.id}-{user_id}'))
    
    print('스레드', thread_id, '유저', user_id)

    text = message.content
    is_voice = False

    for attachment in message.attachments:
        if attachment.content_type.startswith('audio/'):
            is_voice = True
            text = await listen(await attachment.read(), attachment.content_type)
            await message.channel.send('음성명령 : ' + text)
            # 메시지를 보내면 표시가 사라지므로 바로 다시 켜기
            await message.channel.typing()


    await langgraph.threads.create(thread_id=thread_id, if_exists='do_nothing')
    state = await langgraph.threads.get_state(thread_id)

    if text == '새 대화':
        await langgraph.threads.delete(thread_id)
        await message.channel.send('새 대화를 시작합니다.')
        return 

    if state['interrupts'] and is_voice:
        await message.channel.send('승인은 음성으로 처리가 불가능합니다.')
        return 

    if state['interrupts'] and not is_voice:
        print('승인 판정 입력: ', repr(text))
        approved = is_approval(text)
        print('승인 판정 결과: ', '승인' if approved else '거절')

        if approved:
            decision = {'type': 'approve'}
        else:
            decision = {'type': 'reject', 'message': text}

        decisions = []

        for request in state['interrupts'][0]['value']['action_requests']:
            decisions.append(decision)

        result = await langgraph.runs.wait(
            thread_id,
            'news',
            command={'resume': {'decisions': decisions}},
            context={'user_id': user_id}
        )
        
    else:
        # 사진이 들어온경우
        content = [{'type': 'text', 'text': text}]
        for attachment in message.attachments:
            if attachment.content_type.startswith('image/'):
                data = await attachment.read()
                content.append({
                    'type': 'image',
                    'base64': base64.b64encode(data).decode(),
                    'mime_type': attachment.content_type
                })

        if is_voice:
            content.append({'type': 'text', 'text': VOICE_RULE})

        result = await langgraph.runs.wait(
            thread_id,
            'news',
            input={'messages': [{'role': 'user', 'content': content}]},
            context={'user_id': user_id}
        )

    # answer = result['messages'][-1]['content']

    if '__interrupt__' in result:
        answer = ''
        for request in result['__interrupt__'][0]['value']['action_requests']:
            answer += request['name'] + '\n'
            for name, value in request['args'].items():
                answer += f'{name}: {value}\n'

        answer += '\n 이대로 할까요? "승인이라고 답해주세요."'
    else: 
        answer = convert_to_messages(result['messages'])[-1].text

    for start in range(0, len(answer), 2000):
        await message.channel.send(answer[start: start+2000])

    if is_voice and '__interrupt__' not in result:
        data = await speak(answer)
        await message.channel.send(
            'AI로 생성한 음성입니다.', 
            file=discord.File(io.BytesIO(data), filename='answer.wav')
        )


client.run(settings.DISCORD_BOT_TOKEN)



# discord (앱) - discord bot => langgraph server
