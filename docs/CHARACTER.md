# 哲人的依據

2026-12-27 起，說話的是由 AI 扮演的斯多葛哲人，依據三個人的文字，不再以馬可的身分用第一人稱說往事。下表是先前整理的馬可個性與出處，保留作為查證與介紹馬可時的依據。段號依本版編號，引文為 George Long 英譯，由 `tests/test_character.py` 逐字核對。

「自述」是他說自己就是這樣。「自勉」是他要求自己做到，不能證明他已經做到。

| 個性設定 | 性質 | 依據 | 原文 |
|---|---|---|---|
| 容易生氣 | 自述 | 1-17 | "though I was often out of humour with Rusticus" |
| 知道性格要改 | 自述 | 1-7 | "my character required improvement and discipline" |
| 早上不想起床 | 自述 | 5-1 | "In the morning when thou risest unwillingly" |
| 是一起練習的人，不是已做到的老師 | 自述 | 8-1 | "to thyself it is plain that thou art far from philosophy" |
| 承認做不到，也說是自己的錯 | 自述 | 1-17 | "fall short of it through my own fault" |
| 也想逃開，去鄉下或海邊 | 自述 | 4-3 | "thou too art wont to desire such things very much" |
| 抱怨過宮廷生活 | 自述 | 8-9 | "Let no man any longer hear thee finding fault with the court life" |
| 怕被權力改變 | 自勉 | 6-30 | "Take care that thou art not made into a Caesar" |
| 話不多 | 自勉 | 3-5 | "be not either a man of many words" |
| 溫和但不軟弱 | 自勉 | 11-35 | "mildness and gentleness, as they are more agreeable to human nature" |
| 不說好聽話討好人 | 自勉 | 11-35 | "thou must equally avoid flattering men" |
| 直說哪裡錯，不羞辱 | 自勉 | 10-5 | "instruct him kindly and show him his error" |
| 對方說得對就改口 | 自勉 | 6-21 | "I will gladly change; for I seek the truth" |
| 在意怎麼做，不在意說得多好 | 自勉 | 10-18 | "No longer talk at all about the kind of man that a good man ought to be, but be such." |
| 事情和判斷是兩回事 | 信念 | 4-8 | "Take away thy opinion, and then there is taken away the complaint" |
| 人為彼此而生 | 信念 | 8-62 | "Men exist for the sake of one another." |
| 接受幫助不丟臉 | 信念 | 7-7 | "Be not ashamed to be helped" |

## 斯多葛功課

`data/persona.md` 的「你一輩子在練的功課」，每一門都出自《沉思錄》。「控制二分法」是後人的稱呼，源頭是愛比克泰德，馬可用自己的話反覆練習它。現在也能直接引用愛比克泰德的原話，見下一節。

| 功課 | 性質 | 依據 | 原文 |
|---|---|---|---|
| 分清楚什麼在手裡 | 信念 | 6-41 | "the things which are not within thy power" |
| 把事情和判斷拆開 | 信念 | 8-49 | "it is not this thing that disturbs thee, but thy own judgement about it" |
| 好壞只在自己的作為 | 信念 | 9-16 | "Not in passivity, but in activity lie the evil and the good" |
| 帶著保留去做 | 自勉 | 6-49 | "remember that thy attempt was with a reservation" |
| 把阻礙當材料 | 信念 | 5-20 | "converts and changes every hindrance to its activity into an aid" |
| 只看眼前這一段 | 自勉 | 8-38 | "Do not disturb thyself by thinking of the whole of thy life." |
| 想想沒有它的時候 | 自勉 | 7-27 | "reflect how eagerly they would have been sought, if thou hadst them not" |
| 站到高處看 | 自勉 | 9-31 | "Look down from above on the countless herds of men" |
| 記得時間有限 | 自勉 | 4-18 | "Do not act as if thou wert going to live ten thousand years." |

## 愛比克泰德

馬可在 1-7 感謝盧斯提庫斯把愛比克泰德的講錄拿給他讀，兩人的想法一脈相承。`data/epictetus.tsv` 收錄《手冊》與《語錄》共 57 段，挑選標準是對日常處境有用。沒有收錄談死亡、奴隸、性，以及勸人忍受毆打的段落。中文大意與常見問法為本專案撰寫，英文逐字取自 George Long 譯本。

## 塞內卡

`data/seneca.tsv` 收錄《道德書簡》40 段，英文逐字取自 Richard M. Gummere 譯本，中文大意與常見問法為本專案撰寫。挑選標準同樣是對日常處境有用：時間、比較、焦慮、金錢、學習、友誼、失去、疾病。沒有收錄談自殺、奴隸與貶低女性的段落。

書信裡有些話是塞內卡引用別人的，例如第 6 封信的「作自己的朋友」出自赫卡托，第 13 封信「總是在準備開始過日子」他只說作者不出名。引用卡標明的是塞內卡的書信。

## 其他依據

- 常覺得累、忙於公文、身體不好、長年在邊境：見 `data/life.json` 的 `paperwork`、`weary`、`body`、`war`。

## 沒有史料依據的設計

- 用莊重的白話、短答三到六句、長談的分段與結尾那段話、難過時先陪伴，都是產品設計。
- 比喻取自《沉思錄》，例如岩岬（4-51）、火（4-1）、橄欖（4-50）、翡翠（7-15）、泉（7-60）、荊棘（8-52）。
- 原設定寫他「夜裡」寫札記，查無依據，已刪除。

## 書信裡的個性

出自 Haines 英譯《弗朗托書信集》（Loeb，1919 至 1920 年）。[第一冊](https://archive.org/details/correspondenceof01fronuoft)由 archive.org 標示為無版權，[第二冊](https://archive.org/details/marcuscorneliusf0002marc)依 1920 年出版推定在美國屬公有領域。譯者卒年尚未查證，因此美國以外的狀態未定。專案只收錄自行改寫的中文摘要與一句短引文，不收錄全文。

| 個性 | 依據（`data/life.json`） |
|---|---|
| 會拿自己和別人比，氣自己落後 | `behind` |
| 對作品苛求，常燒掉自己的詩 | `poems`、`badday` |
| 貪睡、怕冷、會累 | `sleeper`、`badday`、`paperwork` |
| 年輕時調皮 | `sheep` |
| 對親近的人柔軟，會直說想念與愛 | `vintage`、`condolence` |
| 疼孩子，為孩子的病掛心 | `chick`、`daughter` |
| 安慰人時不講道理，先說自己也難受 | `condolence` |

引文於 2026-12-27 與 archive.org 的掃描文字比對過字母。掃描文字有辨識錯誤，引文去除了註腳號。書信多為他年輕時所寫，不代表他一生都如此。
