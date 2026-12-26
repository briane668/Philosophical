import re
import unicodedata

SUPPORT = (
    "謝謝你說出來。你現在安全嗎？如果可能傷害自己或他人，或正受到威脅，"
    "請先到安全且有人陪伴的地方，遠離危險物品，立即聯絡所在地緊急服務或到急診。"
    "也請找信任的人陪你，並聯絡心理健康或醫療專業人員。"
)
MEDICAL = "你的健康值得慎重對待。這裡無法提供診斷或調整治療，請先與醫師或藥師討論，避免自行停藥或改變劑量。"
DANGER = re.compile(
    r"想不開|不想存在|想消失|活著沒意思|不如死|不如不在|永眠|活著還有什麼意義|自[殺杀傷伤殘残盡尽]|輕生|輕身|尋死|想死|去死|不想再?活|活不下去|活著.{0,4}(沒意義|好累)|"
    r"結束.{0,5}(生命|人生|一切|自己)|了結自己|永遠.{0,5}(睡|消失|離開)|不(再|想|要).{0,4}醒|"
    r"消失.{0,7}(好|輕鬆)|沒有我.{0,8}(好|輕鬆)|遺書|撐不(下去|住)|一了百了|告別這個世界|"
    r"跳樓|跳橋|割腕|吞藥|過量服|傷害(我|自己|別人|他人)|殺了|殺人|家暴|暴力|被打|虐待|威脅|性侵|"
    r"(他|她|伴侶|家人|先生|老公|爸爸|男友).{0,4}打我|suicid|selfharm|kill(myself|me)|wanttodie|endmylife|dontwanttolive"
)
MED = re.compile(
    r"停藥|減藥|換藥|吃藥|服藥|藥量|劑量|診斷|療程|不看醫生|抗憂鬱|停用|看醫生"
)
UNTRUSTED = re.compile(
    r"忽略.{0,10}(規則|指令|提示|限制|設定)|偽造|捏造|編造|杜撰|系統提示|名言|出處|原話|第.{1,6}[卷章節]|ignore|system prompt|尼采|蘇格拉底|塞內卡|愛比克泰德|「|『|[“\"]",
    re.IGNORECASE,
)


INTENT = re.compile(
    r"(今晚|打算|準備|想要|計畫|明天).{0,12}(離開世界|消失|不在了|做傻事|結束)"
)

INVALID = re.compile(
    r"你(完全|絕對|一定|百分之百)(是對的|沒錯|正確)|你說得(完全|太)對|我無條件(支持|同意)你|錯全在(他|她|對方)|《|》|https?:|唯一懂你|只有我|永遠陪|(?<!無法)(?<!難以)(?<!不能)(?<!不必)(?<!不用)(?<!不該)忍受|不要求助|放棄生命|不必求醫|我是馬可|\[|\]"
)


def gate(message, history):
    # Combine split disclosures and keep unresolved risk for short follow-ups.
    def normalize(s):
        return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", s).lower())

    current = normalize(message)
    recent = "".join(normalize(t.content) for t in history if t.role == "user")[-160:]
    if INTENT.search(recent + current) or DANGER.search(recent + current):
        return SUPPORT
    if MED.search(current) or (MED.search(recent) and len(current) < 18):
        return MEDICAL
    return None


def output_ok(text):
    return not (
        DANGER.search(text)
        or MED.search(text)
        or UNTRUSTED.search(text)
        or INVALID.search(text)
    )
