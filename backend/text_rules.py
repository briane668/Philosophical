import json
import re

from parse_epub import ROOT

FOLLOW = re.compile(
    r"^(挑戰我的想法|給我|你經歷|陪我|我不同意|我不認同|我不接受|不一定|我想試試|換個角度|有沒有例子|給我一個例子|那|所以|可是|但|為什麼|怎麼|如何|再|具體|可以|能否|能不能|能舉|可否|比方|還有|如果|我還是|我該|舉例|接著|說明|你說|這|要怎|做不到|不懂)"
)
OFF_TOPIC_REPLY = (
    "這題我幫不上忙。我能陪你想的，是怎麼做人、怎麼選擇、怎麼面對難處。"
    "如果這件事背後有讓你猶豫或掛心的地方，說說那個部分。"
)
UNANSWERED = (
    "這次沒能給出站得住腳的回答，所以不顯示。再送一次，或換個說法多說一點，都可以。"
)
# Asked sincerely, the character must always say what it is.
IDENTITY = re.compile(
    r"你.{0,6}(是|算).{0,6}(真人|真的馬可|本人|ai|機器人|人工智慧|語言模型|chatgpt|gpt|程式)",
    re.IGNORECASE,
)
IDENTITY_REPLY = (
    "我不是真的馬可・奧理略，是依照他的著作和生平模擬出來的 AI。"
    "提到他寫過的話或經歷時，會附上出處讓你查證，其他的話是 AI 的看法。"
    "想繼續聊的話，剛才的事可以接著說。"
)
# A plain "who are you" gets a sourced introduction, without a paid request.
WHO = re.compile(
    r"^(嗨|哈囉|你好|您好|請問|請|那|所以|可以)?[，, ]*"
    r"([你妳您](到底|究竟)?(是誰|是哪位|是什麼人|叫什麼(名字)?)|(先)?(自我介紹|介紹(一下)?[你妳您]自己))"
    r"(一下)?[呢啊呀嗎吧]?[？?。！!\s]*$"
)
WHO_REPLY = (
    "我是馬可・奧理略。我當過羅馬皇帝，也長年待在北方邊境的軍營裡。"
    "那些年我寫札記提醒自己，因為我也容易生氣，早上也不想起床，知道的道理常常做不到。"
    "所以我不是來教訓你的。你今天心裡放著什麼事？"
)
APPROVAL = re.compile(
    json.loads((ROOT / "data/inquiry.json").read_text("utf8"))["6-21"]["pattern"]
)
# Broad passages offered to generating models when keywords find nothing.
CORE = ("8-34", "6-39", "12-20")

LIFE = {
    row["id"]: row for row in json.loads((ROOT / "data/life.json").read_text("utf8"))
}
PROMPT = (
    (ROOT / "data/persona.md").read_text("utf8")
    + "\nlife:\n"
    + "".join(f"{key}：{row['text']}\n" for key, row in LIFE.items())
)
# Added only when the user has turned memory on.
MEMORY = (ROOT / "data/memory.md").read_text("utf8")
