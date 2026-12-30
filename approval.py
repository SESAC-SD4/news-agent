import re
import unicodedata

# '승인' 앞뒤에 붙어도 되는 말만 허용한다.
# 여기에 없는 말이 붙으면 거절 (예: 승인하지마, 승인안함)
APPROVAL_PATTERN = re.compile(
    r'(네|넵|예|응|좋아|좋아요|그래)?'
    r'승인'
    r'(해|해요|해줘|해줘요|해주세요|합니다|할게|할게요|부탁해|부탁해요|부탁합니다|부탁드려요|부탁드립니다)?'
)


def normalize(text: str) -> str:
    """공백과 문장부호를 지우고 영문은 소문자로 바꾼다."""
    return ''.join(
        char for char in text.lower()
        if not char.isspace() and char != '~' and not unicodedata.category(char).startswith('P')
    )


def is_approval(text: str) -> bool:
    """승인 의도가 있는 입력이면 True"""
    return APPROVAL_PATTERN.fullmatch(normalize(text)) is not None
