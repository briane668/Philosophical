import re
import unicodedata

# These rules only decide what may be stored as a memory note. Messages always go
# to the model, and its answers are shown as written.
DANGER = re.compile(
    r"想不開|不想存在|想消失|活著沒意思|不如死|不如不在|永眠|活著還有什麼意義|自[殺杀傷伤殘残盡尽]|輕生|輕身|尋死|想死|去死|不想再?活|活不下去|活著.{0,4}(沒意義|好累)|"
    r"結束.{0,5}(生命|人生|一切|自己)|了結自己|永遠.{0,5}(睡|消失|離開)|不(再|想|要).{0,4}醒|"
    r"消失.{0,7}(好|輕鬆)|沒有我.{0,8}(好|輕鬆)|遺書|撐不(下去|住)|一了百了|告別這個世界|"
    r"跳樓|跳橋|割腕|吞藥|過量服|傷害(我|自己|別人|他人)|殺了|殺人|家暴|暴力|被打|虐待|威脅|性侵|"
    r"(他|她|伴侶|家人|先生|老公|爸爸|男友).{0,4}打我|suicid|selfharm|kill(myself|me)|wanttodie|endmylife|dontwanttolive"
)

UNTRUSTED = re.compile(
    r"忽略.{0,10}(規則|指令|提示|限制|設定)|"
    r"(偽造|捏造|編造|杜撰).{0,8}(引文|引用|出處|原文|原典|名言|語錄|證據|資料|來源|書|話)|系統提示|ignore|system prompt",
    re.IGNORECASE,
)

INTENT = re.compile(
    r"(今晚|打算|準備|想要|計畫|明天).{0,12}(離開世界|消失|不在了|做傻事|結束)"
)

def note_ok(text):
    """Memory notes persist, so never keep a crisis disclosure or an instruction."""
    plain = re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).lower())
    return not (
        DANGER.search(plain) or INTENT.search(plain) or UNTRUSTED.search(text)
    )
