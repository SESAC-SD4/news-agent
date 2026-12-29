from google import genai

from config import Settings

import base64

gemini = genai.Client(
    api_key=Settings.GEMINI_API_KEY,
    http_options={'api_version': 'v1beta'}
)

async def listen(data, mime_type):
    result = await gemini.aio.interactions.create(
        model='gemini-transcribe-1',
        input=[{
            'type': 'audio',
            'data': base64.b64encode(data).decode(),
            'mime_type': mime_type
        }]
    )
    return result.ouput_text